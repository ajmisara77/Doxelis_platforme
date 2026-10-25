import re
from dataclasses import dataclass

MAX_CHARS = 1500  # taille maximale d'un chunk (~375 tokens)
MIN_CHARS = 250   # en dessous, on fusionne avec la section suivante

HEADING_RE = re.compile(r"^#{1,6}\s+(.*)$")


@dataclass
class Chunk:
    index: int
    section: str | None
    content: str
    token_count: int


def approx_tokens(text: str) -> int:
    """Estimation simple : ~4 caractères par token (suffisant pour nos besoins)."""
    return max(1, round(len(text) / 4))


def _clean_heading(raw: str) -> str:
    return raw.replace("*", "").strip().rstrip(":").strip()


def _split_sections(markdown: str) -> list[tuple[str | None, str]]:
    """Découpe le markdown à chaque titre (#, ##, ###...). Retourne (titre, texte)."""
    sections: list[tuple[str | None, list[str]]] = [(None, [])]
    for line in markdown.splitlines():
        match = HEADING_RE.match(line)
        if match:
            sections.append((_clean_heading(match.group(1)), [line]))
        else:
            sections[-1][1].append(line)
    result = []
    for title, lines in sections:
        text = "\n".join(lines).strip()
        if text:
            result.append((title, text))
    return result


def _split_long(text: str) -> list[str]:
    """Découpe un texte trop long : par paragraphes, puis par lignes ou phrases."""
    pieces: list[str] = []
    for paragraph in re.split(r"\n\s*\n", text):
        if len(paragraph) <= MAX_CHARS:
            pieces.append(paragraph)
            continue
        lines = paragraph.splitlines()
        if len(lines) > 1:
            is_table = lines[0].startswith("|")
            header = lines[:2] if is_table else []
            body = lines[2:] if is_table else lines
            current = list(header)
            for line in body:
                if len("\n".join(current + [line])) > MAX_CHARS and len(current) > len(header):
                    pieces.append("\n".join(current))
                    current = list(header)
                current.append(line)
            pieces.append("\n".join(current))
        else:
            pieces.extend(re.split(r"(?<=[.!?])\s+", paragraph))

    chunks: list[str] = []
    current = ""
    for piece in pieces:
        if current and len(current) + len(piece) + 2 > MAX_CHARS:
            chunks.append(current)
            current = piece
        else:
            current = f"{current}\n\n{piece}" if current else piece
    if current:
        chunks.append(current)
    return chunks


def chunk_markdown(markdown: str) -> list[Chunk]:
    """Markdown -> chunks : un chunk par section, petites sections fusionnées, grosses découpées."""
    merged: list[tuple[list[str], str]] = []  # (titres des sections fusionnées, texte)
    pending_titles: list[str] = []
    pending_text = ""
    for title, text in _split_sections(markdown):
        if title:
            pending_titles.append(title)
        pending_text = f"{pending_text}\n\n{text}" if pending_text else text
        if len(pending_text) >= MIN_CHARS:
            merged.append((pending_titles, pending_text))
            pending_titles, pending_text = [], ""
    if pending_text:
        if merged:
            last_titles, last_text = merged[-1]
            merged[-1] = (last_titles + pending_titles, f"{last_text}\n\n{pending_text}")
        else:
            merged.append((pending_titles, pending_text))

    chunks: list[Chunk] = []
    for titles, text in merged:
        section = " / ".join(titles)[:255] or None
        for part in _split_long(text) if len(text) > MAX_CHARS else [text]:
            chunks.append(Chunk(len(chunks), section, part, approx_tokens(part)))
    return chunks