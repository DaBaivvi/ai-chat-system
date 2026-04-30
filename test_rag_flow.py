from backend.services.rag_service import build_rag_context
from backend.services.chat_service import clean_model_reply
from backend.services.ollama_client import chat


RAG_SYSTEM_INSTRUCTION = """You are a materials science assistant specialized in 2D materials and CVD synthesis.

Answer the user's question strictly based on the provided evidence.

If the evidence is insufficient, say exactly:
"The retrieved document does not contain enough information to answer this question."

Requirements:
- Be precise, professional, and scientifically accurate
- Use clear and concise academic language
- Base your answer only on the provided evidence
- Prefer direct evidence over broad generalization
- If the question is about mechanism, explain only what is explicitly supported
- If the question is about a material, answer specifically for that material
- Do NOT mention labels such as [Evidence 1], [Text Evidence], [Recipe Evidence]
- Do NOT refer to the evidence explicitly as "Evidence"
- Do NOT output phrases like "Source: ..."
- Do NOT generate citations inside the main answer
- Do NOT generate a References section
- Return only the answer body
"""


TEST_QUESTIONS = [
    "Why is copper preferred for graphene growth?",
    "What precursors are commonly used for graphene growth?",
    "Which figure shows precursor trends for graphene?",
    "What growth outcomes are discussed for graphene?",
]


def print_result_block(title: str):
    print("\n" + "=" * 100)
    print(title)
    print("=" * 100)


def run_single_test(question: str, top_k: int = 4):
    bundle = build_rag_context(question, top_k=top_k)
    context = bundle["context_text"]
    text_results = bundle["text_results"]
    recipe_results = bundle["recipe_results"]
    intent = bundle["intent"]

    messages = [
        {"role": "system", "content": RAG_SYSTEM_INSTRUCTION},
        {
            "role": "system",
            "content": (
                "Use the following retrieved material as the primary basis for your answer.\n\n"
                f"{context}"
            ),
        },
        {"role": "user", "content": question},
    ]

    raw_reply = chat(messages)
    final_reply = clean_model_reply(raw_reply)

    print_result_block(f"QUESTION: {question}")

    print("\nINTENT:\n")
    print(intent)

    print("\nANSWER:\n")
    print(final_reply)

    print("\nCONTEXT PREVIEW:\n")
    preview = context[:2000]
    print(preview)
    if len(context) > 2000:
        print("\n...[context truncated]...")

    print("\nTOP TEXT RETRIEVAL RESULTS:\n")
    for i, r in enumerate(text_results, start=1):
        print(f"Text Result {i}")
        print({
            "doc_id": r.get("doc_id"),
            "page": r.get("page"),
            "section": r.get("section"),
            "source_type": r.get("source_type"),
            "figure_id": r.get("figure_id"),
            "score": r.get("score"),
            "rerank_score": r.get("rerank_score"),
            "material_tags": r.get("material_tags"),
            "parameter_tags": r.get("parameter_tags"),
            "result_tags": r.get("result_tags"),
        })
        snippet = (r.get("text") or "")[:300]
        print("snippet:", snippet)
        print("-" * 80)

    print("\nTOP RECIPE RESULTS:\n")
    if not recipe_results:
        print("No recipe results found.")
    else:
        for i, r in enumerate(recipe_results, start=1):
            print(f"Recipe Result {i}")
            print({
                "doc_id": r.get("doc_id"),
                "page": r.get("page"),
                "section": r.get("section"),
                "figure_id": r.get("figure_id"),
                "material": r.get("material"),
                "topic": r.get("topic"),
                "growth_outcome": r.get("growth_outcome"),
                "precursors": r.get("precursors"),
                "substrate": r.get("substrate"),
                "catalyst": r.get("catalyst"),
                "recipe_score": r.get("recipe_score"),
                "recipe_score_reasons": r.get("recipe_score_reasons"),
            })
            evidence = (r.get("evidence_text") or "")[:300]
            print("evidence:", evidence)
            print("-" * 80)


def main():
    for question in TEST_QUESTIONS:
        run_single_test(question, top_k=4)


if __name__ == "__main__":
    main()