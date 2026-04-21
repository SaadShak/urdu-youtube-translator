"""Generate simple PNG icons for the Chrome extension"""
import struct, zlib, os

def png(size, r, g, b):
    def chunk(name, data):
        c = zlib.crc32(name + data) & 0xffffffff
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", c)

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    raw = b""
    for y in range(size):
        raw += b"\x00"
        for x in range(size):
            cx, cy = x - size//2, y - size//2
            dist = (cx**2 + cy**2) ** 0.5
            in_circle = dist < size//2 - 1
            # draw mic symbol roughly
            in_body = abs(cx) < size//6 and cy < size//6 and cy > -size//3
            in_base = abs(cx) < size//3 and abs(cy - size//4) < size//12
            in_stem = abs(cx) < size//20 and cy > size//6 and cy < size//3
            if in_body or in_base or in_stem:
                raw += bytes([255, 255, 255])
            elif in_circle:
                raw += bytes([r, g, b])
            else:
                raw += bytes([0, 0, 0, 0])[:3]

    compressed = zlib.compress(raw)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", compressed)
            + chunk(b"IEND", b""))

os.makedirs("icons", exist_ok=True)
for size in [16, 48, 128]:
    with open(f"icons/icon{size}.png", "wb") as f:
        f.write(png(size, 192, 57, 43))

print("Icons generated")
