import base64
from pathlib import Path

DATA_FILE = Path(__file__).parent / "data.txt"


def main():
    try:
        encoded = DATA_FILE.read_text().strip()
        print("Chuỗi sau khi giải mã:", base64.b64decode(encoded).decode("utf-8"))
    except Exception as e:
        print("Lỗi:", e)


if __name__ == "__main__":
    main()
