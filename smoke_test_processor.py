"""
Quick smoke test for the enhanced document processor.
Runs both PDF and EPUB inputs (when available) through process_document_enhanced
to verify the pipeline stays healthy.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from enhanced_processor import process_document_enhanced
from reader3 import save_to_pickle


def run_smoke(file_path: Path) -> int:
    """Process a single document and report how many chapters were produced."""
    if not file_path.exists():
        print(f"[skip] {file_path} not found.")
        return 0

    with tempfile.TemporaryDirectory(prefix="reader3_smoke_") as tmp_dir:
        output_dir = Path(tmp_dir) / f"{file_path.stem}_data"
        book = process_document_enhanced(str(file_path), str(output_dir))
        save_to_pickle(book, str(output_dir))

        chapter_count = len(book.spine)
        label = "PDF" if file_path.suffix.lower() == ".pdf" else "EPUB"
        print(f"[ok] {label} '{file_path.name}' => {chapter_count} sections.")
        return chapter_count


def main() -> None:
    parser = argparse.ArgumentParser(description="Smoke test for enhanced processor.")
    parser.add_argument("--pdf", type=Path, default=Path("sample_document.pdf"),
                        help="Path to a PDF document to test.")
    parser.add_argument("--epub", type=Path, default=Path("alice.epub"),
                        help="Path to an EPUB document to test.")
    args = parser.parse_args()

    total_sections = 0
    total_sections += run_smoke(args.pdf)
    total_sections += run_smoke(args.epub)

    if total_sections == 0:
        print("No documents processed. Provide --pdf/--epub paths to exercise the pipeline.")
        sys.exit(1)

    print(f"Smoke test complete ({total_sections} sections processed).")


if __name__ == "__main__":
    main()
