from hashlib import sha256
from io import BytesIO
from pathlib import PurePath

from pypdf import PdfReader


def digest_of(content: bytes) -> str:
    return sha256(content).hexdigest()


def extract(name: str, content: bytes) -> str:
    match PurePath(name).suffix.lower():
        case ".pdf":
            reader = PdfReader(BytesIO(content))
            if reader.is_encrypted:
                raise ValueError("Encrypted PDFs are not supported")
            return "\n\n".join(page.extract_text() for page in reader.pages)
        case ".txt" | ".md" | ".markdown":
            return content.decode("utf-8-sig")
        case _:
            raise ValueError("Choose PDF, Markdown, or UTF-8 text")


def chunks(text: str, size: int, overlap: int) -> list[str]:
    if size <= 0 or not 0 <= overlap < size:
        raise ValueError("Invalid chunk size or overlap")
    words = text.split()
    result: list[str] = []
    step = size - overlap
    for start in range(0, len(words), step):
        result.append(" ".join(words[start:start + size]))
        if start + size >= len(words):
            break
    return result
