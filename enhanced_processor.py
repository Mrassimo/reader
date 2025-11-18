"""
Simple enhanced processor for reader3 that adds PDF and basic multi-format support.
Designed to work alongside the original reader3 without breaking it.
"""

import html
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Iterable, List

try:
    import fitz  # PyMuPDF
    PDF_AVAILABLE = True
except ImportError:
    PDF_AVAILABLE = False

DEFAULT_LANGUAGE = "en"
MAX_WORDS_PER_CHAPTER = 800


def process_pdf(pdf_path: str, output_dir: str, *, max_words: int = MAX_WORDS_PER_CHAPTER):
    """Process PDF using PyMuPDF with the same interface as reader3."""
    if not PDF_AVAILABLE:
        raise ImportError("PyMuPDF not available. Install with: pip install pymupdf")

    os.makedirs(output_dir, exist_ok=True)
    print(f"Processing PDF: {pdf_path}")

    doc = fitz.open(pdf_path)
    metadata = _build_metadata(pdf_path, doc.metadata or {})

    chapters = []
    order_counter = 0

    from reader3 import Book, BookMetadata, ChapterContent, TOCEntry

    for page_num in range(len(doc)):
        page = doc[page_num]
        text = page.get_text()
        if not text.strip():
            continue

        chunks = list(_chunk_plain_text(text, max_words=max_words))
        if not chunks:
            continue

        for chunk_idx, chunk_text in enumerate(chunks):
            title_suffix = f" (Part {chunk_idx + 1})" if len(chunks) > 1 else ""
            chapter_title = f"Page {page_num + 1}{title_suffix}"
            chapter_id = f"page_{page_num}_{chunk_idx}"
            href = f"{chapter_id}.html"

            chapter = ChapterContent(
                id=chapter_id,
                href=href,
                title=chapter_title,
                content=_render_page_html(chapter_title, chunk_text),
                text=chunk_text.strip(),
                order=order_counter
            )
            chapters.append(chapter)
            order_counter += 1

    doc.close()

    toc_entries = [
        TOCEntry(
            title=chapter.title,
            href=chapter.href,
            file_href=chapter.href,
            anchor=""
        )
        for chapter in chapters
    ]

    book = Book(
        metadata=metadata,
        spine=chapters,
        toc=toc_entries,
        images={},
        source_file=os.path.basename(pdf_path),
        processed_at=datetime.utcnow().isoformat(),
        version="3.0"
    )

    return book


def process_document_enhanced(file_path: str, output_dir: str):
    """Enhanced document processing that handles multiple formats."""
    ext = Path(file_path).suffix.lower()

    if ext == ".pdf":
        return process_pdf(file_path, output_dir)
    if ext == ".epub":
        from reader3 import process_epub
        return process_epub(file_path, output_dir)
    raise ValueError(f"Unsupported format: {ext}. Supported: PDF, EPUB")


def _chunk_plain_text(text: str, *, max_words: int) -> Iterable[str]:
    """Split raw text into roughly max_words word chunks while preserving paragraphs."""
    paragraphs = [para.strip() for para in re.split(r"\n\s*\n", text) if para.strip()]
    if not paragraphs:
        paragraphs = [text.strip()]

    current: List[str] = []
    current_count = 0

    for para in paragraphs:
        words = para.split()
        word_count = len(words)
        if not words:
            continue

        if current and current_count + word_count > max_words:
            yield "\n\n".join(current)
            current = [para]
            current_count = word_count
        else:
            current.append(para)
            current_count += word_count

    if current:
        yield "\n\n".join(current)


def _render_page_html(title: str, chunk_text: str) -> str:
    """Build a simple HTML fragment for a PDF chunk."""
    paragraphs = [line.strip() for line in chunk_text.splitlines() if line.strip()]
    if not paragraphs:
        html_paragraphs = "<p>&nbsp;</p>"
    else:
        html_paragraphs = "".join(f"<p>{html.escape(para)}</p>" for para in paragraphs)

    return f"<div class='page'><h2>{html.escape(title)}</h2>{html_paragraphs}</div>"


def _build_metadata(pdf_path: str, raw_metadata: dict):
    """Convert PyMuPDF metadata dict into reader3.BookMetadata."""
    from reader3 import BookMetadata

    title = raw_metadata.get("title") or Path(pdf_path).stem
    author = raw_metadata.get("author")
    subject = raw_metadata.get("subject")

    return BookMetadata(
        title=title,
        language=raw_metadata.get("language") or DEFAULT_LANGUAGE,
        authors=[author] if author else [],
        description=subject or f"PDF processed from {os.path.basename(pdf_path)}",
        publisher=raw_metadata.get("producer"),
        date=raw_metadata.get("modDate") or raw_metadata.get("creationDate"),
        identifiers=[],
        subjects=[subject] if subject else []
    )
