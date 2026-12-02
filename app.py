"""Homework Splitter web app.

Run with:  streamlit run app.py
"""

from __future__ import annotations

import hashlib

import pandas as pd
import streamlit as st
from PIL import Image, ImageDraw, ImageFont
from streamlit_image_coordinates import streamlit_image_coordinates

import splitter as sp

PREVIEW_WIDTH = 900
COLUMNS = ["Name", "Page", "Position", "Include"]

st.set_page_config(page_title="Homework Splitter", page_icon="✂️", layout="wide")


@st.cache_resource(show_spinner="Reading pages…", max_entries=3)
def load_pages(files: tuple[tuple[str, bytes], ...]) -> list[sp.Page]:
    return sp.load_files(list(files))


# ------------------------------------------------------------ cut table


def cuts_to_df(cuts: list[sp.Cut]) -> pd.DataFrame:
    rows = [
        {"Name": c.name, "Page": c.page + 1, "Position": round(c.y * 100, 1), "Include": c.include}
        for c in cuts
    ]
    df = pd.DataFrame(rows, columns=COLUMNS)
    return df.sort_values(["Page", "Position"], ignore_index=True)


def df_to_cuts(df: pd.DataFrame, n_pages: int) -> list[sp.Cut]:
    cuts = []
    for i, row in df.iterrows():
        page, pos = row["Page"], row["Position"]
        if pd.isna(page) or pd.isna(pos):
            continue  # half-filled new row
        name = row["Name"] if isinstance(row["Name"], str) and row["Name"].strip() else f"Part {i + 1}"
        include = True if pd.isna(row["Include"]) else bool(row["Include"])
        page = min(max(int(page), 1), n_pages) - 1
        cuts.append(sp.Cut(page, min(max(float(pos), 0.0), 100.0) / 100, name.strip(), include))
    return sorted(cuts, key=lambda c: (c.page, c.y))


def set_table(df: pd.DataFrame) -> None:
    """Replace the cut table programmatically (resets the editor widget)."""
    st.session_state.table = df.sort_values(["Page", "Position"], ignore_index=True)
    st.session_state.table_version = st.session_state.get("table_version", 0) + 1


# -------------------------------------------------------------- drawing


def annotate_page(page: sp.Page, p: int, cuts: list[sp.Cut], segments: list[sp.Segment]) -> Image.Image:
    """Scaled page preview with cut lines, labels, and skipped areas greyed out."""
    img = page.image
    scale = PREVIEW_WIDTH / img.width
    img = img.resize((PREVIEW_WIDTH, round(img.height * scale))).convert("RGBA")
    w, h = img.size
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Grey out anything not covered by an included piece.
    covered = [(y0, y1) for seg in segments if seg.include for (sp_, y0, y1) in seg.slices if sp_ == p]
    covered.sort()
    y = 0.0
    for y0, y1 in covered + [(1.0, 1.0)]:
        if y0 > y:
            draw.rectangle([0, y * h, w, y0 * h], fill=(110, 110, 110, 110))
        y = max(y, y1)

    font = ImageFont.load_default(size=18)
    for cut in cuts:
        if cut.page != p:
            continue
        cy = round(cut.y * h)
        color = (229, 72, 77, 255) if cut.include else (130, 130, 130, 255)
        draw.rectangle([0, cy - 1, w, cy + 1], fill=color)
        label = cut.name + ("" if cut.include else " (skipped)")
        box = draw.textbbox((8, cy + 5), label, font=font)
        draw.rounded_rectangle([box[0] - 6, box[1] - 3, box[2] + 6, box[3] + 3], 8, fill=color)
        draw.text((8, cy + 5), label, font=font, fill=(255, 255, 255, 255))

    return Image.alpha_composite(img, overlay).convert("RGB")


# ----------------------------------------------------------------- page

st.title("✂️ Homework Splitter")
st.caption(
    "Upload your homework and get one file per question, ready for Gradescope. "
    "Nothing is stored; your files only live in this session."
)

uploads = st.file_uploader(
    "Homework PDF or photos (images are used in upload order)",
    type=["pdf", "png", "jpg", "jpeg", "webp"],
    accept_multiple_files=True,
)
if not uploads:
    st.info("Upload a PDF (or several photos of pages) to get started.")
    st.stop()

files = tuple((f.name, f.getvalue()) for f in uploads)
pages = load_pages(files)
if not pages:
    st.error("Couldn't read any pages from those files.")
    st.stop()

