"""Structured schemas for document / recipe / result records."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any


@dataclass
class CitationRecord:
    source: str = ""
    page: int | None = None
    section: str | None = None
    figure_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DocumentRecord:
    doc_id: str
    source: str
    title: str
    pdf_filename: str
    static_pdf_filename: str | None = None
    year: int | None = None
    journal: str | None = None
    doi: str | None = None
    materials: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RecipeRecord:
    recipe_id: str
    doc_id: str
    source: str
    title: str

    material: str | None = None
    topic: str | None = None
    growth_outcome: str | None = None

    precursors: list[str] = field(default_factory=list)
    substrate: str | None = None
    catalyst: str | None = None
    comparison: str | None = None
    mechanism: str | None = None

    evidence_text: str = ""
    page: int | None = None
    figure_id: str | None = None
    section: str | None = None

    citation: CitationRecord | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        if self.citation is not None:
            data["citation"] = self.citation.to_dict()
        return data


@dataclass
class ResultRecord:
    result_id: str
    doc_id: str
    source: str
    title: str

    material: str | None = None
    outcome: str | None = None
    mechanism: str | None = None
    evidence_text: str = ""

    page: int | None = None
    figure_id: str | None = None
    section: str | None = None

    citation: CitationRecord | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        if self.citation is not None:
            data["citation"] = self.citation.to_dict()
        return data