import os
import pickle
import re
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Optional, List, Tuple

from fastapi import FastAPI, Request, HTTPException, UploadFile, File
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from reader3 import Book, BookMetadata, ChapterContent, TOCEntry, process_epub, save_to_pickle

app = FastAPI()
templates = Jinja2Templates(directory="templates")

# Where are the book folders located?
BOOKS_DIR = "."
MAX_UPLOAD_SIZE = 50 * 1024 * 1024  # 50MB
ALLOWED_UPLOAD_EXTENSIONS = {"epub", "pdf"}

@lru_cache(maxsize=10)
def load_book_cached(folder_name: str) -> Optional[Book]:
    """
    Loads the book from the pickle file.
    Cached so we don't re-read the disk on every click.
    """
    file_path = os.path.join(BOOKS_DIR, folder_name, "book.pkl")
    if not os.path.exists(file_path):
        return None

    try:
        with open(file_path, "rb") as f:
            book = pickle.load(f)
        return book
    except Exception as e:
        print(f"Error loading book {folder_name}: {e}")
        return None

@app.get("/", response_class=HTMLResponse)
async def library_view(request: Request):
    """Lists all available processed books."""
    books = []

    # Scan directory for folders ending in '_data' that have a book.pkl
    if os.path.exists(BOOKS_DIR):
        for item in os.listdir(BOOKS_DIR):
            if item.endswith("_data") and os.path.isdir(item):
                # Try to load it to get the title
                book = load_book_cached(item)
                if book:
                    books.append({
                        "id": item,
                        "title": book.metadata.title,
                        "author": ", ".join(book.metadata.authors),
                        "chapters": len(book.spine)
                    })

    return templates.TemplateResponse("library.html", {"request": request, "books": books})

@app.get("/read/{book_id}", response_class=HTMLResponse)
async def redirect_to_first_chapter(book_id: str):
    """Helper to just go to chapter 0."""
    return await read_chapter(book_id=book_id, chapter_index=0)

@app.get("/read/{book_id}/{chapter_index}", response_class=HTMLResponse)
async def read_chapter(request: Request, book_id: str, chapter_index: int):
    """The main reader interface."""
    book = load_book_cached(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")

    if chapter_index < 0 or chapter_index >= len(book.spine):
        raise HTTPException(status_code=404, detail="Chapter not found")

    current_chapter = book.spine[chapter_index]

    # Calculate Prev/Next links
    prev_idx = chapter_index - 1 if chapter_index > 0 else None
    next_idx = chapter_index + 1 if chapter_index < len(book.spine) - 1 else None

    return templates.TemplateResponse("reader.html", {
        "request": request,
        "book": book,
        "current_chapter": current_chapter,
        "chapter_index": chapter_index,
        "book_id": book_id,
        "prev_idx": prev_idx,
        "next_idx": next_idx
    })

@app.get("/read/{book_id}/images/{image_name}")
async def serve_image(book_id: str, image_name: str):
    """
    Serves images specifically for a book.
    The HTML contains <img src="images/pic.jpg">.
    The browser resolves this to /read/{book_id}/images/pic.jpg.
    """
    # Security check: ensure book_id is clean
    safe_book_id = os.path.basename(book_id)
    safe_image_name = os.path.basename(image_name)

    img_path = os.path.join(BOOKS_DIR, safe_book_id, "images", safe_image_name)

    if not os.path.exists(img_path):
        raise HTTPException(status_code=404, detail="Image not found")

    return FileResponse(img_path)


@app.post("/upload")
async def upload_documents(files: List[UploadFile] = File(...)):
    """Handle multiple file format uploads and process them with granular feedback."""
    if not files:
        return JSONResponse({
            "success": False,
            "processed_count": 0,
            "failed_count": 0,
            "results": [],
            "error": "No files received"
        }, status_code=400)

    from enhanced_processor import process_document_enhanced

    results = []
    processed_count = 0

    for upload in files:
        original_name = Path(upload.filename or "untitled").name
        result = {
            "filename": original_name,
            "success": False,
            "message": ""
        }

        if not upload.filename:
            result["message"] = "Missing filename."
            results.append(result)
            await upload.close()
            continue

        ext = Path(upload.filename).suffix.lower().lstrip(".")
        if ext not in ALLOWED_UPLOAD_EXTENSIONS:
            result["message"] = f"Unsupported file type '.{ext}'. Allowed: EPUB, PDF."
            results.append(result)
            await upload.close()
            continue

        temp_file_path = None

        try:
            temp_file_path, bytes_written = await _stream_upload_to_temp(upload)
            base_name = Path(upload.filename).stem
            output_dir, folder_name = _prepare_output_directory(base_name)

            if ext == "epub":
                book_obj = process_epub(temp_file_path, output_dir)
            else:
                book_obj = process_document_enhanced(temp_file_path, output_dir)

            save_to_pickle(book_obj, output_dir)
            load_book_cached.cache_clear()

            result.update({
                "success": True,
                "message": "Processed successfully.",
                "bytes": bytes_written,
                "book_id": folder_name
            })
            processed_count += 1

        except ImportError as e:
            result["message"] = f"PDF processing not available: {e}. Install PyMuPDF."
        except ValueError as e:
            result["message"] = str(e)
        except Exception as e:
            result["message"] = f"Error processing file: {e}"
        finally:
            if temp_file_path and os.path.exists(temp_file_path):
                os.unlink(temp_file_path)
            await upload.close()

        results.append(result)

    overall_success = processed_count > 0
    response = {
        "success": overall_success,
        "processed_count": processed_count,
        "failed_count": len(results) - processed_count,
        "results": results
    }

    status_code = 200 if overall_success else 400
    return JSONResponse(response, status_code=status_code)


def _slugify(value: str) -> str:
    """Normalize filenames for folder usage."""
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    value = value.strip("-")
    return value or "book"


def _prepare_output_directory(base_name: str) -> Tuple[str, str]:
    """Create a unique, sanitized output directory for the uploaded file."""
    slug = _slugify(base_name)
    candidate = slug
    counter = 2

    while True:
        folder_name = f"{candidate}_data"
        full_path = os.path.join(BOOKS_DIR, folder_name)
        if not os.path.exists(full_path):
            os.makedirs(full_path, exist_ok=True)
            return full_path, folder_name
        candidate = f"{slug}-{counter}"
        counter += 1


async def _stream_upload_to_temp(upload: UploadFile) -> Tuple[str, int]:
    """Stream upload contents to a temporary file enforcing max-size limits."""
    suffix = Path(upload.filename or "").suffix
    chunk_size = 1024 * 1024  # 1MB
    bytes_written = 0

    temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=suffix or "")
    temp_path = temp_file.name

    try:
        while True:
            chunk = await upload.read(chunk_size)
            if not chunk:
                break

            if bytes_written + len(chunk) > MAX_UPLOAD_SIZE:
                raise ValueError(f"File exceeds {MAX_UPLOAD_SIZE // (1024 * 1024)}MB limit.")

            temp_file.write(chunk)
            bytes_written += len(chunk)
    except Exception:
        temp_file.close()
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        raise
    else:
        temp_file.close()
        return temp_path, bytes_written

if __name__ == "__main__":
    import uvicorn
    print("Starting server at http://127.0.0.1:8124")
    uvicorn.run(app, host="127.0.0.1", port=8124)