with st.sidebar:
    st.header("Find questions")
    mode_label = st.radio(
        "Method",
        ["Auto", "Question numbers in the text", "Blank space between answers"],
        help="Auto looks for printed question numbers (1., Problem 2, …) and falls back to "
        "blank-space detection for scans and photos.",
    )
    mode = {"Auto": "auto", "Question numbers in the text": "text"}.get(mode_label, "gaps")
    subparts = st.checkbox("Split sub-parts too: (a), (b), …")
    min_gap = st.slider(
        "Minimum blank gap (% of page height)", 1.0, 10.0, 3.0, 0.5,
        help="Only used for blank-space detection. Raise it if pieces are too small.",
    )
    redetect = st.button("Reset to detected cuts", width="stretch")
    st.divider()
    trim = st.checkbox("Trim blank space above and below each piece", value=True)

settings = (hashlib.sha1(b"".join(d for _, d in files)).hexdigest(), mode, subparts, min_gap)
if redetect or st.session_state.get("settings") != settings:
    cuts, used = sp.auto_cuts(pages, mode, subparts, min_gap / 100)
    set_table(cuts_to_df(cuts))
    st.session_state.settings = settings
    st.session_state.used = used

left, right = st.columns([3, 2], gap="large")

with right:
    used = st.session_state.used
    n_found = len(st.session_state.table)
    if used == "text":
        st.success(f"Found {n_found} pieces using question numbers in the PDF text.")
    elif mode == "text":
        st.warning("No question numbers found in the text, so blank-space detection was used.")
    else:
        st.success(f"Found {n_found} pieces using blank space between answers.")

    st.subheader("Pieces")
    st.caption(
        "Each row starts a new piece, which runs until the next row. Click a page on the left "
        "to add a cut. Edit a cell to rename or move one, or select a row and press Delete to remove it. "
        "Untick **Include** to leave a piece out (like a name/header block)."
    )
    edited = st.data_editor(
        st.session_state.table,
        key=f"table_{st.session_state.table_version}",
        num_rows="dynamic",
        hide_index=True,
        width="stretch",
        column_config={
            "Name": st.column_config.TextColumn(required=True),
            "Page": st.column_config.NumberColumn(min_value=1, max_value=len(pages), step=1, required=True),
            "Position": st.column_config.NumberColumn(
                "Starts at (% down)", min_value=0.0, max_value=100.0, step=0.5, format="%.1f %%", required=True
            ),
            "Include": st.column_config.CheckboxColumn(default=True),
        },
    )
    cuts = df_to_cuts(edited, len(pages))
    segments = sp.build_segments(pages, cuts)
    included = [s for s in segments if s.include]

    st.subheader("Download")
    if not included:
        st.warning("No pieces are included.")
    else:

        def make(kind: str):
            images = [(s.name, sp.render_segment(pages, s, trim)) for s in included]
            return sp.export(images, kind)[0]

        st.download_button(
            f"Combined PDF, one question per page ({len(included)} pages)",
            data=lambda: make("combined"),
            file_name="homework_split.pdf",
            mime="application/pdf",
            type="primary",
            width="stretch",
        )
        c1, c2 = st.columns(2)
        c1.download_button(
            "ZIP of PDFs", data=lambda: make("pdfzip"), file_name="homework_split_pdfs.zip",
            mime="application/zip", width="stretch",
        )
        c2.download_button(
            "ZIP of PNGs", data=lambda: make("pngzip"), file_name="homework_split_pngs.zip",
            mime="application/zip", width="stretch",
        )
        st.caption(
            "For Gradescope, the combined PDF is easiest: each page is one question, "
            "so matching pages to questions is one click each."
        )

    with st.expander("Preview pieces", expanded=False):
        for s in included:
            st.image(sp.render_segment(pages, s, trim), caption=s.name, width="stretch")

with left:
    st.subheader(f"Pages ({len(pages)})")
    last_click = st.session_state.setdefault("last_click", {})
    for p, page in enumerate(pages):
        st.caption(f"Page {p + 1} · {page.source}")
        click = streamlit_image_coordinates(
            annotate_page(page, p, cuts, segments),
            key=f"page_{p}",
            width="stretch",
            image_format="JPEG",
            jpeg_quality=85,
            cursor="crosshair",
        )
        if click and click.get("unix_time") != last_click.get(p):
            last_click[p] = click.get("unix_time")
            y = click["y"] / click["height"] * 100
            new_row = {"Name": f"Part {len(edited) + 1}", "Page": p + 1, "Position": round(y, 1), "Include": True}
            set_table(pd.concat([edited, pd.DataFrame([new_row])], ignore_index=True))
            st.rerun()
