# Homework Splitter: Specification

## Purpose

Students often finish homework as one PDF, or as a set of phone photos. Gradescope and similar sites want each question's answer matched to its own page or file. Homework Splitter takes the finished homework and produces one piece per question, ready to upload.

## Users and constraints

- Students uploading their own homework. Assume a non-technical user.
- Files are personal. Nothing is written to disk or sent to a third party. Uploaded data lives only in memory for the Streamlit session.
- It should work with typed PDFs (LaTeX, Word, a filled template), annotated PDFs (GoodNotes, Notability), scans, and phone photos.

## Inputs

| Input | Handling |
|---|---|
| PDF (one or more) | Each page is rendered at 150 DPI. The text layer is extracted line by line, with left-edge and top positions saved as fractions of the page. |
| PNG / JPG / JPEG / WEBP | Each image is one page. EXIF rotation is applied, and images wider than 2000 px are downscaled. There is no text layer. |
| Several files | Pages are concatenated in upload order. |

## Core model

- **Page:** a rendered image, plus any text lines.
- **Cut:** `(page, y, name, include)`. `y` is a fraction from 0 (top) to 1 (bottom). A cut marks where a piece *starts*.
- **Segment (piece):** runs from one cut to the next cut, or to the end of the document. It can span several pages, as a list of `(page, y0, y1)` slices. Content above the first cut is dropped.
- **Include:** excluded pieces are greyed out in the preview and left out of every export.

## Detection

Detection gives a starting point that the user then corrects. It must never be the only way to get a result.

### Text mode (`detect_by_text`)
Only lines within 8% of page width of the page's leftmost text are considered.
- **Keyword markers** are always accepted: `Problem 3`, `Question 4`, `Exercise 2`, `Task 1`, `Q5`, `Problem #2`, `Problem 1.3`.
- **Bare numbers** like `1.`, `2)` and `3:` are accepted only for the first number seen, or when the number is exactly the previous one plus 1. This stops numbered lists inside a question from creating cuts.
- **Sub-parts** are optional: `(a)`, `a)`, `a.` and `(i)`, `(ii)` and so on, accepted only in sequence. Part (a) stays with the question's stem, so it renames the question's cut to `Q2(a)` instead of adding a cut. Later parts add cuts.
- Each cut is placed just above the line, and cuts closer than 1.5% of page height on the same page are merged.

### Gap mode (`detect_by_gaps`)
Each page is downscaled to 400 px wide, with 5% side margins ignored. A row counts as blank when at most 0.4% of its pixels are darker than 150 out of 255, so light ruled lines count as blank. A cut goes in the middle of every blank band at least `min_gap` tall (3% of page height by default). Bands touching the top or bottom of a page are ignored.

### Auto mode
Auto runs text mode first and falls back to gap mode if text mode finds nothing.

### Leading cut
`auto_cuts` always returns a cut at page 1, y = 0:
- In text mode, if the first marker is lower on the page, that first piece is named `Header` and excluded.
- Otherwise, the first piece is `Part 1`, or the first question when it starts at the top.

## Editing (UI)

- Pages are shown with red cut lines and name labels. Excluded areas are greyed out.
- Clicking a page adds a cut at the click height.
- A table lists the cuts with columns **Name / Page / Starts at (% down) / Include**. Rows can be added, edited and deleted.
- Changing the detection settings or clicking **Reset to detected cuts** runs detection again and replaces manual edits.

## Output

Every included piece is rendered by stacking its slices into one image. By default, blank rows above and below are trimmed, leaving 16 px of padding.

| Export | Contents |
|---|---|
| Combined PDF | One page per piece, 612 pt (letter) wide, with height following the image. JPEG quality 90. This is the recommended export for Gradescope. |
| ZIP of PDFs | `01_Q1.pdf`, `02_Q2(a).pdf`, … |
| ZIP of PNGs | `01_Q1.png`, … |

Exports are generated only when their download button is clicked.

## Out of scope (for now)

- OCR of handwriting or scanned question numbers
- AI or vision-model question detection
- Splitting side by side (columns)
- Auto-matching to Gradescope's question list, or uploading for the user
- HEIC input

## Acceptance checks

1. A typed two-page PDF with `1.`, `2.` (with an inner `1.` list), `3.` (running onto page 2) and `Problem 4` gives Header (excluded), Q1, Q2, Q3 (two slices) and Q4.
2. With sub-parts on, `2. … (a) … (b)` gives `Q2(a)` (the stem plus part a) and `Q2(b)`.
3. A photo with no text falls back to gap mode and gives at least one cut when the answers are separated by blank space.
4. The combined PDF has exactly one page per included piece.
