from Crypto.Cipher import AES, PKCS1_OAEP
from Crypto.PublicKey import RSA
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


client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
client_socket.connect(('localhost', 12345))

# Tạo cặp khoá RSA của client
client_key = RSA.generate(2048)

# Nhận public key của server (không dùng tiếp nhưng giữ đúng giao thức)
server_public_key = RSA.import_key(recv_msg(client_socket))

# Gửi public key của client cho server
send_msg(client_socket, client_key.publickey().export_key(format='PEM'))

# Nhận khoá AES đã mã hoá và giải mã bằng private key của client
encrypted_aes_key = recv_msg(client_socket)
aes_key = PKCS1_OAEP.new(client_key).decrypt(encrypted_aes_key)

def encrypt_message(key, message):
    cipher = AES.new(key, AES.MODE_CBC)
    ciphertext = cipher.encrypt(pad(message.encode(), AES.block_size))
    return cipher.iv + ciphertext

def decrypt_message(key, encrypted_message):
    iv = encrypted_message[:AES.block_size]
    ciphertext = encrypted_message[AES.block_size:]
    cipher = AES.new(key, AES.MODE_CBC, iv)
    return unpad(cipher.decrypt(ciphertext), AES.block_size).decode()

def receive_messages():
    while True:
        try:
            decrypted_message = decrypt_message(aes_key, recv_msg(client_socket))
            print("Received:", decrypted_message)
        except (ConnectionError, OSError):
            break

threading.Thread(target=receive_messages, daemon=True).start()

while True:
    message = input("Enter message ('exit' to quit): ")
    send_msg(client_socket, encrypt_message(aes_key, message))
    if message == "exit":
        break

client_socket.close()