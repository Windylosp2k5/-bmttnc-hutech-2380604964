import socket
import ssl
import threading
from pathlib import Path

SERVER_ADDRESS = ("localhost", 12345)
CA_FILE = Path(__file__).parent / "certificates" / "server-cert.crt"


def receive_data(conn):
    try:
        while True:
            data = conn.recv(1024)
            if not data:
                break
            print("Nhận:", data.decode("utf-8", errors="replace"))
    except OSError:
        pass
    finally:
        print("Kết nối đã đóng.")


def main():
    # Mặc định xác thực chứng chỉ và tên máy chủ
    context = ssl.create_default_context(cafile=CA_FILE)
    raw_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    with context.wrap_socket(raw_socket, server_hostname="localhost") as conn:
        conn.connect(SERVER_ADDRESS)
        threading.Thread(target=receive_data, args=(conn,), daemon=True).start()
        try:
            while True:
                message = input("Nhập tin nhắn: ")
                if message:
                    conn.sendall(message.encode("utf-8"))
        except (KeyboardInterrupt, EOFError):
            pass


if __name__ == "__main__":
    main()
