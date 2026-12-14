"""Page-by-page PDF loader with Markdown table extraction and PNG vision fallback."""

import base64
import sys
from pathlib import Path

import pymupdf
import pymupdf4llm

from lease_lens.schemas import LoadedDocument, PageText

# Pages with fewer characters than this are likely scanned images needing OCR/vision.
MIN_TEXT_CHARS_PER_PAGE = 40


def _validate_pdf_path(path: str | Path) -> Path:
    """Validate that the given path points to an existing .pdf file."""
    pdf_path = Path(path)
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF file not found: {pdf_path}")
    if not pdf_path.is_file():
        raise ValueError(f"Path is not a file: {pdf_path}")
    if pdf_path.suffix.lower() != ".pdf":
        raise ValueError(f"Expected a .pdf file, got: {pdf_path.name}")
    return pdf_path


def estimate_tokens(text: str) -> int:
    """Estimate LLM token count (~4 chars/token) for quick context-window budgeting."""
    if not text:
        return 0
    return max(1, len(text) // 4)


def load_pdf(path: str | Path) -> LoadedDocument:
    """Load a PDF file and return page-indexed plain text, markdown, and OCR flags."""
    pdf_path = _validate_pdf_path(path)

    # Disable pymupdf4llm's built-in OCR check (we route scanned pages to Vision PNG)
    # and keep stdout completely clean for MCP stdio JSON-RPC framing.
    md_chunks = pymupdf4llm.to_markdown(
        str(pdf_path), page_chunks=True, use_ocr=False
    )

    pages: list[PageText] = []
    with pymupdf.open(pdf_path) as doc:
        for index, page in enumerate(doc, start=1):
            text = page.get_text("text").strip()
            char_count = len(text)
            chunk_idx = index - 1
            markdown = (
                md_chunks[chunk_idx].get("text", "").strip()
                if chunk_idx < len(md_chunks)
                else ""
            )
            pages.append(
                PageText(
                    page_number=index,
                    text=text,
                    markdown=markdown,
                    char_count=char_count,
                    needs_ocr=char_count < MIN_TEXT_CHARS_PER_PAGE,
                )
            )

    return LoadedDocument(
        file_name=pdf_path.name,
        file_path=str(pdf_path.resolve()),
        page_count=len(pages),
        pages=pages,
    )


def render_page_as_png_base64(
    path: str | Path, page_number: int, dpi: int = 150
) -> str:
    """Render a 1-based PDF page as a base64-encoded PNG image for vision LLMs."""
    pdf_path = _validate_pdf_path(path)
    with pymupdf.open(pdf_path) as doc:
        if page_number < 1 or page_number > len(doc):
            raise ValueError(
                f"page_number {page_number} out of range (1..{len(doc)}) for {pdf_path.name}"
            )
        pixmap = doc[page_number - 1].get_pixmap(dpi=dpi)
        png_bytes = pixmap.tobytes("png")
    return base64.b64encode(png_bytes).decode("utf-8")


def render_page_as_jpeg_base64(
    path: str | Path, page_number: int, dpi: int = 120, quality: int = 80
) -> str:
    """Render a 1-based PDF page as a compact base64 JPEG to minimize vision RAM/payload."""
    pdf_path = _validate_pdf_path(path)
    with pymupdf.open(pdf_path) as doc:
        if page_number < 1 or page_number > len(doc):
            raise ValueError(
                f"page_number {page_number} out of range (1..{len(doc)}) for {pdf_path.name}"
            )
        pixmap = doc[page_number - 1].get_pixmap(
            dpi=dpi, colorspace=pymupdf.csRGB, alpha=False
        )
        jpg_bytes = pixmap.tobytes("jpeg", jpg_quality=quality)
    return base64.b64encode(jpg_bytes).decode("utf-8")


def _main() -> None:
    if len(sys.argv) < 2:
        print("Usage: uv run python -m lease_lens.pdf_loader <path-to-pdf>")
        sys.exit(1)

    doc = load_pdf(sys.argv[1])
    print(f"File: {doc.file_name} ({doc.page_count} pages)")
    for page in doc.pages:
        status = "NEEDS_OCR" if page.needs_ocr else "TEXT_OK"
        print(
            f"  Page {page.page_number}: {page.char_count} chars, "
            f"~{estimate_tokens(page.markdown or page.text)} tokens [{status}]"
        )

    print("\n--- Preview (first 500 chars) ---")
    print(doc.full_markdown[:500])


if __name__ == "__main__":
    _main()
