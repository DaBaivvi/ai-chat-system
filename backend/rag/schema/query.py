from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ParsedQuery:
    raw_query: str
    normalized_query: str
    question_type: str

    materials: list[str] = field(default_factory=list)
    methods: list[str] = field(default_factory=list)
    parameters: list[str] = field(default_factory=list)
    outcomes: list[str] = field(default_factory=list)

    figure_requested: bool = False
    comparison_requested: bool = False
    mechanism_requested: bool = False
    page_location_requested: bool = False
