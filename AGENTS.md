# AGENTS.md

Guidance for AI coding agents and contributors working in this repo.

## Project

A Streamlit web app that splits homework PDFs or photos into one file per question, for Gradescope. [SPEC.md](SPEC.md) describes the intended behavior. Read it before changing detection or export behavior, and update it when that behavior changes.

## Layout

- `splitter.py`: all the core logic: loading, detection, segmentation, rendering and export. It is pure Python (PyMuPDF, Pillow, NumPy). **It must not import Streamlit.**
- `app.py`: the Streamlit UI only. It holds state, widgets and drawing, and it calls into `splitter.py`.
- `requirements.txt`: runtime dependencies.

## Setup and run

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/streamlit run app.py
```

## Conventions

- Positions are **fractions** (0 to 1) of page width or height, never pixels, everywhere except inside rendering code. The UI table shows percentages.
- Page indices are 0-based in code and 1-based in the UI.
- Import PyMuPDF as `pymupdf`, not the deprecated `fitz`.
- Keep detection heuristics as named regexes or constants at the top of their section in `splitter.py`.
- Never write user files to disk or send them over the network. Everything stays in memory.
- When `app.py` changes the cut table from code, use `set_table()`. It bumps the editor's widget key; without that, `st.data_editor` would apply stale edits.
- Prefer `width="stretch"` over the deprecated `use_container_width`.

## Testing

There is no test suite yet. To check logic changes, generate a PDF with PyMuPDF and run `splitter` functions directly:

```python
import splitter as sp
pages = sp.load_files([("hw.pdf", open("hw.pdf", "rb").read())])
cuts, used = sp.auto_cuts(pages, "auto", subparts=True)
segments = sp.build_segments(pages, cuts)
```

The acceptance checks in SPEC.md are the expected results. If you add tests, put them in `tests/` and use pytest.

## Don'ts

- Don't add a backend database, accounts or file storage.
- Don't commit `.venv/`, sample homework, or generated exports.
