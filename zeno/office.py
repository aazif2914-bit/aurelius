"""Office documents: Word, Excel, PowerPoint and PDF generation.

Backed by optional libraries (python-docx, openpyxl, python-pptx, reportlab
— see requirements-optional.txt). Without them, functions return an honest
detail instead of failing the command.
"""
from __future__ import annotations

import csv
import io
import re
from pathlib import Path

from .config import DATA_DIR

OFFICE_DIR = DATA_DIR / "office"


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "document").lower()).strip("-")
    return (s or "document")[:40]


def _out(name: str, ext: str) -> Path:
    OFFICE_DIR.mkdir(parents=True, exist_ok=True)
    return OFFICE_DIR / f"{_slug(name)}.{ext}"


def _missing(lib: str, pip_name: str) -> dict:
    return {"ok": False, "detail": f"{lib} not installed — run: pip install {pip_name}"}


def make_docx(title: str, lines: list[str]) -> dict:
    try:
        from docx import Document
    except ImportError:
        return _missing("python-docx", "python-docx")
    doc = Document()
    doc.add_heading(title or "Document", level=1)
    for line in lines:
        doc.add_paragraph(line)
    path = _out(title, "docx")
    doc.save(str(path))
    return {"ok": True, "path": str(path)}


def make_xlsx(title: str, rows: list[list[str]]) -> dict:
    try:
        from openpyxl import Workbook
    except ImportError:
        return _missing("openpyxl", "openpyxl")
    wb = Workbook()
    ws = wb.active
    ws.title = (title or "Sheet")[:31]
    for row in rows:
        ws.append(row)
    path = _out(title, "xlsx")
    wb.save(str(path))
    return {"ok": True, "path": str(path)}


def parse_rows(text: str) -> list[list[str]]:
    """Parse ';'-separated rows of '|'-separated cells (shell-friendly)."""
    rows = []
    for chunk in (text or "").split(";"):
        cells = [c.strip() for c in chunk.split("|")]
        if any(cells):
            rows.append(cells)
    return rows


def parse_csv_rows(text: str) -> list[list[str]]:
    try:
        return [row for row in csv.reader(io.StringIO(text or "")) if any(row)]
    except Exception:
        return parse_rows(text)


def make_pptx(title: str, bullets: list[str]) -> dict:
    try:
        from pptx import Presentation
        from pptx.util import Inches
    except ImportError:
        return _missing("python-pptx", "python-pptx")
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[0])
    slide.shapes.title.text = title or "Presentation"
    if len(slide.placeholders) > 1:
        tf = slide.placeholders[1].text_frame
        tf.text = bullets[0] if bullets else ""
        for b in bullets[1:]:
            tf.add_paragraph().text = b
    body = prs.slides.add_slide(prs.slide_layouts[1])
    body.shapes.title.text = "Agenda"
    tf = body.shapes.placeholders[1].text_frame if len(body.shapes.placeholders) > 1 else None
    if tf is not None:
        tf.text = bullets[0] if bullets else "Overview"
        for b in bullets[1:]:
            tf.add_paragraph().text = b
    path = _out(title, "pptx")
    prs.save(str(path))
    return {"ok": True, "path": str(path)}


def make_pdf(title: str, lines: list[str]) -> dict:
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas as pdf_canvas
    except ImportError:
        return _missing("reportlab", "reportlab")
    path = _out(title, "pdf")
    c = pdf_canvas.Canvas(str(path), pagesize=A4)
    width, height = A4
    y = height - 54
    c.setFont("Helvetica-Bold", 16)
    c.drawString(54, y, (title or "Document")[:80])
    y -= 30
    c.setFont("Helvetica", 11)
    for line in lines:
        for chunk in [line[i:i + 95] for i in range(0, max(len(line), 1), 95)] or [""]:
            if y < 54:
                c.showPage()
                y = height - 54
                c.setFont("Helvetica", 11)
            c.drawString(54, y, chunk[:95])
            y -= 16
    c.save()
    return {"ok": True, "path": str(path)}


def merge_pdfs(paths: list[str], out_name: str = "merged") -> dict:
    """Merge PDFs with pypdf (optional dependency)."""
    try:
        from pypdf import PdfWriter
    except ImportError:
        return _missing("pypdf", "pypdf")
    writer = PdfWriter()
    for raw in paths:
        with open(raw, "rb") as fh:
            for page in __import__("pypdf").PdfReader(fh).pages:
                writer.add_page(page)
    path = _out(out_name, "pdf")
    with open(path, "wb") as fh:
        writer.write(fh)
    return {"ok": True, "path": str(path), "pages": len(writer.pages)}


def extract_pdf_text(path: str, max_chars: int = 4000) -> dict:
    """Extract text from a PDF with pypdf (optional dependency)."""
    try:
        from pypdf import PdfReader
    except ImportError:
        return _missing("pypdf", "pypdf")
    try:
        reader = PdfReader(path)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "detail": str(e)[:250]}
    text = "\n".join((p.extract_text() or "") for p in reader.pages)
    return {"ok": True, "pages": len(reader.pages), "text": text[:max_chars]}


def ingest_document(memory, path: str) -> dict:
    """Extract text from a local PDF, DOCX, or UTF-8 text file and store sourced facts."""
    src = Path((path or "").strip().strip('"').strip("'"))
    if not src.is_file():
        return {"ok": False, "detail": f"File not found: {src}"}
    ext = src.suffix.lower()
    raw = ""
    if ext == ".pdf":
        res = extract_pdf_text(str(src), max_chars=24_000)
        if not res.get("ok"):
            return res
        raw = res.get("text") or ""
    elif ext == ".docx":
        try:
            from docx import Document
        except ImportError:
            return _missing("python-docx", "python-docx")
        try:
            doc = Document(str(src))
            raw = "\n".join(p.text for p in doc.paragraphs if p.text.strip())[:24_000]
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "detail": str(e)[:250]}
    elif ext in {".txt", ".md", ".csv", ".log", ".json"}:
        try:
            raw = src.read_text(encoding="utf-8", errors="replace")[:24_000]
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "detail": str(e)[:250]}
    else:
        return {"ok": False, "detail": f"Unsupported file type {ext!r}. Use PDF, DOCX, TXT, MD, CSV, LOG, or JSON."}
    clean = " ".join(raw.split()).strip()
    if not clean:
        return {"ok": False, "detail": f"No readable text found in {src.name}."}
    source_tag = str(src.resolve())
    memory.add_knowledge("document", source_tag, source_tag, src.name, raw[:20_000])
    chunks = [clean[i:i + 900] for i in range(0, len(clean), 900)][:12]
    added = 0
    for idx, chunk in enumerate(chunks, 1):
        added += memory.remember(f"{src.name} [{idx}]: {chunk}", source=source_tag, topic=src.stem[:80]) > 0
    memory.audit("office", "ingest_document", f"{src.name} facts={added}")
    return {"ok": True, "title": src.name, "facts": added, "chars": len(clean),
            "preview": clean[:400], "detail": f"Indexed {src.name}: {added} new sourced facts saved."}
