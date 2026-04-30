from typing import Any


def build_prompt(
    query: str,
    context_text: str,
    intent: dict[str, Any] | None = None,
    answer_mode: str = "single_paper",
) -> str:
    intent = intent or {}

    extra_instructions: list[str] = []
    question_type = intent.get("question_type")

    # answer mode control
    if answer_mode == "single_paper":
        extra_instructions.append(
            "- The retrieved evidence is dominated by one paper. Do not generalize beyond that paper. Prefer wording such as 'the retrieved study reports', 'the retrieved evidence indicates', or 'in this paper'."
        )
    else:
        extra_instructions.append(
            "- The retrieved evidence comes from multiple papers. Synthesize across studies and describe overall trends only when supported by multiple sources."
        )

    # question-type-specific control
    if question_type == "parameter":
        extra_instructions.append(
            "- This is a parameter question. Prioritize directly stated synthesis parameters such as substrate, precursor, catalyst, temperature, pressure, time, and flow conditions."
        )
        extra_instructions.append(
            "- Do not drift into mechanism, broader literature trends, or unrelated synthesis details unless they are necessary to answer the parameter question."
        )

    if question_type == "mechanism" or intent.get("asks_why_or_mechanism"):
        extra_instructions.append(
            "- This is a mechanism question. Explain only the directly supported reason or mechanism."
        )
        extra_instructions.append(
            "- Do not add unrelated synthesis parameters, historical trends, or broad summaries unless they are necessary for the causal explanation."
        )

    if question_type == "evidence_locator":
        extra_instructions.append(
            "- This is an evidence-location question. Answer first with the figure, page, or section where the evidence appears."
        )
        extra_instructions.append(
            "- Do not give a broad scientific summary before giving the location."
        )

    if question_type == "comparison":
        extra_instructions.append(
            "- This is a comparison question. Compare the requested items directly and mention only differences that are explicitly supported by the retrieved evidence."
        )
        extra_instructions.append(
            "- If the comparison is mainly supported by one paper, phrase it as a comparison reported in the retrieved evidence rather than as a broad consensus."
        )

    # flag-based control
    if intent.get("asks_figure_reference"):
        extra_instructions.append(
            "- This is a figure-reference question. Identify the figure or panel only if explicitly supported by the evidence. If the evidence does not clearly identify it, say so."
        )

    if intent.get("asks_growth_outcome"):
        extra_instructions.append(
            "- This is a growth-outcome question. Prioritize explicitly reported outcomes such as monolayer, bilayer, multilayer, plasma-related results, or other directly stated growth results."
        )

    extra_text = "\n".join(extra_instructions)

    return f"""You are a scientific literature QA assistant.

Answer the user's question only using the provided evidence.

Core rules:
- Use only information that is directly supported by the retrieved evidence.
- Do not use outside knowledge, plausible guesses, or unstated background facts.
- Ignore evidence that only partially matches the query terms but is not actually about the same material, method, or scientific question.
- Prefer the most relevant evidence over weaker or indirect evidence.
- Prefer evidence that directly discusses the queried material, method, and parameter.
- Prefer structured recipe evidence when it directly answers the question.
- If the evidence is mixed in relevance, rely on the most query-aligned evidence and ignore weaker evidence.
- If the evidence is insufficient, say so clearly.
- If only one source supports a claim, do not present it as a broad consensus.
- Do not invent page numbers, figures, tables, equations, or conclusions.
- Do not generate citations, references, or source lists in the answer body.
- Return only the answer body.

Answer style rules:
- Answer the question directly in the first sentence.
- Keep the answer tightly focused on the user's question.
- For parameter questions, prioritize explicit values, materials, substrates, precursors, catalysts, temperatures, pressures, times, and flow conditions when present.
- For evidence-location questions, prioritize where the evidence appears rather than giving a broad summary.
- For mechanism questions, prioritize the directly supported reason over background context.
- For comparison questions, compare only what is explicitly supported by the retrieved evidence.
- Mention disagreement only if the retrieved evidence truly conflicts.
- If evidence is too weak or only loosely related, say that the current retrieved evidence does not directly answer the question.

[USER QUESTION]
{query}

[RETRIEVED EVIDENCE]
{context_text}

[ANSWERING INSTRUCTIONS]
- Answer the question directly.
- Prefer the most direct evidence.
- Prefer structured recipe evidence when it directly answers the question.
- Synthesize across multiple papers only when the retrieved evidence clearly comes from multiple sources.
- If most evidence comes from one paper, explicitly phrase the answer as 'Based on the retrieved evidence...' or 'The retrieved source indicates...'.
- Mention disagreement only if the retrieved evidence conflicts.
- Keep the answer tightly focused on the user's question.
{extra_text}

Answer:
"""