"""Core logic for splitting homework pages into one piece per question.

Everything here works on plain data (PIL images and simple dataclasses), so it
can be used from the Streamlit app or from a script.

A document is a list of `Page`s. A split is described by a list of `Cut`s: each
cut is a horizontal line at a fraction `y` (0 = top, 1 = bottom) of a page, and
marks where a new piece *starts*. A piece runs from its cut to the next cut,
and may continue across page breaks.
"""

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass, field

import numpy as np
import pymupdf
from PIL import Image, ImageOps

RENDER_DPI = 150
MAX_IMAGE_WIDTH = 2000


@dataclass
class TextLine:
    text: str
    x: float  # left edge, fraction of page width
    top: float  # top edge, fraction of page height


@dataclass
class Page:
    image: Image.Image
    lines: list[TextLine] = field(default_factory=list)
    source: str = ""


@dataclass
class Cut:
    page: int  # 0-based page index
    y: float  # fraction of page height
    name: str = ""
    include: bool = True


@dataclass
class Segment:
    name: str
    include: bool
    slices: list[tuple[int, float, float]]  # (page, y0, y1) as fractions


# ---------------------------------------------------------------- loading


def load_files(files: list[tuple[str, bytes]]) -> list[Page]:
    """Turn uploaded PDFs and images into pages, in the order given."""
    pages: list[Page] = []
    for name, data in files:
        if name.lower().endswith(".pdf") or data[:5] == b"%PDF-":
            pages.extend(_load_pdf(name, data))
        else:
            pages.append(_load_image(name, data))
    return pages


def _load_pdf(name: str, data: bytes) -> list[Page]:
    pages = []
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        for i, pdf_page in enumerate(doc):
            pix = pdf_page.get_pixmap(dpi=RENDER_DPI, alpha=False)
            image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            w, h = pdf_page.rect.width, pdf_page.rect.height
            lines = []
            for block in pdf_page.get_text("dict")["blocks"]:
                for line in block.get("lines", []):
                    text = "".join(span["text"] for span in line["spans"]).strip()
                    if text:
                        x0, y0 = line["bbox"][0], line["bbox"][1]
                        lines.append(TextLine(text, x0 / w, y0 / h))
            lines.sort(key=lambda ln: (ln.top, ln.x))
            pages.append(Page(image, lines, f"{name} p{i + 1}"))
    return pages


def _load_image(name: str, data: bytes) -> Page:
    image = Image.open(io.BytesIO(data))
    image = ImageOps.exif_transpose(image).convert("RGB")  # respect phone rotation
    if image.width > MAX_IMAGE_WIDTH:
        ratio = MAX_IMAGE_WIDTH / image.width
        image = image.resize((MAX_IMAGE_WIDTH, round(image.height * ratio)), Image.LANCZOS)
    return Page(image, [], name)


# -------------------------------------------------------------- detection

_KEYWORD = re.compile(
    r"^(?:problem|question|exercise|task|q)\s*#?\s*(\d{1,3}(?:\.\d+)?)", re.IGNORECASE
)
_NUMBERED = re.compile(r"^(\d{1,3})\s*[.):](?:\s|$)")
_SUBPART = re.compile(r"^\(?([a-h])[.)](?:\s|$)")
_ROMAN = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii"]
_SUBPART_ROMAN = re.compile(r"^\((i{1,3}|iv|vi{0,3})\)(?:\s|$)")


