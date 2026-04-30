#只负责 orchestration

import json
import re

from backend.db.chat_repo import (
    ensure_session,
    get_session_messages,
    add_message,
    update_session_title_if_needed,
)
from backend.services.ollama_client import chat, chat_stream
from backend.services.rag_service import build_rag_context, extract_citations
from backend.rag.answer.prompt_builder import build_prompt
from backend.rag.answer.evidence_formatter import format_all_evidence_cards


GENERAL_CHAT_SYSTEM_INSTRUCTION = """You are a helpful, professional, and concise AI assistant.

If the user's question is unrelated to the retrieved scientific documents,
answer it normally as a general assistant.
"""

ROUTER_SYSTEM_INSTRUCTION = """You are a routing classifier for a chat system.

Your task is to classify the user's latest message into exactly one label:
- general_chat
- scientific_rag

Use `general_chat` if the message is casual conversation, self-introduction, greetings, jokes,
translation, generic help requests, or anything that does not require grounding in retrieved scientific documents.

Use `scientific_rag` if the message is asking about scientific content, research papers,
materials science, CVD, graphene, synthesis, experimental conditions, or document-grounded technical facts.

Reply with only one label:
general_chat
or
scientific_rag
"""


def limit_citations(citations: list[dict], max_items: int = 2) -> list[dict]:
    if not citations:
        return []
    return citations[:max_items]


def is_general_chat_query(user_message: str) -> bool:
    text = user_message.strip().lower()

    general_patterns = [
        "explain yourself",
        "who are you",
        "hello",
        "hi",
        "how are you",
        "what can you do",
        "tell me a joke",
        "translate",
        "summarize this",
        "thanks",
        "thank you",
        "你是谁",
        "你是干什么的",
        "介绍一下你自己",
        "解释一下你自己",
        "你是谁啊",
        "你能做什么",
        "你会什么",
        "你好",
        "谢谢",
        "翻译",
        "讲个笑话",
    ]

    return any(p in text for p in general_patterns)


def classify_query_route(user_message: str) -> str:
    if is_general_chat_query(user_message):
        return "general_chat"

    router_messages = [
        {"role": "system", "content": ROUTER_SYSTEM_INSTRUCTION},
        {"role": "user", "content": user_message},
    ]

    try:
        raw_label = chat(router_messages).strip().lower()
    except Exception:
        return "scientific_rag"

    if "general_chat" in raw_label:
        return "general_chat"
    if "scientific_rag" in raw_label:
        return "scientific_rag"

    return "scientific_rag"


def should_use_rag(results: list[dict], user_message: str) -> bool:
    route = classify_query_route(user_message)

    print("USER MESSAGE:", user_message)
    print("ROUTE:", route)
    print("TEXT RESULTS:", len(results))

    if route == "general_chat":
        print("USE RAG: False (route=general_chat)")
        return False

    if not results:
        print("USE RAG: False (no results)")
        return False

    top_score = results[0].get("score")
    rerank_score = results[0].get("rerank_score")

    print("TOP SCORE:", top_score)
    print("RERANK SCORE:", rerank_score)
    print("USE RAG: True")
    return True


def format_citations_for_answer(citations: list[dict]) -> str:
    if not citations:
        return ""

    formatted = []
    seen = set()

    for item in citations:
        source = item.get("source") or "Unknown source"
        page = item.get("page")
        section = item.get("section")
        source_type = item.get("source_type")
        figure_id = item.get("figure_id")

        parts = [source]
        if page is not None:
            parts.append(f"p.{page}")
        if section:
            parts.append(section)
        if source_type:
            parts.append(source_type)
        if figure_id:
            parts.append(figure_id)

        citation_text = "(" + ", ".join(parts) + ")"

        if citation_text in seen:
            continue
        seen.add(citation_text)
        formatted.append(citation_text)

    if not formatted:
        return ""

    return "\n\nReferences:\n" + "\n".join(f"- {c}" for c in formatted)


