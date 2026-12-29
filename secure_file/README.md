# Truyền và lưu trữ tệp an toàn

## Cách chạy (Python 3.11+)
```
pip install cryptography
python server.py
python client.py -u alice register
python client.py -u alice upload bao_cao.pdf
python client.py -u alice share <file_id> bob      # bob phải đăng ký trước
python client.py -u bob download <file_id>
python client.py -u alice revoke <file_id> bob
python demo.py                                     # kiểm thử tự động
```
Khi chạy trên nhiều máy: chạy server với `--host 0.0.0.0`, chép `server_pub.pem` cho client qua kênh tin cậy và dùng `--server-pub`, `--host`.

## Thiết kế
| Thành phần | Lựa chọn |
|---|---|
| Đồng thời | `ThreadingTCPServer`, mỗi client một luồng; khóa `RLock` cho siêu dữ liệu |
| Thỏa thuận khóa | DH tự cài đặt, nhóm 14 (2048 bit); kiểm tra khóa công khai; máy chủ ký bản ghi bắt tay (chống MITM) |
| Kênh truyền | HKDF tạo 2 khóa AES-256-GCM, mỗi chiều một khóa |
| Mã hóa tệp | AES-256-GCM, khóa ngẫu nhiên riêng cho mỗi lần tải lên, khối 64 KiB |
| Ký / bọc khóa | RSA-3072 PSS / RSA-3072 OAEP (hai cặp khóa riêng) |

### Cách sinh nonce (96 bit)
- **Khối tệp:** `nonce = prefix (8 byte ngẫu nhiên, riêng mỗi tệp) || i (4 byte, big-endian)`. Khóa tệp mới cho mỗi lần tải lên và `i` không lặp, nên cặp (khóa, nonce) không bao giờ dùng lại.
- **AAD:** `file_id|i|tổng_số_khối`, chống đổi thứ tự, cắt cụt, ghép khối từ tệp khác.
- **Hash bản rõ:** mã hóa bằng nonce `prefix || 0xFFFFFFFF` (chỉ số dành riêng).
- **Kênh truyền:** nonce là số thứ tự thông điệp của từng chiều; khung bị phát lại hoặc đảo thứ tự sẽ giải mã thất bại.

### Toàn vẹn
Siêu dữ liệu được chủ tệp ký, gồm: `file_id`, tên, chủ, kích thước, số khối, prefix, SHA-256 bản mã và SHA-256 bản rõ (đã mã hóa). Hash bản rõ không lưu dạng rõ để máy chủ không đoán được nội dung tệp đã biết. Client chỉ đổi tên tệp `.part` thành tệp thật sau khi mọi kiểm tra đều đạt.

## Sơ đồ trình tự
Trong cả ba luồng, client đã bắt tay và đăng nhập; mọi thông điệp đi qua kênh AES-GCM.

### 0. Bắt tay và đăng nhập (dùng chung)
```mermaid
sequenceDiagram
    participant C as Client
    participant S as Máy chủ
    C->>S: g^x
    S->>C: g^y, Sign_S(H(g^x, g^y))
    Note over C,S: Xác minh chữ ký, K = HKDF(g^xy, H)
    C->>S: login(user, Sign_user(H, user))
    S->>C: OK
```

### 1. Tải lên
```mermaid
sequenceDiagram
    participant A as Alice
    participant S as Máy chủ
    A->>S: upload_begin
    S->>A: file_id
    Note over A: Sinh FK và prefix
    loop từng khối i
        A->>S: chunk(i, AES-GCM(FK, nonce_i, khối, AAD_i))
        S->>A: OK
    end
    Note over A: Tính SHA-256, ký siêu dữ liệu M, bọc FK
    A->>S: upload_end(M, Sign_A(M), OAEP(PK_A, FK))
    Note over S: Kiểm tra hash bản mã và chữ ký
    S->>A: OK
```

### 2. Tải về
```mermaid
sequenceDiagram
    participant B as Người tải
    participant S as Máy chủ
    B->>S: meta(file_id)
    Note over S: Kiểm tra quyền
    S->>B: M, chữ ký, FK đã bọc cho B
    B->>S: pubkey(chủ tệp)
    S->>B: khóa công khai (B đối chiếu khóa đã ghim)
    Note over B: Xác minh chữ ký, mở bọc FK
    loop từng khối i
        B->>S: get(file_id, i)
        S->>B: bản mã khối i
        Note over B: Giải mã và xác thực, ghi vào .part
    end
    alt SHA-256 và kích thước khớp
        Note over B: Lưu tệp
    else Bị sửa
        Note over B: CẢNH BÁO, xóa .part
    end
```

### 3. Chia sẻ và thu hồi
```mermaid
sequenceDiagram
    participant A as Alice (chủ)
    participant S as Máy chủ
    participant B as Bob
    A->>S: meta(file_id)
    S->>A: FK bọc cho A
    A->>S: pubkey(Bob)
    S->>A: PK_Bob
    Note over A: Ghim vân tay PK_Bob, mở FK, bọc lại
    A->>S: share(file_id, Bob, OAEP(PK_Bob, FK))
    B->>S: meta / get
    S->>B: FK đã bọc, bản mã
    A->>S: revoke(file_id, Bob)
    Note over S: Xóa FK đã bọc của Bob
    B->>S: meta / get
    S->>B: Từ chối
```

## Giới hạn (nên nêu trong báo cáo)
- Thu hồi chỉ chặn truy cập từ máy chủ. Bob có thể đã lưu tệp hoặc FK; muốn mạnh hơn phải mã hóa lại bằng khóa mới và bọc cho những người còn quyền (chưa cài đặt).
- Khóa công khai người dùng được ghim ở lần đầu thấy (TOFU); cần đối chiếu vân tay ngoài kênh để chống máy chủ độc hại.
- Máy chủ vẫn thấy tên tệp, kích thước và danh sách người được chia sẻ. Nó cũng có thể xóa tệp hoặc trả lại quyền đã thu hồi (nếu còn giữ FK đã bọc).
