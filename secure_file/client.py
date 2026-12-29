"""Client: register | upload PATH | list | download FID | share FID USER | revoke FID USER"""
import argparse, getpass, os, socket, sys
from cryptography.exceptions import InvalidSignature, InvalidTag
from common import *

class Client:
    def __init__(self, a):
        self.user, self.dir = a.user, os.path.join(a.keys, a.user)
        with open(a.server_pub) as f:          # khóa máy chủ nhận qua kênh tin cậy
            server_pub = f.read()
        sock = socket.create_connection((a.host, a.port), timeout=60)
        x, gx = dh_keypair()
        send_frame(sock, gx)
        reply = recv_frame(sock, 1024)
        gy, sig = reply[:256], reply[256:]
        self.th = transcript_hash(gx, gy)
        verify(server_pub, sig.hex(), self.th)
        c2s, s2c = session_keys(dh_shared(x, gy), self.th)
        self.ch = Channel(sock, c2s, s2c)

    def call(self, op, data=b"", **kw):
        self.ch.send({"op": op, **kw}, data)
        head, out = self.ch.recv()
        if not head.pop("ok"):
            raise RuntimeError(head["error"])
        return head, out

    def load_keys(self, password, create=False):
        os.makedirs(self.dir, exist_ok=True)
        keys = []
        for name in ("enc.pem", "sign.pem"):
            p = os.path.join(self.dir, name)
            if create and not os.path.exists(p):
                with open(p, "wb") as f:
                    f.write(new_rsa().private_bytes(
                        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                        serialization.BestAvailableEncryption(password)))
            with open(p, "rb") as f:
                keys.append(serialization.load_pem_private_key(f.read(), password))
        self.enc, self.sig = keys

    def peer(self, name):
        """Lấy khóa công khai và ghim (TOFU) để phát hiện máy chủ tráo khóa."""
        if name == self.user:
            return {"enc_pub": pub_pem(self.enc), "sign_pub": pub_pem(self.sig)}
        u, _ = self.call("pubkey", user=name)
        fp = hashlib.sha256(canon(u)).hexdigest()
        p = os.path.join(self.dir, "pins.json")
        pins = {}
        if os.path.exists(p):
            with open(p) as f:
                pins = json.load(f)
        if pins.setdefault(name, fp) != fp:
            raise RuntimeError(f"CẢNH BÁO: khóa công khai của {name} đã thay đổi!")
        with open(p, "w") as f:
            json.dump(pins, f)
        print(f"Vân tay khóa của {name}: {fp[:32]} (nên đối chiếu trực tiếp)")
        return u

    def register(self):
        e, s = pub_pem(self.enc), pub_pem(self.sig)
        msg = b"register" + self.th + canon([self.user, e, s])
        self.call("register", user=self.user, enc_pub=e, sign_pub=s,
                  sig=sign(self.sig, msg))

    def login(self):
        self.call("login", user=self.user,
                  sig=sign(self.sig, b"login" + self.th + self.user.encode()))

    def upload(self, path):
        size = os.path.getsize(path)
        total = max(1, (size + CHUNK - 1) // CHUNK)
        fid = self.call("upload_begin")[0]["file_id"]
        key, prefix = AESGCM.generate_key(256), secrets.token_bytes(8)
        aes = AESGCM(key)
        plain, cipher = hashlib.sha256(), hashlib.sha256()
        with open(path, "rb") as f:
            for i in range(total):
                block = f.read(CHUNK)
                plain.update(block)
                ct = aes.encrypt(chunk_nonce(prefix, i), block, chunk_aad(fid, i, total))
                cipher.update(ct)
                self.call("chunk", ct, index=i)
        # Hash bản rõ được mã hóa (chỉ số 0xFFFFFFFF dành riêng) để không lộ cho máy chủ
        enc_hash = aes.encrypt(chunk_nonce(prefix, 0xFFFFFFFF), plain.digest(), fid.encode())
        manifest = {"file_id": fid, "name": os.path.basename(path), "owner": self.user,
                    "size": size, "chunks": total, "nonce_prefix": prefix.hex(),
                    "sha256_cipher": cipher.hexdigest(), "sha256_plain_enc": enc_hash.hex()}
        self.call("upload_end", manifest=manifest, sig=sign(self.sig, canon(manifest)),
                  wrapped=wrap(pub_pem(self.enc), key, fid))
        print(f"Tải lên xong. file_id: {fid}")

    def download(self, fid, outdir):
        meta, _ = self.call("meta", file_id=fid)
        m = meta["manifest"]
        verify(self.peer(m["owner"])["sign_pub"], meta["sig"], canon(m))
        if m["file_id"] != fid:
            raise RuntimeError("CẢNH BÁO: máy chủ trả về tệp khác")
        key = unwrap(self.enc, meta["wrapped"], fid)
        aes, prefix = AESGCM(key), bytes.fromhex(m["nonce_prefix"])
        name = os.path.basename(m["name"].replace("\\", "/"))
        if name in ("", ".", ".."):
            raise RuntimeError("Tên tệp không hợp lệ")
        os.makedirs(outdir, exist_ok=True)
        dest = os.path.join(outdir, name)
        if os.path.exists(dest):
            raise RuntimeError(f"{dest} đã tồn tại")
        part = dest + "." + secrets.token_hex(4) + ".part"
        plain, cipher, size = hashlib.sha256(), hashlib.sha256(), 0
        try:
            with open(part, "xb") as f:
                for i in range(m["chunks"]):
                    _, ct = self.call("get", file_id=fid, index=i)
                    cipher.update(ct)
                    block = aes.decrypt(chunk_nonce(prefix, i), ct,
                                        chunk_aad(fid, i, m["chunks"]))
                    plain.update(block)
                    size += len(block)
                    f.write(block)
            expected = aes.decrypt(chunk_nonce(prefix, 0xFFFFFFFF),
                                   bytes.fromhex(m["sha256_plain_enc"]), fid.encode())
            if (cipher.hexdigest() != m["sha256_cipher"] or plain.digest() != expected
                    or size != m["size"]):
                raise InvalidTag()
            os.replace(part, dest)
        finally:
            if os.path.exists(part):
                os.remove(part)
        print(f"Chữ ký hợp lệ, tệp toàn vẹn. Đã lưu: {dest}")

    def list(self):
        for f in self.call("list")[0]["files"]:
            print(f["file_id"], f["owner"], f["size"], f["name"])

    def share(self, fid, to):
        meta, _ = self.call("meta", file_id=fid)
        if meta["manifest"]["owner"] != self.user:
            raise RuntimeError("Chỉ chủ tệp được chia sẻ")
        key = unwrap(self.enc, meta["wrapped"], fid)
        self.call("share", file_id=fid, to=to,
                  wrapped=wrap(self.peer(to)["enc_pub"], key, fid))
        print(f"Đã chia sẻ cho {to}")

    def revoke(self, fid, to):
        self.call("revoke", file_id=fid, to=to)
        print(f"Đã thu hồi quyền của {to}")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-u", "--user", required=True)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=9000)
    ap.add_argument("--keys", default="keys")
    ap.add_argument("--server-pub", default="store/server_pub.pem")
    ap.add_argument("--out", default="downloads")
    ap.add_argument("cmd", choices=["register", "upload", "list", "download", "share", "revoke"])
    ap.add_argument("args", nargs="*")
    a = ap.parse_args()
    need = {"register": 0, "list": 0, "upload": 1, "download": 1, "share": 2, "revoke": 2}
    if len(a.args) != need[a.cmd]:
        ap.error("Sai số tham số")
    try:
        pw = (os.environ.get("CLIENT_PASS") or getpass.getpass("Mật khẩu khóa: ")).encode()
        c = Client(a)
        c.load_keys(pw, create=a.cmd == "register")
        if a.cmd == "register":
            c.register()
            print("Đăng ký thành công")
        else:
            c.login()
            extra = [a.out] if a.cmd == "download" else []
            getattr(c, a.cmd)(*a.args, *extra)
    except (InvalidSignature, InvalidTag):
        sys.exit("CẢNH BÁO: chữ ký hoặc toàn vẹn KHÔNG hợp lệ. Tệp/dữ liệu có thể đã bị sửa!")
    except Exception as e:
        sys.exit(f"Lỗi: {e}")
