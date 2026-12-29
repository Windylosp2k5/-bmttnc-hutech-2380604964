"""Mật mã và khung truyền dùng chung. Cài đặt: pip install cryptography"""
import hashlib, json, secrets, struct
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

CHUNK = 64 * 1024
TAG = 16

# ---------- Diffie-Hellman tự cài đặt (nhóm 14, 2048 bit, RFC 3526) ----------
P = int(
    "FFFFFFFFFFFFFFFFC90FDAA22168C234C4C6628B80DC1CD129024E088A67CC74"
    "020BBEA63B139B22514A08798E3404DDEF9519B3CD3A431B302B0A6DF25F1437"
    "4FE1356D6D51C245E485B576625E7EC6F44C42E9A637ED6B0BFF5CB6F406B7ED"
    "EE386BFB5A899FA5AE9F24117C4B1FE649286651ECE45B3DC2007CB8A163BF05"
    "98DA48361C55D39A69163FA8FD24CF5F83655D23DCA3AD961C62F356208552BB"
    "9ED529077096966D670C354E4ABC9804F1746C08CA18217C32905E462E36CE3B"
    "E39E772C180E86039B2783A2EC07A28FB5C55DF06F4C52C9DE2BCBF695581718"
    "3995497CEA956AE515D2261898FA051015728E5A8AACAA68FFFFFFFFFFFFFFFF", 16)
G, Q = 2, (P - 1) // 2

def dh_keypair():
    x = secrets.randbelow(Q - 2) + 2
    return x, pow(G, x, P).to_bytes(256, "big")

def dh_shared(x, peer: bytes):
    y = int.from_bytes(peer, "big")
    # Chặn khóa công khai yếu / nằm ngoài nhóm con bậc q
    if not (1 < y < P - 1) or pow(y, Q, P) != 1:
        raise ValueError("Khóa công khai DH không hợp lệ")
    return pow(y, x, P).to_bytes(256, "big")

def session_keys(shared, transcript):
    k = HKDF(hashes.SHA256(), 64, transcript, b"channel-v1").derive(shared)
    return k[:32], k[32:]          # (client->server, server->client)

# ---------- RSA: ký (PSS) và bọc khóa (OAEP) ----------
_PSS = padding.PSS(padding.MGF1(hashes.SHA256()), 32)

def _oaep(label: bytes):
    return padding.OAEP(padding.MGF1(hashes.SHA256()), hashes.SHA256(), label)

def new_rsa():
    return rsa.generate_private_key(public_exponent=65537, key_size=3072)

def pub_pem(priv):
    return priv.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo).decode()

def load_pub(pem):
    return serialization.load_pem_public_key(pem.encode())

def sign(priv, data):
    return priv.sign(data, _PSS, hashes.SHA256()).hex()

def verify(pem, sig_hex, data):    # ném InvalidSignature nếu sai
    load_pub(pem).verify(bytes.fromhex(sig_hex), data, _PSS, hashes.SHA256())

def wrap(pem, file_key, file_id):
    return load_pub(pem).encrypt(file_key, _oaep(file_id.encode())).hex()

def unwrap(priv, wrapped, file_id):
    return priv.decrypt(bytes.fromhex(wrapped), _oaep(file_id.encode()))

def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()

# ---------- Mã hóa tệp theo khối ----------
def chunk_nonce(prefix: bytes, index: int):
    return prefix + index.to_bytes(4, "big")     # 8 byte ngẫu nhiên + 4 byte đếm

def chunk_aad(file_id, index, total):
    return f"{file_id}|{index}|{total}".encode() # chống đảo, cắt, ghép khối

# ---------- Khung truyền ----------
def send_frame(sock, data):
    sock.sendall(struct.pack(">I", len(data)) + data)

def _recv_exact(sock, n):
    buf = bytearray()
    while len(buf) < n:
        part = sock.recv(n - len(buf))
        if not part:
            raise ConnectionError("Kết nối đã đóng")
        buf += part
    return bytes(buf)

def recv_frame(sock, limit=1 << 20):
    n = struct.unpack(">I", _recv_exact(sock, 4))[0]
    if n > limit:
        raise ConnectionError("Khung quá lớn")
    return _recv_exact(sock, n)

class Channel:
    """AES-256-GCM, mỗi chiều một khóa; nonce là số thứ tự nên chống phát lại."""
    def __init__(self, sock, k_send, k_recv):
        self.sock, self.tx, self.rx = sock, AESGCM(k_send), AESGCM(k_recv)
        self.n_tx = self.n_rx = 0

    def send(self, head, data=b""):
        h = canon(head)
        msg = struct.pack(">I", len(h)) + h + data
        send_frame(self.sock, self.tx.encrypt(self.n_tx.to_bytes(12, "big"), msg, None))
        self.n_tx += 1

    def recv(self):
        msg = self.rx.decrypt(self.n_rx.to_bytes(12, "big"), recv_frame(self.sock), None)
        self.n_rx += 1
        n = struct.unpack(">I", msg[:4])[0]
        return json.loads(msg[4:4 + n]), msg[4 + n:]

def transcript_hash(gx, gy):
    return hashlib.sha256(b"handshake-v1" + gx + gy).digest()
