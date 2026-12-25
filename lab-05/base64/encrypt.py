import base64
from pathlib import Path

DATA_FILE = Path(__file__).parent / "data.txt"


def main():
    text = input("Nhập thông tin cần mã hóa: ")
    DATA_FILE.write_text(base64.b64encode(text.encode("utf-8")).decode("ascii"))
    print("Đã mã hóa và ghi vào tệp data.txt")


if __name__ == "__main__":
    main()
