from pathlib import Path
import re
import unicodedata
import hashlib


def normalize_filename(name: str) -> str:
    name = unicodedata.normalize("NFKD", name)
    name = name.lower()
    name = re.sub(r"\.pdf$", "", name, flags=re.IGNORECASE)
    name = re.sub(r"[^a-z0-9]+", "_", name)
    return name.strip("_")


def _strip_pdf_suffix(name: str) -> str:
    return re.sub(r"\.pdf$", "", name.strip(), flags=re.IGNORECASE)


def _clean_whitespace(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    text = text.replace("–", "-").replace("—", "-")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _split_filename_parts(pdf_filename: str) -> list[str]:
    stem = _strip_pdf_suffix(pdf_filename)
    stem = _clean_whitespace(stem)
    parts = [part.strip() for part in re.split(r"\s-\s", stem) if part.strip()]
    return parts


def _normalize_author_source(author_part: str, year: int | None) -> str:
    author_part = _clean_whitespace(author_part)

    if not author_part:
        return f"Unknown, {year}" if year else "Unknown"

    lower_author = author_part.lower()

    if "et al" in lower_author:
        first_author = re.split(r"\bet al\.?\b", author_part, flags=re.IGNORECASE)[0].strip(" ,.")
        if year:
            return f"{first_author} et al., {year}"
        return f"{first_author} et al."

    if year:
        return f"{author_part}, {year}"
    return author_part


def _normalize_title_for_key(title: str) -> str:
    title = unicodedata.normalize("NFKD", title or "")
    title = title.lower()
    title = re.sub(r"[^a-z0-9\s]+", " ", title)
    title = re.sub(r"\s+", " ", title).strip()
    return title


def _build_title_key(title: str) -> str:
    norm = _normalize_title_for_key(title)
    tokens = [tok for tok in norm.split() if len(tok) > 2]
    return " ".join(tokens[:12])


def _slugify_author_part(author_part: str) -> str:
    author_part = unicodedata.normalize("NFKD", author_part or "")
    author_part = author_part.lower()

    author_part = author_part.replace("et al.", "et_al")
    author_part = author_part.replace("et al", "et_al")
    author_part = author_part.replace("&", "and")
    author_part = re.sub(r"[^\w\s]+", " ", author_part)
    author_part = re.sub(r"\s+", " ", author_part).strip()

    parts = author_part.split()
    if not parts:
        return "unknown"

    return "_".join(parts[:4])


def make_doc_id(pdf_filename: str) -> str:
    parts = _split_filename_parts(pdf_filename)

    if len(parts) >= 3 and re.fullmatch(r"20\d{2}", parts[1]):
        author_part = _slugify_author_part(parts[0])
        year = parts[1]
        title_part = normalize_filename(" - ".join(parts[2:]))[:40]
        base = f"{author_part}_{year}_{title_part}"
    else:
        base = normalize_filename(pdf_filename)[:50]

    digest = hashlib.md5(pdf_filename.encode("utf-8")).hexdigest()[:8]
    return f"{base}_{digest}"


def infer_basic_metadata_from_filename(pdf_filename: str) -> dict:
    stem = _strip_pdf_suffix(pdf_filename)
    stem = _clean_whitespace(stem)
    parts = _split_filename_parts(pdf_filename)

    year = None
    source = "Unknown"
    title = stem

    if len(parts) >= 3 and re.fullmatch(r"20\d{2}", parts[1]):
        author_part = parts[0]
        year = int(parts[1])
        title = " - ".join(parts[2:]).strip()
        source = _normalize_author_source(author_part, year)
    else:
        year_match = re.search(r"\b(20\d{2})\b", stem)
        if year_match:
            year = int(year_match.group(1))
        source = f"Unknown et al., {year}" if year else "Unknown"

    title = _clean_whitespace(title).strip(" -_")
    if not title:
        title = stem

    return {
        "year": year,
        "source": source,
        "title": title,
        "title_key": _build_title_key(title),
    }


def infer_collection(title: str) -> str:
    title_low = (title or "").lower()

    if any(term in title_low for term in ["graphene", "2d materials", "cvd", "synthesis"]):
        return "cvd_2d_core"

    if any(term in title_low for term in ["rag", "retrieval-augmented generation", "retrieval augmented generation"]):
        return "rag_general"

    if any(term in title_low for term in ["agent", "agentic", "multi-agent", "autonomous"]):
        return "agentic_materials"

    return "materials_ai_general"


def build_display_name(meta: dict, pdf_filename: str) -> str:
    source = meta.get("source")
    title = meta.get("title")

    if source and title and source != "Unknown":
        return f"{source} — {title}"

    return _strip_pdf_suffix(pdf_filename)


def build_document_record(pdf_path: Path) -> dict:
    pdf_filename = pdf_path.name
    meta = infer_basic_metadata_from_filename(pdf_filename)
    doc_id = make_doc_id(pdf_filename)

    return {
        "doc_id": doc_id,
        "source": meta["source"],
        "title": meta["title"],
        "display_name": build_display_name(meta, pdf_filename),
        "title_key": meta["title_key"],
        "authors": [],
        "year": meta["year"],
        "journal": None,
        "doi": None,
        "materials": [],
        "tags": [],
        "collection": infer_collection(meta["title"]),
        "pdf_filename": pdf_filename,
        "static_pdf_filename": f"{doc_id}.pdf",
        "source_type": "journal_article",
    }