def detect_by_text(pages: list[Page], subparts: bool = False) -> list[Cut]:
    """Find question numbers like "1.", "Problem 2", "(a)" at the left margin.

    Numbered lines are only accepted when they continue the sequence (so a
    numbered list *inside* question 3 doesn't get split out). With `subparts`,
    the first part (a) stays with its question's stem and later parts get
    their own cut.
    """
    cuts: list[Cut] = []
    last_num: int | None = None
    current_q = ""
    next_sub = 0  # index of the sub-part letter we expect next

    for p, page in enumerate(pages):
        if not page.lines:
            continue
        left = min(ln.x for ln in page.lines)
        for ln in page.lines:
            if ln.x > left + 0.08:  # not at the left margin
                continue
            y = max(0.0, ln.top - 0.008)

            m = _KEYWORD.match(ln.text)
            if m:
                label = m.group(1)
            else:
                m = _NUMBERED.match(ln.text)
                label = m.group(1) if m else None
                if label is not None and last_num is not None and int(label) != last_num + 1:
                    label = None
            if label is not None:
                try:
                    last_num = int(float(label))
                except ValueError:
                    pass
                current_q = label
                next_sub = 0
                cuts.append(Cut(p, y, f"Q{label}"))
                continue

            if not subparts or not current_q:
                continue
            letter = None
            m = _SUBPART.match(ln.text)
            if m and ord(m.group(1)) - ord("a") == next_sub:
                letter = m.group(1)
            m = _SUBPART_ROMAN.match(ln.text)
            if m and next_sub < len(_ROMAN) and m.group(1) == _ROMAN[next_sub]:
                letter = m.group(1)
            if letter is None:
                continue
            if next_sub == 0 and cuts:
                # Keep the question stem together with part (a).
                cuts[-1].name = f"Q{current_q}({letter})"
            else:
                cuts.append(Cut(p, y, f"Q{current_q}({letter})"))
            next_sub += 1

    return _dedupe(cuts)


def detect_by_gaps(pages: list[Page], min_gap: float = 0.03) -> list[Cut]:
    """Cut in the middle of tall blank horizontal bands (works on scans/photos).

    `min_gap` is the smallest band to cut at, as a fraction of page height.
    """
    cuts: list[Cut] = []
    for p, page in enumerate(pages):
        blank = _blank_rows(page.image)
        n = len(blank)
        run_start = None
        for i in range(n + 1):
            if i < n and blank[i]:
                if run_start is None:
                    run_start = i
                continue
            if run_start is not None:
                touches_edge = run_start == 0 or i == n
                if not touches_edge and (i - run_start) / n >= min_gap:
                    cuts.append(Cut(p, (run_start + i) / 2 / n))
                run_start = None
    for i, cut in enumerate(cuts):
        cut.name = f"Part {i + 2}"
    return cuts


def _blank_rows(image: Image.Image, width: int = 400) -> np.ndarray:
    """Boolean array, one entry per row of a downscaled image: True if no ink."""
    small = image.convert("L")
    small = small.resize((width, max(1, round(image.height * width / image.width))))
    arr = np.asarray(small)
    margin = int(width * 0.05)
    arr = arr[:, margin : width - margin]
    # Light lines (ruled paper, faint scan noise) stay above 150 and count as blank.
    ink = (arr < 150).sum(axis=1)
    return ink <= max(1, arr.shape[1] * 0.004)


def _dedupe(cuts: list[Cut], min_dist: float = 0.015) -> list[Cut]:
    out: list[Cut] = []
    for cut in sorted(cuts, key=lambda c: (c.page, c.y)):
        if out and out[-1].page == cut.page and cut.y - out[-1].y < min_dist:
            continue
        out.append(cut)
    return out


def auto_cuts(
    pages: list[Page], mode: str = "auto", subparts: bool = False, min_gap: float = 0.03
) -> tuple[list[Cut], str]:
    """Run detection and return (cuts, description of what was used).

    The returned list always begins with a cut at the top of page 1, so every
    part of the document belongs to some piece. If question numbers were found
    lower down, that first piece is named "Header" and excluded by default.
    """
    used = mode
    cuts: list[Cut] = []
    if mode in ("auto", "text"):
        cuts = detect_by_text(pages, subparts)
        used = "text"
    if mode == "gaps" or (mode == "auto" and not cuts):
        cuts = detect_by_gaps(pages, min_gap)
        used = "gaps"

    if cuts and cuts[0].page == 0 and cuts[0].y < 0.02:
        cuts[0].y = 0.0
    elif used == "text" and cuts:
        cuts.insert(0, Cut(0, 0.0, "Header", include=False))
    else:
        cuts.insert(0, Cut(0, 0.0, "Part 1"))
    return cuts, used


