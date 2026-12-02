# homework-splitter

Splits completed homework PDFs (or photos of pages) into one file per question, ready to upload to Gradescope.

## How it works

1. Upload a PDF, or several page photos (PNG/JPG/WEBP).
2. The app finds where each question starts:
   - **Question numbers in the text**: lines at the left margin like `1.`, `2)`, `Problem 3`, `Question 4`. A numbered list *inside* a question is skipped because its numbers don't continue the sequence. You can also split sub-parts like `(a)`, `(b)`.
   - **Blank space between answers**: for scans and handwriting with no text layer, it cuts in the middle of tall blank bands.
   - **Auto** tries the text first and falls back to blank space.
3. Adjust the result: click a page to add a cut, or edit, delete, rename, or exclude rows in the table. A question can continue across page breaks.
4. Download one of:
   - **Combined PDF, one question per page.** This is the easiest for Gradescope, since each page matches one question.
   - A ZIP of separate PDFs
   - A ZIP of PNG images

## Run it

Run these from inside the project folder. If you don't have the code yet, clone it first:

```bash
git clone https://github.com/DevinLu20/homework-splitter.git
cd homework-splitter
```

If you already have it, `cd` into that folder instead, for example `cd ~/Desktop/github/homework-splitter`. Then:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/streamlit run app.py
```

Then open http://localhost:8501.

## Files

- `splitter.py`: loading, detection, and export logic. It's plain Python with no Streamlit, so it works from scripts too.
- `app.py`: the Streamlit web interface.