def clean_model_reply(reply: str) -> str:
    if not reply:
        return reply

    cleaned = reply.strip()

    cleaned = re.sub(
        r"\n*\s*References\s*:.*$",
        "",
        cleaned,
        flags=re.IGNORECASE | re.DOTALL,
    )

    cleaned = re.sub(
        r"(\s*\([^()]*et al\.,\s*\d{4}[^()]*\)\s*)+$",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )

    cleaned = re.sub(
        r"(\s*Lu et al\.,\s*2026\s*)+$",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )

    return cleaned.strip()


def _build_rag_messages(
    history: list[dict],
    user_message: str,
    context_text: str,
    intent: dict[str, bool],
    answer_mode: str = "single_paper",
) -> list[dict]:
    prompt = build_prompt(
        query=user_message,
        context_text=context_text,
        intent=intent,
        answer_mode=answer_mode,
    )

    messages = []
    for item in history[:-1]:
        messages.append({"role": item["role"], "content": item["content"]})

    messages.append({"role": "user", "content": prompt})
    return messages


def _build_general_messages(history: list[dict]) -> list[dict]:
    messages = [{"role": "system", "content": GENERAL_CHAT_SYSTEM_INSTRUCTION}]
    messages.extend(
        {"role": item["role"], "content": item["content"]}
        for item in history
    )
    return messages


def generate_reply_stream(session_id: str, user_message: str):
    ensure_session(session_id)
    add_message(session_id, "user", user_message)
    update_session_title_if_needed(session_id, user_message)

    history = get_session_messages(session_id)

    bundle = build_rag_context(user_message, top_k=4)
    context_text = bundle["context_text"]
    text_results = bundle["text_results"]
    intent = bundle["intent"]

    use_rag = should_use_rag(text_results, user_message)

    if use_rag:
        citations = extract_citations(text_results)
        citations = limit_citations(citations, max_items=2)
        messages = _build_rag_messages(history, user_message, context_text, intent)

        streamed_reply = ""
        for chunk in chat_stream(messages):
            streamed_reply += chunk

        cleaned_reply = clean_model_reply(streamed_reply)
        citation_text = format_citations_for_answer(citations)

        final_reply = cleaned_reply
        if citation_text:
            final_reply += citation_text

        yield final_reply
        add_message(session_id, "assistant", final_reply)
        return

    messages = _build_general_messages(history)

    streamed_reply = ""
    for chunk in chat_stream(messages):
        streamed_reply += chunk

    final_reply = streamed_reply.strip()
    yield final_reply
    add_message(session_id, "assistant", final_reply)


def generate_reply_json(session_id: str, user_message: str) -> dict:
    ensure_session(session_id)
    add_message(session_id, "user", user_message)
    update_session_title_if_needed(session_id, user_message)

    history = get_session_messages(session_id)

    bundle = build_rag_context(user_message, top_k=4)
    context_text = bundle["context_text"]
    text_results = bundle["text_results"]
    recipe_results = bundle["recipe_results"]
    intent = bundle["intent"]

    evidence_cards = format_all_evidence_cards(
        text_results=text_results,
        recipe_results=recipe_results,
        max_text_items=3,
        max_recipe_items=2,
    )

    use_rag = should_use_rag(text_results, user_message)

    if use_rag:
        final_messages = _build_rag_messages(
            history=history,
            user_message=user_message,
            context_text=context_text,
            intent=intent,
        )
        raw_reply = chat(final_messages)
        cleaned_reply = clean_model_reply(raw_reply)
        final_reply = cleaned_reply

        add_message(
            session_id,
            "assistant",
            final_reply,
            meta_json=json.dumps({"citations": evidence_cards}, ensure_ascii=False),
        )

        return {
            "answer": final_reply,
            "citations": evidence_cards,
        }

    final_messages = _build_general_messages(history)
    raw_reply = chat(final_messages)
    final_reply = raw_reply.strip()

    add_message(
        session_id,
        "assistant",
        final_reply,
        meta_json=json.dumps({"citations": []}, ensure_ascii=False),
    )

    return {
        "answer": final_reply,
        "citations": [],
    }