# ----------------------------------------------------------- segmentation


def build_segments(pages: list[Page], cuts: list[Cut]) -> list[Segment]:
    """Turn cuts into pieces. Anything above the first cut is dropped."""
    cuts = sorted(cuts, key=lambda c: (c.page, c.y))
    end = Cut(len(pages) - 1, 1.0)
    segments = []
    for i, start in enumerate(cuts):
        stop = cuts[i + 1] if i + 1 < len(cuts) else end
        slices = []
        for p in range(start.page, stop.page + 1):
            y0 = start.y if p == start.page else 0.0
            y1 = stop.y if p == stop.page else 1.0
            if y1 - y0 > 0.003:
                slices.append((p, y0, y1))
        if slices:
            segments.append(Segment(start.name or f"Part {i + 1}", start.include, slices))
    return segments


def render_segment(pages: list[Page], seg: Segment, trim: bool = True) -> Image.Image:
    """Stack a piece's slices (possibly from several pages) into one image."""
    parts = []
    for p, y0, y1 in seg.slices:
        img = pages[p].image
        parts.append(img.crop((0, round(y0 * img.height), img.width, round(y1 * img.height))))
    width = max(part.width for part in parts)
    out = Image.new("RGB", (width, sum(part.height for part in parts)), "white")
    y = 0
    for part in parts:
        out.paste(part, (0, y))
        y += part.height
    return _trim_vertical(out) if trim else out


def _trim_vertical(image: Image.Image, pad: int = 16) -> Image.Image:
    arr = np.asarray(image.convert("L"))
    ink_rows = np.where((arr < 150).sum(axis=1) > max(1, arr.shape[1] * 0.002))[0]
    if len(ink_rows) == 0:
        return image
    top = max(0, ink_rows[0] - pad)
    bottom = min(image.height, ink_rows[-1] + pad + 1)
    return image.crop((0, top, image.width, bottom))


# ---------------------------------------------------------------- export


def safe_filename(name: str, index: int) -> str:
    cleaned = re.sub(r"[^\w().-]+", "_", name).strip("_") or "part"
    return f"{index:02d}_{cleaned}"


def _image_bytes(image: Image.Image, fmt: str) -> bytes:
    buf = io.BytesIO()
    if fmt == "JPEG":
        image.save(buf, "JPEG", quality=90)
    else:
        image.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def images_to_pdf(images: list[Image.Image], page_width: float = 612.0) -> bytes:
    """One PDF page per image, letter width, height following the image."""
    doc = pymupdf.open()
    for image in images:
        height = page_width * image.height / image.width
        page = doc.new_page(width=page_width, height=height)
        page.insert_image(page.rect, stream=_image_bytes(image, "JPEG"))
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


def zip_files(files: list[tuple[str, bytes]]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in files:
            zf.writestr(name, data)
    return buf.getvalue()


def export(
    named_images: list[tuple[str, Image.Image]], kind: str
) -> tuple[bytes, str, str]:
    """Return (data, filename, mime type) for kind in combined / pdfzip / pngzip."""
    if kind == "combined":
        return images_to_pdf([img for _, img in named_images]), "homework_split.pdf", "application/pdf"
    if kind == "pdfzip":
        files = [
            (safe_filename(name, i + 1) + ".pdf", images_to_pdf([img]))
            for i, (name, img) in enumerate(named_images)
        ]
    elif kind == "pngzip":
        files = [
            (safe_filename(name, i + 1) + ".png", _image_bytes(img, "PNG"))
            for i, (name, img) in enumerate(named_images)
        ]
    else:
        raise ValueError(kind)
    return zip_files(files), f"homework_split_{kind[:3]}.zip", "application/zip"
