"""Chạy: python demo.py  (3 client đồng thời, chia sẻ, thu hồi, phát hiện sửa tệp)"""
import os, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
work = tempfile.mkdtemp()
env = dict(os.environ, CLIENT_PASS="demo-password", PYTHONIOENCODING="utf-8")

def cmd(user, *args):
    return [sys.executable, os.path.join(HERE, "client.py"), "-u", user,
            "--out", "dl_" + user, *args]

def run(user, *args):
    r = subprocess.run(cmd(user, *args), cwd=work, env=env,
                       capture_output=True, text=True, encoding="utf-8")
    print(f"[{user}] {' '.join(args)}\n{r.stdout}{r.stderr}")
    return r

server = subprocess.Popen([sys.executable, os.path.join(HERE, "server.py")], cwd=work, env=env)
try:
    time.sleep(3)
    users = ["alice", "bob", "carol"]
    for u in users:
        assert run(u, "register").returncode == 0
        with open(os.path.join(work, u + ".bin"), "wb") as f:
            f.write(os.urandom(2_000_000))
    ps = [subprocess.Popen(cmd(u, "upload", u + ".bin"), cwd=work, env=env,
                           stdout=subprocess.PIPE, text=True, encoding="utf-8") for u in users]
    fid = [p.communicate()[0].split()[-1] for p in ps][0]     # tệp của alice
    assert run("bob", "download", fid).returncode != 0        # chưa được chia sẻ
    assert run("alice", "share", fid, "bob").returncode == 0
    assert run("bob", "download", fid).returncode == 0
    assert run("alice", "revoke", fid, "bob").returncode == 0
    assert run("bob", "download", fid).returncode != 0        # đã thu hồi
    with open(os.path.join(work, "store", fid + ".bin"), "r+b") as f:
        f.seek(100)
        b = f.read(1)
        f.seek(100)
        f.write(bytes([b[0] ^ 1]))
    r = run("alice", "download", fid)                         # tệp bị sửa
    assert r.returncode != 0 and "CẢNH BÁO" in r.stderr
    print("TẤT CẢ KIỂM THỬ ĐẠT. Dữ liệu tại:", work)
finally:
    server.terminate()
