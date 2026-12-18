import math
import struct

# Số bit xoay trái cho từng bước
S = [7, 12, 17, 22] * 4 + [5, 9, 14, 20] * 4 + \
    [4, 11, 16, 23] * 4 + [6, 10, 15, 21] * 4

# Bảng hằng số K[i] = floor(2^32 * abs(sin(i + 1)))
K = [int(abs(math.sin(i + 1)) * 2**32) & 0xFFFFFFFF for i in range(64)]

def left_rotate(value, shift):
    value &= 0xFFFFFFFF
    return ((value << shift) | (value >> (32 - shift))) & 0xFFFFFFFF

def md5(message: bytes) -> str:
    # Giá trị khởi tạo
    a0, b0, c0, d0 = 0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476

    # Tiền xử lý: thêm bit 1 (0x80), đệm 0 đến khi dài ≡ 56 (mod 64), thêm độ dài (bit)
    original_bit_length = (len(message) * 8) & 0xFFFFFFFFFFFFFFFF
    message += b'\x80'
    while len(message) % 64 != 56:
        message += b'\x00'
    message += struct.pack('<Q', original_bit_length)

    # Xử lý từng khối 512-bit
    for i in range(0, len(message), 64):
        block = message[i:i + 64]
        M = struct.unpack('<16I', block)

        a, b, c, d = a0, b0, c0, d0
        for j in range(64):
            if j < 16:
                f = (b & c) | (~b & d)
                g = j
            elif j < 32:
                f = (d & b) | (~d & c)
                g = (5 * j + 1) % 16
            elif j < 48:
                f = b ^ c ^ d
                g = (3 * j + 5) % 16
            else:
                f = c ^ (b | (~d & 0xFFFFFFFF))
                g = (7 * j) % 16

            f = (f + a + K[j] + M[g]) & 0xFFFFFFFF
            a = d
            d = c
            c = b
            b = (b + left_rotate(f, S[j])) & 0xFFFFFFFF

        a0 = (a0 + a) & 0xFFFFFFFF
        b0 = (b0 + b) & 0xFFFFFFFF
        c0 = (c0 + c) & 0xFFFFFFFF
        d0 = (d0 + d) & 0xFFFFFFFF

    # Kết quả ở dạng little-endian
    return struct.pack('<4I', a0, b0, c0, d0).hex()

if __name__ == "__main__":
    input_string = input("Nhập chuỗi cần băm: ")
    md5_hash = md5(input_string.encode('utf-8'))
    print("Mã băm MD5 của chuỗi '{}' là: {}".format(input_string, md5_hash))
