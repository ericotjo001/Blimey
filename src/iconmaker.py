"""Make the Blimey icon for a label, in pure Python (no PIL, no tools):
light pink rounded square, maroon "BM" on top, the first two characters of
the label in green below.

    python src/iconmaker.py LABEL OUT_DIR

Writes icon-16/32/64/128/256/512.png, blimey.ico, blimey.icns and
blimey.svg into OUT_DIR. Used by setup.py (OUT_DIR = states/icons).
Kept compatible with Python 3.6+."""
import base64
import os
import struct
import sys
import zlib
from pathlib import Path

ASSETS = Path(__file__).resolve().parent / "assets"
SIZE = 512
RADIUS = 96
BG = (0xFF, 0xD9, 0xE3)
TOP_COLOR = (0x80, 0x00, 0x20)      # maroon
BOTTOM_COLOR = (0x1F, 0x9E, 0x3A)   # green
BASELINES = (238, 448)
MAX_LINE_W = 452
PNG_SIZES = (16, 32, 64, 128, 256, 512)

_atlas = {}


def glyphs():
    if not _atlas:
        ns = {}
        with open(str(ASSETS / "glyphs.py"), encoding="utf-8") as f:
            exec(compile(f.read(), "glyphs.py", "exec"), ns)
        for ch, (adv, xo, yo, w, h, data) in ns["GLYPHS"].items():
            _atlas[ch] = (adv, xo, yo, w, h, zlib.decompress(base64.b64decode(data)))
    return _atlas


def label_chars(label):
    g = glyphs()
    chars = [c for c in str(label) if c in g][:2]
    return "".join(chars) or "00"


# --------------------------------------------------------------------- raster
def _background():
    """Coverage (0..255) of the rounded square, anti-aliased at the corners."""
    cov = bytearray(b"\xff" * (SIZE * SIZE))
    r = RADIUS
    for y in range(r):
        for x in range(r):
            # 4x4 supersampling of the corner pixel
            n = 0
            for sy in range(4):
                for sx in range(4):
                    dx = r - (x + (sx + 0.5) / 4)
                    dy = r - (y + (sy + 0.5) / 4)
                    if dx * dx + dy * dy <= r * r:
                        n += 1
            v = n * 255 // 16
            for (px, py) in ((x, y), (SIZE - 1 - x, y), (x, SIZE - 1 - y),
                             (SIZE - 1 - x, SIZE - 1 - y)):
                cov[py * SIZE + px] = v
    return cov


def _draw_line(text, baseline, color, rgb, alpha_text):
    g = glyphs()
    width = sum(g[c][0] for c in text)
    pen = (SIZE - width) // 2
    if width > MAX_LINE_W:
        pen = (SIZE - MAX_LINE_W) // 2
    for c in text:
        adv, xo, yo, w, h, mask = g[c]
        x0, y0 = pen + xo, baseline + yo
        for j in range(h):
            y = y0 + j
            if not 0 <= y < SIZE:
                continue
            row = mask[j * w:(j + 1) * w]
            for i, a in enumerate(row):
                if a:
                    x = x0 + i
                    if 0 <= x < SIZE:
                        k = y * SIZE + x
                        if a > alpha_text[k]:
                            alpha_text[k] = a
                            rgb[k] = color
        pen += adv


def render(label):
    """RGBA bytes of the SIZE x SIZE icon."""
    bg = _background()
    alpha_text = bytearray(SIZE * SIZE)
    rgb = [None] * (SIZE * SIZE)
    _draw_line("BM", BASELINES[0], TOP_COLOR, rgb, alpha_text)
    _draw_line(label_chars(label), BASELINES[1], BOTTOM_COLOR, rgb, alpha_text)
    out = bytearray(SIZE * SIZE * 4)
    for k in range(SIZE * SIZE):
        a = alpha_text[k]
        if a:
            c = rgb[k]
            out[4 * k] = (c[0] * a + BG[0] * (255 - a)) // 255
            out[4 * k + 1] = (c[1] * a + BG[1] * (255 - a)) // 255
            out[4 * k + 2] = (c[2] * a + BG[2] * (255 - a)) // 255
        else:
            out[4 * k:4 * k + 3] = bytes(BG)
        out[4 * k + 3] = bg[k]
    return out


def downscale(rgba, size, new):
    """Box-filter downscale by an integer factor (premultiplied alpha)."""
    f = size // new
    n = f * f
    out = bytearray(new * new * 4)
    for ny in range(new):
        for nx in range(new):
            r = g = b = a = 0
            for y in range(ny * f, ny * f + f):
                base = (y * size + nx * f) * 4
                for i in range(base, base + 4 * f, 4):
                    pa = rgba[i + 3]
                    r += rgba[i] * pa
                    g += rgba[i + 1] * pa
                    b += rgba[i + 2] * pa
                    a += pa
            k = (ny * new + nx) * 4
            if a:
                out[k], out[k + 1], out[k + 2] = r // a, g // a, b // a
            out[k + 3] = a // n
    return out


# --------------------------------------------------------------------- files
def png_bytes(rgba, size):
    raw = b"".join(b"\x00" + bytes(rgba[y * size * 4:(y + 1) * size * 4]) for y in range(size))

    def chunk(kind, data):
        c = struct.pack(">I", len(data)) + kind + data
        return c + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def ico_bytes(pngs):
    sizes = [s for s in (16, 32, 64, 128, 256) if s in pngs]
    head = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    entries, blobs = b"", b""
    for s in sizes:
        data = pngs[s]
        entries += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
        blobs += data
    return head + entries + blobs


def icns_bytes(pngs):
    body = b""
    for code, s in ((b"icp4", 16), (b"icp5", 32), (b"icp6", 64), (b"ic07", 128),
                    (b"ic08", 256), (b"ic09", 512)):
        body += code + struct.pack(">I", len(pngs[s]) + 8) + pngs[s]
    return b"icns" + struct.pack(">I", len(body) + 8) + body


def svg_text(label):
    def esc(s):
        return s.replace("&", "&amp;").replace("<", "&lt;")
    hexc = "#%02x%02x%02x"
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512">\n'
            '  <rect width="512" height="512" rx="%d" fill="%s"/>\n'
            '  <g font-family="Inter, Arial, Helvetica, sans-serif" font-weight="800" '
            'font-size="206" text-anchor="middle">\n'
            '    <text x="256" y="%d" fill="%s">BM</text>\n'
            '    <text x="256" y="%d" fill="%s">%s</text>\n  </g>\n</svg>\n'
            % (RADIUS, hexc % BG, BASELINES[0], hexc % TOP_COLOR, BASELINES[1],
               hexc % BOTTOM_COLOR, esc(label_chars(label))))


def make_icons(label, out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    big = render(label)
    pngs = {}
    for s in PNG_SIZES:
        img = big if s == SIZE else downscale(big, SIZE, s)
        pngs[s] = png_bytes(img, s)
        (out_dir / ("icon-%d.png" % s)).write_bytes(pngs[s])
    (out_dir / "blimey.ico").write_bytes(ico_bytes(pngs))
    (out_dir / "blimey.icns").write_bytes(icns_bytes(pngs))
    (out_dir / "blimey.svg").write_text(svg_text(label), encoding="utf-8")
    return out_dir


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    print(make_icons(sys.argv[1], os.path.abspath(sys.argv[2])))
