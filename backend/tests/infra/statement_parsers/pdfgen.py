"""Tiny hand-written PDF builder for parser tests (no reportlab in the project, and no new dependencies).

Text is set in the built-in Courier font. Non-ASCII characters (Cyrillic, Ө/Ү, "·", "–") are mapped onto codes
128-255 with an /Encoding /Differences array of `uniXXXX` glyph names, which pdfminer turns back into Unicode, and
/Widths gives every code a width, so pdfplumber extracts the Mongolian text exactly as written.
"""

from collections.abc import Sequence

PAGE_W, PAGE_H = 595, 842
FONT_SIZE = 8
CHAR_W = 600 * FONT_SIZE / 1000  # Courier: 600/1000 em per glyph


class _Codec:
    def __init__(self) -> None:
        self.codes: dict[str, int] = {}

    def encode(self, text: str) -> str:
        out = []
        for ch in text:
            if 32 <= ord(ch) < 127:
                out.append("\\" + ch if ch in "\\()" else ch)
                continue
            if ch not in self.codes:
                if len(self.codes) >= 128:
                    raise ValueError("too many distinct non-ASCII characters for one font")
                self.codes[ch] = 128 + len(self.codes)
            out.append(f"\\{self.codes[ch]:03o}")
        return "".join(out)

    def differences(self) -> str:
        names = " ".join(f"/uni{ord(ch):04X}" for ch, _ in sorted(self.codes.items(), key=lambda kv: kv[1]))
        return f"[128 {names}]"


def make_pdf(pages: Sequence[Sequence[Sequence[str]]], *, columns: Sequence[float], grid: bool = False) -> bytes:
    """pages → rows → cells. Each cell is written at its column's x; `grid` draws table rules around the rows."""
    codec = _Codec()
    streams: list[str] = []
    for rows in pages:
        ops: list[str] = []
        top = PAGE_H - 50
        row_h = 14
        for r, row in enumerate(rows):
            y = top - r * row_h
            for x, cell in zip(columns, row, strict=False):
                if cell:
                    ops.append(f"BT /F1 {FONT_SIZE} Tf {x + 2:.1f} {y - 10:.1f} Td ({codec.encode(cell)}) Tj ET")
        if grid and rows:
            right = PAGE_W - 20
            bottom = top - len(rows) * row_h
            ops.append("0.5 w")
            for r in range(len(rows) + 1):
                y = top - r * row_h
                ops.append(f"{columns[0]:.1f} {y:.1f} m {right:.1f} {y:.1f} l S")
            for x in [*columns, right]:
                ops.append(f"{x:.1f} {top:.1f} m {x:.1f} {bottom:.1f} l S")
        streams.append("\n".join(ops))

    widths = " ".join(["600"] * 256)
    objects: list[str] = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "",  # pages, filled below
        f"<< /Type /Font /Subtype /Type1 /BaseFont /Courier /FirstChar 0 /LastChar 255 /Widths [{widths}] "
        f"/Encoding << /Type /Encoding /BaseEncoding /WinAnsiEncoding /Differences {codec.differences()} >> >>",
    ]
    kids = []
    for stream in streams:
        data = stream.encode("latin-1")
        objects.append(f"<< /Length {len(data)} >>\nstream\n{stream}\nendstream")
        content_ref = len(objects)
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_ref} 0 R >>"
        )
        kids.append(f"{len(objects)} 0 R")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{body}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)
