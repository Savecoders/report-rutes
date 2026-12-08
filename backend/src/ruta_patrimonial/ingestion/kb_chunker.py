"""Numbered-section chunker for docs/base_conocimiento/*.txt (exact 18 sections)."""

from __future__ import annotations

import re
from pathlib import Path

from ruta_patrimonial.domain.models import KbChunk

_SECTION_HEADER_RE = re.compile(r"^(\d+)\.\s+(.+)$")

_DOC_LABELS: dict[str, str] = {
    "01_Guia_Operativa_Visitas_Centro_Historico.txt": "Guía Operativa de Visitas al Centro Histórico",
    "02_Recomendaciones_al_Visitante.txt": "Recomendaciones al Visitante",
}


def chunk_kb_file(file_path: Path) -> list[KbChunk]:
    """Split a knowledge-base text file strictly by numbered section header."""
    lines = file_path.read_text(encoding="utf-8").splitlines()
    doc_title = _DOC_LABELS.get(file_path.name, file_path.stem.replace("_", " "))

    sections: list[tuple[int, str, list[str]]] = []
    current_num: int | None = None
    current_title: str = ""
    current_lines: list[str] = []

    for line in lines:
        match = _SECTION_HEADER_RE.match(line.strip())
        if match:
            if current_num is not None:
                sections.append((current_num, current_title, current_lines))
            current_num = int(match.group(1))
            current_title = match.group(2).strip()
            current_lines = [line.strip()]
        elif current_num is not None and line.strip():
            current_lines.append(line.strip())

    if current_num is not None:
        sections.append((current_num, current_title, current_lines))

    chunks: list[KbChunk] = []
    for num, title, body in sections:
        citation = f"{doc_title}, §{num} {title}"
        chunk_id = f"{file_path.stem}__s{num:02d}"
        chunks.append(
            KbChunk(
                chunk_id=chunk_id,
                source_file=file_path.name,
                document_title=doc_title,
                section_number=num,
                section_title=title,
                citation=citation,
                content=f"[{citation}]\n" + "\n".join(body),
            )
        )
    return chunks


def chunk_knowledge_base(kb_dir: Path) -> list[KbChunk]:
    """Read and chunk all .txt knowledge base documents sorted by filename."""
    chunks: list[KbChunk] = []
    for path in sorted(kb_dir.glob("*.txt")):
        chunks.extend(chunk_kb_file(path))
    return chunks
