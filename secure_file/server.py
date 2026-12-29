"""Máy chủ: mỗi client một luồng. Chỉ lưu bản mã, khóa công khai và khóa tệp đã bọc."""
import argparse, os, re, socketserver, threading
from common import *

LOCK = threading.RLock()

def check(cond, msg):
    if not cond:
        raise ValueError(msg)

def read_json(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)

def write_json(path, obj):               # ghi nguyên tử
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1)
    os.replace(path + ".tmp", path)

class Handler(socketserver.BaseRequestHandler):
    user = up = None

    def path(self, fid, ext):
        check(re.fullmatch(r"[0-9a-f]{32}", fid), "file_id sai")
        return os.path.join(self.server.store, fid + ext)

    def users(self):
        return read_json(os.path.join(self.server.store, "users.json"), {})

    def meta(self, fid, owner_only=False):
        m = read_json(self.path(fid, ".json"))
        ok = m and (m["manifest"]["owner"] == self.user if owner_only
                    else self.user in m["keys"])
        check(ok, "Không tồn tại hoặc không có quyền")
        return m

    def handle(self):
        self.request.settimeout(600)
        try:
            # Bắt tay DH, máy chủ ký bản ghi bắt tay để chống MITM
            gx = recv_frame(self.request, 256)
            y, gy = dh_keypair()
            shared = dh_shared(y, gx)
            self.th = transcript_hash(gx, gy)
            send_frame(self.request, gy + bytes.fromhex(sign(self.server.key, self.th)))
            c2s, s2c = session_keys(shared, self.th)
            ch = Channel(self.request, s2c, c2s)
            while True:
                head, data = ch.recv()
                try:
                    op = head.pop("op")
                    if op not in ("register", "login"):
                        check(self.user, "Chưa đăng nhập")
                    res, out = getattr(self, "op_" + op)(data=data, **head)
                    ch.send({"ok": True, **res}, out)
                except Exception as e:
                    ch.send({"ok": False, "error": str(e) or type(e).__name__})
        except Exception as e:
            print("Ngắt kết nối:", self.client_address, type(e).__name__)
        finally:
            self.abort_upload()

    def abort_upload(self):
        if self.up:
            self.up[1].close()
            os.remove(self.path(self.up[0], ".part"))
            self.up = None

    def op_register(self, data, user, enc_pub, sign_pub, sig):
        check(re.fullmatch(r"[a-z0-9_]{1,32}", user), "Tên chỉ gồm a-z, 0-9, _")
        verify(sign_pub, sig, b"register" + self.th + canon([user, enc_pub, sign_pub]))
        with LOCK:
            users = self.users()
            check(user not in users, "Tên đã tồn tại")
            users[user] = {"enc_pub": enc_pub, "sign_pub": sign_pub}
            write_json(os.path.join(self.server.store, "users.json"), users)
        return {}, b""

    def op_login(self, data, user, sig):
        u = self.users().get(user)
        check(u, "Sai tài khoản")
        verify(u["sign_pub"], sig, b"login" + self.th + user.encode())
        self.user = user
        return {}, b""

    def op_pubkey(self, data, user):
        u = self.users().get(user)
        check(u, "Không có người dùng này")
        return u, b""

    def op_upload_begin(self, data):
        self.abort_upload()
        fid = secrets.token_hex(16)
        self.up = [fid, open(self.path(fid, ".part"), "xb"), 0]
        return {"file_id": fid}, b""

    def op_chunk(self, data, index):
        check(self.up and index == self.up[2], "Sai thứ tự khối")
        check(TAG <= len(data) <= CHUNK + TAG, "Sai kích thước khối")
        self.up[1].write(data)
        self.up[2] += 1
        return {}, b""

    def op_upload_end(self, data, manifest, sig, wrapped):
        check(self.up, "Chưa bắt đầu tải lên")
        fid, f, count = self.up
        f.close()
        with open(self.path(fid, ".part"), "rb") as g:
            digest = hashlib.file_digest(g, "sha256").hexdigest()
        check(manifest["file_id"] == fid and manifest["owner"] == self.user
              and manifest["chunks"] == count and manifest["sha256_cipher"] == digest,
              "Siêu dữ liệu không khớp")
        verify(self.users()[self.user]["sign_pub"], sig, canon(manifest))
        os.replace(self.path(fid, ".part"), self.path(fid, ".bin"))
        with LOCK:
            write_json(self.path(fid, ".json"),
                       {"manifest": manifest, "sig": sig, "keys": {self.user: wrapped}})
        self.up = None
        return {}, b""

    def op_list(self, data):
        files = []
        for n in os.listdir(self.server.store):
            if re.fullmatch(r"[0-9a-f]{32}\.json", n):
                m = read_json(os.path.join(self.server.store, n))
                if self.user in m["keys"]:
                    info = m["manifest"]
                    files.append({k: info[k] for k in ("file_id", "name", "owner", "size")})
        return {"files": files}, b""

    def op_meta(self, data, file_id):
        m = self.meta(file_id)
        return {"manifest": m["manifest"], "sig": m["sig"],
                "wrapped": m["keys"][self.user]}, b""

    def op_get(self, data, file_id, index):
        total = self.meta(file_id)["manifest"]["chunks"]   # kiểm quyền từng khối
        check(0 <= index < total, "Sai chỉ số khối")
        with open(self.path(file_id, ".bin"), "rb") as f:
            f.seek(index * (CHUNK + TAG))
            return {}, f.read(CHUNK + TAG)

    def op_share(self, data, file_id, to, wrapped):
        with LOCK:
            m = self.meta(file_id, owner_only=True)
            check(to in self.users(), "Không có người dùng này")
            m["keys"][to] = wrapped
            write_json(self.path(file_id, ".json"), m)
        return {}, b""

    def op_revoke(self, data, file_id, to):
        with LOCK:
            m = self.meta(file_id, owner_only=True)
            check(to != self.user, "Không thể thu hồi chính chủ tệp")
            check(m["keys"].pop(to, None), "Người này chưa được chia sẻ")
            write_json(self.path(file_id, ".json"), m)
        return {}, b""

class Server(socketserver.ThreadingTCPServer):
    daemon_threads = allow_reuse_address = True

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=9000)
    ap.add_argument("--store", default="store")
    a = ap.parse_args()
    os.makedirs(a.store, exist_ok=True)
    kp = os.path.join(a.store, "server_key.pem")
    if os.path.exists(kp):
        with open(kp, "rb") as f:
            key = serialization.load_pem_private_key(f.read(), None)
    else:
        key = new_rsa()
        with open(kp, "wb") as f:
            f.write(key.private_bytes(serialization.Encoding.PEM,
                    serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    with open(os.path.join(a.store, "server_pub.pem"), "w") as f:
        f.write(pub_pem(key))
    with Server((a.host, a.port), Handler) as s:
        s.store, s.key = a.store, key
        print(f"Máy chủ chạy tại {a.host}:{a.port}", flush=True)
        s.serve_forever()
