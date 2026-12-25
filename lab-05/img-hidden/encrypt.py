import sys

from PIL import Image


def encode_image(image_path, message, output_path="encoded_image.png"):
    img = Image.open(image_path).convert("RGB")
    data = message.encode("utf-8")
    # 32 bit đầu lưu độ dài thông điệp (tính bằng byte)
    payload = len(data).to_bytes(4, "big") + data
    bits = "".join(format(byte, "08b") for byte in payload)

    width, height = img.size
    if len(bits) > width * height * 3:
        raise ValueError("Thông điệp quá dài so với ảnh")

    for i in range(0, len(bits), 3):
        position = ((i // 3) % width, (i // 3) // width)
        pixel = list(img.getpixel(position))
        for channel, bit in enumerate(bits[i:i + 3]):
            pixel[channel] = (pixel[channel] & ~1) | int(bit)
        img.putpixel(position, tuple(pixel))

    img.save(output_path)  # phải dùng PNG, JPG sẽ làm mất dữ liệu ẩn
    print("Steganography complete. Encoded image saved as", output_path)


def main():
    if len(sys.argv) != 3:
        print("Usage: python encrypt.py <image_path> <message>")
        return
    encode_image(sys.argv[1], sys.argv[2])


if __name__ == "__main__":
    main()
