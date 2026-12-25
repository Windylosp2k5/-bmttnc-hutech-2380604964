import sys

from PIL import Image


def decode_image(image_path):
    img = Image.open(image_path).convert("RGB")
    bits = "".join(str(value & 1) for value in img.tobytes())
    length = int(bits[:32] or "0", 2)
    if length == 0 or 32 + length * 8 > len(bits):
        raise ValueError("Ảnh không chứa thông điệp hợp lệ")
    data = bytes(int(bits[i:i + 8], 2) for i in range(32, 32 + length * 8, 8))
    return data.decode("utf-8")


def main():
    if len(sys.argv) != 2:
        print("Usage: python decrypt.py <encoded_image_path>")
        return
    try:
        print("Decoded message:", decode_image(sys.argv[1]))
    except ValueError as e:
        print("Lỗi:", e)


if __name__ == "__main__":
    main()
