"""A subprocess fixture. Never contacts a real device."""
import json
import os
import struct
import sys
import zlib
from pathlib import Path


def png():
    def chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    w, h = 80, 120
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress((b"\0" * (1 + 3 * w)) * h)) + chunk(b"IEND", b""))


def main():
    args = sys.argv[1:]
    root = Path(os.environ["FAKE_ANDROID"])
    with (root / "trace").open("a", encoding="utf-8") as stream:
        print(json.dumps(args), file=stream)
    if args == ["devices"]:
        print("List of devices attached")
        print((root / "devices").read_text())
        return
    assert args[:2] == ["-s", "wifi-01"]
    op = args[2:]
    if op == ["exec-out", "screencap", "-p"]:
        sys.stdout.buffer.write(png())
    elif op[:2] == ["shell", "input"]:
        pass
    elif op[:3] == ["shell", "uiautomator", "dump"]:
        print("Hierarchy dumped")
    elif op[:2] == ["exec-out", "cat"]:
        print('<hierarchy><node text="Settings" bounds="[1,2][20,40]"/></hierarchy>')
    elif op[:3] == ["shell", "rm", "-f"]:
        pass
    elif op == ["shell", "pidof", "org.example.app"]:
        print("3421")
    elif op == ["logcat", "-d", "-t", "30", "--pid", "3421", "-v", "threadtime"]:
        print("Example app ready")
    else:
        sys.exit(f"Unexpected command: {op}")


if __name__ == "__main__":
    main()
