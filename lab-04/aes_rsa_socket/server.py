from Crypto.Cipher import AES, PKCS1_OAEP
from Crypto.PublicKey import RSA
from Crypto.Random import get_random_bytes
from Crypto.Util.Padding import pad, unpad
import socket
import threading
import struct

def send_msg(sock, data: bytes):
    """Gửi gói tin kèm 4 byte độ dài (TCP là luồng byte, cần đóng khung)."""
    sock.sendall(struct.pack(">I", len(data)) + data)

def _recv_exact(sock, n):
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("Kết nối đã đóng")
        buf += chunk
    return buf

def recv_msg(sock) -> bytes:
    length = struct.unpack(">I", _recv_exact(sock, 4))[0]
    return _recv_exact(sock, length)


# Khởi tạo server socket
server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
server_socket.bind(('localhost', 12345))
server_socket.listen(5)

# Tạo cặp khoá RSA của server
server_key = RSA.generate(2048)

# Danh sách client đang kết nối: (socket, aes_key)
clients = []
clients_lock = threading.Lock()

def encrypt_message(key, message):
    cipher = AES.new(key, AES.MODE_CBC)
    ciphertext = cipher.encrypt(pad(message.encode(), AES.block_size))
    return cipher.iv + ciphertext

def decrypt_message(key, encrypted_message):
    iv = encrypted_message[:AES.block_size]
    ciphertext = encrypted_message[AES.block_size:]
    cipher = AES.new(key, AES.MODE_CBC, iv)
    return unpad(cipher.decrypt(ciphertext), AES.block_size).decode()

def handle_client(client_socket, client_address):
    print(f"Connected with {client_address}")
    entry = None
    try:
        # Gửi public key của server cho client
        send_msg(client_socket, server_key.publickey().export_key(format='PEM'))

        # Nhận public key của client
        client_received_key = RSA.import_key(recv_msg(client_socket))

        # Tạo khoá AES và mã hoá bằng public key của client
        aes_key = get_random_bytes(16)
        cipher_rsa = PKCS1_OAEP.new(client_received_key)
        send_msg(client_socket, cipher_rsa.encrypt(aes_key))

        entry = (client_socket, aes_key)
        with clients_lock:
            clients.append(entry)

        while True:
            decrypted_message = decrypt_message(aes_key, recv_msg(client_socket))
            print(f"Received from {client_address}: {decrypted_message}")

            # Chuyển tiếp cho các client khác
            with clients_lock:
                others = [c for c in clients if c[0] != client_socket]
            for client, key in others:
                try:
                    send_msg(client, encrypt_message(key, decrypted_message))
                except OSError:
                    pass

            if decrypted_message == "exit":
                break
    except (ConnectionError, OSError):
        pass
    finally:
        with clients_lock:
            if entry in clients:
                clients.remove(entry)
        client_socket.close()
        print(f"Connection with {client_address} closed")

print("Server đang lắng nghe tại localhost:12345 ...")
while True:
    client_socket, client_address = server_socket.accept()
    threading.Thread(target=handle_client,
                     args=(client_socket, client_address),
                     daemon=True).start()