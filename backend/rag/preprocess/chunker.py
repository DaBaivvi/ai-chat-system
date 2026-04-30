import re
import uuid
from typing import Optional


MATERIAL_KEYWORDS = {
    "graphene": ["graphene"],
    "hbn": ["hbn", "hexagonal boron nitride"],
    "mos2": ["mos2", "molybdenum disulfide"],
    "mose2": ["mose2", "molybdenum diselenide"],
    "ws2": ["ws2", "tungsten disulfide"],
    "wse2": ["wse2", "tungsten diselenide"],
    "cnt": ["carbon nanotube", "carbon nanotubes"],
}

PARAMETER_KEYWORDS = {
    "precursor": ["precursor", "methane", "acetylene", "ethylene", "methanol", "ferrocene"],
    "substrate": ["substrate", "copper", "nickel", "quartz", "sio2", "silicon dioxide", "sic"],
    "catalyst": ["catalyst", "copper", "nickel", "ferrocene"],
    "temperature": ["temperature", "°c", "degc", "celsius"],
    "pressure": ["pressure", "torr", "atm", "lpcvd", "apcvd"],
    "time": ["time", "minute", "minutes", "hour", "hours"],
    "flow_rate": ["flow rate", "sccm", "argon", "hydrogen", "nitrogen", "helium"],
}

RESULT_KEYWORDS = {
    "monolayer": ["monolayer", "single-layer", "single layer", "1l"],
    "bilayer": ["bilayer", "double-layer", "double layer", "2l"],
    "multilayer": ["multilayer", "multi-layer", "few-layer", "few layer"],
    "plasma": ["plasma"],
}


def normalize_whitespace(text: str) -> str:
    text = text.replace("\u00a0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def clean_line(line: str) -> str:
    line = line.strip()
    line = re.sub(r"\s+", " ", line)
    return line


def looks_like_footer_or_noise(line: str) -> bool:
    line_low = line.lower().strip()
    if not line_low:
        return True

    noise_patterns = [
        "downloaded from",
        "wiley online library",
        "terms and conditions",
        "creative commons",
        "advanced materials ,2026",
        "15214095",
        "oa articles are governed",
        "provided the original work is properly cited",
    ]
    return any(p in line_low for p in noise_patterns)


def looks_like_section_header(line: str) -> bool:
    line = line.strip()
    if re.match(r"^\d+(\.\d+)*\s+[A-Z].+", line):
        return True
    if line.lower() in {"abstract", "introduction", "references", "summary", "acknowledgements"}:
        return True
    return False


def extract_figure_id(text: str) -> Optional[str]:
    m = re.match(r"^(figure|fig\.)\s*(\d+)", text.strip(), re.IGNORECASE)
    if m:
        return f"Figure {m.group(2)}"
    return None


def looks_like_figure_caption(text: str) -> bool:
    return extract_figure_id(text) is not None


def looks_like_reference_line(text: str) -> bool:
    text = text.strip()
    if re.match(r"^\d+\.\s", text):
        return True
    if re.match(r"^\[\d+\]\s", text):
        return True
    return False


def _keyword_to_pattern(keyword: str) -> str:
    return r"\b" + re.escape(keyword.lower()) + r"\b"


def _contains_keyword(text_low: str, keyword: str) -> bool:
    return re.search(_keyword_to_pattern(keyword), text_low) is not None


def detect_material_tags(text: str) -> list[str]:
    text_low = text.lower()
    tags = []
    for label, keywords in MATERIAL_KEYWORDS.items():
        if any(_contains_keyword(text_low, k) for k in keywords):
            tags.append(label)
    return tags

def detect_parameter_tags(text: str) -> list[str]:
    text_low = text.lower()
    tags = []
    for label, keywords in PARAMETER_KEYWORDS.items():
        if any(_contains_keyword(text_low, k) for k in keywords):
            tags.append(label)
    return tags

def detect_result_tags(text: str) -> list[str]:
    text_low = text.lower()
    tags = []
    for label, keywords in RESULT_KEYWORDS.items():
        if any(_contains_keyword(text_low, k) for k in keywords):
            tags.append(label)
    return tags

def split_long_text(text: str, chunk_size: int = 1000, overlap: int = 120) -> list[str]:
    """
    Secondary split for overly long paragraph/caption blocks.
    Try sentence-based splitting first, then fallback to character slicing.
    """
    text = text.strip()
    if not text:
        return []

    if len(text) <= chunk_size:
        return [text]

    sentences = re.split(r"(?<=[.!?])\s+", text)
    chunks = []
    current = ""

    for sent in sentences:
        sent = sent.strip()
        if not sent:
            continue

        if len(current) + len(sent) + 1 <= chunk_size:
            current = f"{current} {sent}".strip()
        else:
            if current:
                chunks.append(current)
            current = sent

    if current:
        chunks.append(current)

    # fallback if sentence split still produces giant chunk
    final_chunks = []
    for ch in chunks:
        if len(ch) <= chunk_size:
            final_chunks.append(ch)
            continue

        start = 0
        while start < len(ch):
            end = min(start + chunk_size, len(ch))
            final_chunks.append(ch[start:end].strip())
            if end == len(ch):
                break
            start += chunk_size - overlap

    return final_chunks


def build_chunk_record(
    *,
    text: str,
    source: str,
    doc_id: Optional[str] = None,
    title: Optional[str] = None,
    page: Optional[int] = None,
    section: Optional[str] = None,
    subsection: Optional[str] = None,
    source_type: str = "paragraph",
    figure_id: Optional[str] = None,
) -> dict:
    cleaned = normalize_whitespace(text)

    return {
        "chunk_id": str(uuid.uuid4()),
        "doc_id": doc_id,
        "title": title,
        "source": source,
        "page": page,
        "section": section,
        "subsection": subsection,
        "source_type": source_type,
        "figure_id": figure_id,
        "text": cleaned,
        "material_tags": detect_material_tags(cleaned),
        "parameter_tags": detect_parameter_tags(cleaned),
        "result_tags": detect_result_tags(cleaned),
        "cleaning_flags": {
            "looks_like_footer": False,
            "looks_like_reference": source_type == "reference",
            "looks_like_caption": source_type == "figure_caption",
        },
    }


def chunk_blocks(
    *,
    blocks: list[dict],
    source: str,
    doc_id: Optional[str],
    title: Optional[str],
    page: Optional[int],
    section: Optional[str],
    subsection: Optional[str],
    chunk_size: int = 1000,
    overlap: int = 120,
) -> list[dict]:
    records = []

    for block in blocks:
        block_text = block["text"].strip()
        source_type = block["source_type"]
        figure_id = block.get("figure_id")
        block_section = block.get("section", section)
        block_subsection = block.get("subsection", subsection)

        for piece in split_long_text(block_text, chunk_size=chunk_size, overlap=overlap):
            if len(piece) < 40:
                continue

            records.append(
                build_chunk_record(
                    text=piece,
                    source=source,
                    doc_id=doc_id,
                    title=title,
                    page=page,
                    section=block_section,
                    subsection=block_subsection,
                    source_type=source_type,
                    figure_id=figure_id,
                )
            )

    return records