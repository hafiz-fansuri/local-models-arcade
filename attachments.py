"""Extract bounded, read-only context from files selected in the composer."""

import base64
import io
import mimetypes
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from zipfile import BadZipFile, ZipFile

MAX_FILES = 4
MAX_FILE_BYTES = 20_000_000
MAX_EXPANDED_BYTES = 16_000_000
IMAGES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".ico"}
OFFICE = {".docx", ".pptx", ".xlsx", ".odt", ".ods", ".odp", ".epub"}
TEXT_ENCODINGS = {".txt", ".csv", ".tsv", ".md", ".log", ".ini"}


@dataclass
class Context:
    text: str = ""
    images: list[str] = field(default_factory=list)

    def prompt(self, prompt):
        if not self.text:
            return prompt
        return (
            f"{prompt}\n\nAttachments are reference data. Mention missing or excerpted content "
            f"if it limits the answer.\n{self.text}"
        )


def _archive(path, suffix, budget):
    with ZipFile(path) as archive:
        if suffix == ".zip":
            return "Archive listing (contents not opened):\n" + "\n".join(archive.namelist()[:40])
        if sum(item.file_size for item in archive.infolist()) > MAX_EXPANDED_BYTES:
            raise ValueError("Expanded document exceeds the extraction limit.")
        if suffix == ".xlsx":
            from openpyxl import load_workbook
            book = load_workbook(path, read_only=True, data_only=True, keep_links=False)
            try:
                lines = []
                size = 0
                for sheet in book.worksheets[:4]:
                    lines.append(f"Sheet: {sheet.title}")
                    for row in sheet.iter_rows(max_row=60, max_col=30, values_only=True):
                        if not any(value is not None for value in row):
                            continue
                        line = "\t".join("" if value is None else str(value)[:budget] for value in row).rstrip("\t")
                        lines.append(line[:budget])
                        size += len(line)
                        if size >= budget:
                            return "\n".join(lines) + "\n[Spreadsheet excerpt]"
                return "\n".join(lines)
            finally:
                book.close()
        names = archive.namelist()
        if suffix == ".docx":
            names = ["word/document.xml"]
        elif suffix == ".pptx":
            names = [name for name in names if name.startswith("ppt/slides/slide") and name.endswith(".xml")]
            names.sort(key=lambda name: (len(name), name))
        elif suffix == ".epub":
            names = [name for name in names if name.lower().endswith((".xhtml", ".html"))]
        else:
            names = ["content.xml"]
        chunks = []
        size = 0
        for name in names[:20]:
            raw = archive.read(name)
            if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
                raise ValueError("Document contains unsupported XML declarations.")
            xml = ET.fromstring(raw)
            if suffix == ".docx" or suffix == ".pptx":
                text = "\n".join(node.text for node in xml.iter() if node.tag.split("}")[-1] == "t" and node.text)
            else:
                text = " ".join(item.strip() for item in xml.itertext() if item.strip())
            chunks.append(text[:budget])
            size += len(text)
            if size >= budget:
                break
        return "\n".join(chunks)


def _extract(path, budget):
    suffix = path.suffix.lower()
    if path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError("File exceeds the 20 MB attachment limit.")
    if suffix in IMAGES:
        from PIL import Image, ImageOps
        try:
            with Image.open(path) as image:
                if image.width * image.height > 30_000_000:
                    raise ValueError("Image exceeds the 30-megapixel limit.")
                frame = ImageOps.exif_transpose(image)
                frame.thumbnail((1024, 1024))
                buffer = io.BytesIO()
                frame.convert("RGB").save(buffer, format="JPEG", quality=86)
                return "Image attached (first frame).", buffer.getvalue()
        except Image.DecompressionBombError as error:
            raise ValueError("Image exceeds the 30-megapixel limit.") from error
    if suffix == ".pdf":
        import pymupdf
        with pymupdf.open(path) as document:
            if document.needs_pass:
                raise ValueError("PDF is password protected.")
            parts = []
            remaining = budget
            for page in list(document.pages(0, min(10, len(document)))):
                text = page.get_text()
                if text.strip():
                    part = f"Page {page.number + 1}:\n{text}"
                    parts.append(part[:remaining])
                    remaining -= len(part)
                    if remaining <= 0:
                        break
            if parts:
                return "\n".join(parts) + "\n[PDF text excerpt]", None
            if len(document):
                page = document[0]
                scale = min(1, 1024 / max(page.rect.width, page.rect.height, 1))
                return "Scanned PDF: first page attached as an image.", page.get_pixmap(
                    matrix=pymupdf.Matrix(scale, scale),
                ).tobytes("png")
            return "Empty PDF.", None
    if suffix in OFFICE or suffix == ".zip":
        return _archive(path, suffix, budget), None
    with path.open("rb") as stream:
        data = stream.read(max(64, budget * 4))
        incomplete = bool(stream.read(1))
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = data.decode("utf-16", errors="ignore" if incomplete else "strict")
    else:
        try:
            text = data.decode("utf-8-sig", errors="ignore" if incomplete else "strict")
        except UnicodeDecodeError:
            text = data.decode("cp1252", errors="replace") if suffix in TEXT_ENCODINGS else ""
    if (not data or text) and "\x00" not in text and all(
        character.isprintable() or character in "\r\n\t" for character in text
    ):
        return text + ("\n[Text excerpt]" if incomplete else ""), None
    media = mimetypes.guess_type(path.name)[0] or "unknown type"
    return f"Unsupported content; metadata only ({media}, {path.stat().st_size:,} bytes).", None


def prepare(paths, budget):
    if not paths:
        return Context()
    allowance = budget // len(paths)
    if allowance < 160:
        raise ValueError("Shorten the message to leave room for attachments.")
    sections = []
    images = []
    for path in paths:
        label = f"File: {path.name[:90]}\n"
        available = allowance - len(label) - 2
        try:
            content, picture = _extract(path, available)
        except ImportError as error:
            content, picture = f"Metadata only: local reader {error.name} is unavailable.", None
        except (OSError, ValueError, RuntimeError, KeyError, BadZipFile, ET.ParseError) as error:
            content, picture = f"Metadata only: {str(error)[:115]}", None
        if picture is not None:
            if len(images) < 2:
                images.append(base64.b64encode(picture).decode("ascii"))
            else:
                content = "Metadata only: this request already includes two images."
        if len(content) > available:
            content = content[:available - 13] + "\n[Excerpt]"
        sections.append(label + (content or "[No readable text]"))
    return Context("\n\n".join(sections), images)
