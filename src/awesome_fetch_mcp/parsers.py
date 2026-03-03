import io
from bs4 import BeautifulSoup
import markdownify
import fitz  # PyMuPDF
from PIL import Image
from docx import Document
from openpyxl import load_workbook
from pptx import Presentation
from typing import Dict, Any, List

def parse_html(html_content: str, mode: str) -> str:
    """Parses HTML into Markdown."""
    soup = BeautifulSoup(html_content, 'html.parser')

    if mode == "metadata":
        title = soup.title.string if soup.title else "No Title"
        description = ""
        meta_desc = soup.find("meta", attrs={"name": "description"})
        if meta_desc and meta_desc.get("content"):
            description = meta_desc["content"]
        return f"# {title}\n\n**Description:** {description}"

    # Remove script and style tags for full/outline modes
    for element in soup(["script", "style", "noscript", "meta"]):
        element.decompose()

    if mode == "outline":
        # Extract headers
        headers = soup.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6'])
        outline = ""
        for header in headers:
            level = int(header.name[1])
            outline += f"{'#' * level} {header.get_text(strip=True)}\n"
        return outline
    else:  # mode == "full"
        # Convert the simplified HTML to markdown
        text = markdownify.markdownify(str(soup), heading_style="ATX")
        # remove multiple newlines
        import re
        text = re.sub(r'\n{3,}', '\n\n', text)
        return text.strip()

def extract_pdf(pdf_bytes: bytes, extract_images: bool = False) -> Dict[str, Any]:
    """Extracts text and optionally images from a PDF."""
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    text = ""
    images = []

    for page_num in range(len(doc)):
        page = doc.load_page(page_num)
        text += page.get_text("text") + "\n\n"

        if extract_images:
            pix = page.get_pixmap()
            img_bytes = pix.tobytes("png")
            images.append({
                "page": page_num + 1,
                "data": img_bytes
            })

    return {"text": text.strip(), "images": images}

def extract_docx(docx_bytes: bytes) -> str:
    """Extracts text from a Word document."""
    doc = Document(io.BytesIO(docx_bytes))
    text = []
    for para in doc.paragraphs:
        text.append(para.text)
    return "\n\n".join(text)

def extract_xlsx(xlsx_bytes: bytes) -> str:
    """Extracts text from an Excel spreadsheet."""
    wb = load_workbook(io.BytesIO(xlsx_bytes), data_only=True)
    text = []
    for sheet_name in wb.sheetnames:
        sheet = wb[sheet_name]
        text.append(f"# Sheet: {sheet_name}")
        for row in sheet.iter_rows(values_only=True):
            row_text = "\t".join([str(cell) if cell is not None else "" for cell in row])
            if row_text.strip():
                text.append(row_text)
        text.append("\n")
    return "\n".join(text)

def extract_pptx(pptx_bytes: bytes) -> str:
    """Extracts text from a PowerPoint presentation."""
    prs = Presentation(io.BytesIO(pptx_bytes))
    text = []
    for i, slide in enumerate(prs.slides):
        text.append(f"# Slide {i + 1}")
        for shape in slide.shapes:
            if hasattr(shape, "text"):
                text.append(shape.text)
        text.append("\n")
    return "\n".join(text)

def process_image(img_bytes: bytes, max_dim: int = 2048) -> bytes:
    """Resizes an image if it exceeds max_dim."""
    img = Image.open(io.BytesIO(img_bytes))

    # Check dimensions
    width, height = img.size
    if width > max_dim or height > max_dim:
        # Resize maintaining aspect ratio
        if width > height:
            new_width = max_dim
            new_height = int((height / width) * max_dim)
        else:
            new_height = max_dim
            new_width = int((width / height) * max_dim)

        img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)

    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()
