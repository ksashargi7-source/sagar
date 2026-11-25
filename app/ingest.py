"""Index Markdown, text, and DOCX manuals with an explicit authority level."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

import yaml

from .services.vector_store import sync_chunks
from .config import get_settings

ROOT = Path(__file__).resolve().parent.parent
SUPPORTED_SUFFIXES = {".md", ".txt", ".docx"}
NON_MANUAL_FILENAMES = {
    "publication notes.txt",
    "read me - current manuals.txt",
    "accounts-live-quality-review.md",
    "manual04-final-quality-review.md",
}


def parse_document(path: Path) -> tuple[dict, str]:
    if path.suffix.lower() == ".docx":
        metadata_path = path.with_suffix(path.suffix + ".yaml")
        if not metadata_path.is_file():
            raise ValueError(
                f"{path.name}: add a companion {metadata_path.name} file containing authority_level."
            )
        metadata = yaml.safe_load(metadata_path.read_text(encoding="utf-8")) or {}
        if not isinstance(metadata, dict):
            raise ValueError(f"{metadata_path.name}: metadata must be a YAML mapping.")

        try:
            from docx import Document
        except ImportError as exc:
            raise RuntimeError(
                "DOCX ingestion requires python-docx. Install requirements.txt."
            ) from exc

        document = Document(str(path))
        parts = [paragraph.text.strip() for paragraph in document.paragraphs if paragraph.text.strip()]
        for table in document.tables:
            for row in table.rows:
                parts.append(" | ".join(cell.text.strip() for cell in row.cells))
        body = "\n".join(parts)
        if not body.strip():
            raise ValueError(f"{path.name}: document body is empty.")
        return metadata, body

    content = path.read_text(encoding="utf-8")
    if not content.startswith("---"):
        raise ValueError(f"{path.name}: add YAML front matter containing authority_level.")
    _, front_matter, body = content.split("---", 2)
    metadata = yaml.safe_load(front_matter) or {}
    if not isinstance(metadata, dict):
        raise ValueError(f"{path.name}: front matter must be a YAML mapping.")
    if not body.strip():
        raise ValueError(f"{path.name}: document body is empty.")
    return metadata, body.strip()


def chunk_text(content: str, size: int, overlap: int) -> list[str]:
    if size < 1 or overlap < 0 or overlap >= size:
        raise ValueError("Require CHUNK_SIZE > CHUNK_OVERLAP >= 0.")
    normalized = re.sub(r"\s+", " ", content).strip()
    if not normalized:
        return []
    if not re.search(r"\s", normalized):
        chunks = []
        start = 0
        while start < len(normalized):
            end = min(start + size, len(normalized))
            chunks.append(normalized[start:end])
            if end == len(normalized):
                break
            start = end - overlap
        return chunks

    paragraphs = [
        re.sub(r"\s+", " ", paragraph).strip()
        for paragraph in content.splitlines()
        if paragraph.strip()
    ]
    if not paragraphs:
        paragraphs = [normalized]

    units = []
    for paragraph in paragraphs:
        sentences = re.split(r"(?<=[.!?])\s+", paragraph)
        for sentence in sentences:
            if len(sentence) <= size:
                units.append(sentence)
                continue
            words = sentence.split()
            piece = ""
            for word in words:
                if len(word) > size:
                    if piece:
                        units.append(piece)
                        piece = ""
                    start = 0
                    while start < len(word):
                        units.append(word[start : start + size])
                        start += size
                elif piece and len(piece) + len(word) + 1 > size:
                    units.append(piece)
                    piece = word
                else:
                    piece = f"{piece} {word}".strip()
            if piece:
                units.append(piece)

    chunks = []
    current = ""
    for unit in units:
        if current and len(current) + len(unit) + 1 <= size:
            current = f"{current}\n{unit}"
            continue

        if current:
            chunks.append(current)
        carry_length = min(overlap, max(0, size - len(unit) - 1))
        carry = current[-carry_length:] if carry_length else ""
        if carry and " " in carry:
            carry = carry[carry.find(" ") + 1 :]
        current = f"{carry}\n{unit}" if carry else unit

    if current:
        chunks.append(current)
    return chunks


def collect_chunks(directories: list[Path] | None = None) -> list[dict]:
    settings = get_settings()
    folders = directories or [ROOT / "data", ROOT / "manuals"]
    result = []
    for folder in folders:
        for path in sorted(folder.rglob("*")):
            if (
                not path.is_file()
                or path.name.lower() == "readme.md"
                or path.name.casefold() in NON_MANUAL_FILENAMES
                or path.suffix.lower() not in SUPPORTED_SUFFIXES
            ):
                continue
            metadata, body = parse_document(path)
            level = int(metadata.get("authority_level", 0))
            if level not in (1, 2, 3):
                raise ValueError(f"{path.name}: authority_level must be 1, 2, or 3.")
            title = str(metadata.get("title") or path.stem)
            source = path.name
            for index, content in enumerate(
                chunk_text(body, settings.chunk_size, settings.chunk_overlap)
            ):
                digest = hashlib.sha256(f"{path.resolve()}:{index}".encode()).hexdigest()
                result.append(
                    {
                        "id": digest,
                        "content": content,
                        "source": source,
                        "title": title,
                        "authority_level": level,
                        "chunk_index": index,
                    }
                )
    return result


def main() -> None:
    chunks = collect_chunks()
    if not chunks:
        print("No supported documents found under data/ or manuals/. Nothing indexed.")
        return
    sync_chunks(chunks)
    print(f"Synchronized {len(chunks)} authorized chunks.")


if __name__ == "__main__":
    main()
