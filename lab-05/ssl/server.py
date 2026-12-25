import socket
import ssl
import threading
from pathlib import Path

SERVER_ADDRESS = ("localhost", 12345)
CERT_DIR = Path(__file__).parent / "certificates"

clients = []
lock = threading.Lock()


def handle_client(raw_socket, address, context):
    conn = None
    try:
        conn = context.wrap_socket(raw_socket, server_side=True)
        with lock:
            clients.append(conn)
        print("Đã kết nối với:", address)

        while True:
            data = conn.recv(1024)
            if not data:
                break
            print("Nhận:", data.decode("utf-8", errors="replace"))

            # Chuyển tiếp cho các client khác
            with lock:
                for client in clients:
                    if client is not conn:
                        try:
                            client.sendall(data)
                        except OSError:
                            pass  # luồng của client đó sẽ tự dọn dẹp
    except OSError as e:
        print("Lỗi kết nối:", e)
    finally:
        with lock:
            if conn in clients:
                clients.remove(conn)
        (conn or raw_socket).close()
        print("Đã ngắt kết nối:", address)


def main():
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(CERT_DIR / "server-cert.crt", CERT_DIR / "server-key.key")

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(SERVER_ADDRESS)
        server.listen(5)
        print("Server đang chờ kết nối...")
        while True:
            raw_socket, address = server.accept()
            threading.Thread(target=handle_client,
                             args=(raw_socket, address, context),
                             daemon=True).start()


if __name__ == "__main__":
    main()
