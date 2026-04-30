import json
from typing import Iterator, Optional

import requests

OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL = "qwen2.5:7b"
REQUEST_TIMEOUT = 120


def chat_stream(messages: list[dict]) -> Iterator[str]:
    """
    Stream chat completion chunks from Ollama.
    Suitable for frontend streaming responses.
    """
    response = requests.post(
        OLLAMA_URL,
        json={
            "model": MODEL,
            "messages": messages,
            "stream": True,
        },
        stream=True,
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()

    for line in response.iter_lines():
        if not line:
            continue

        data = json.loads(line.decode("utf-8"))

        if "message" in data:
            content = data["message"].get("content", "")
            if content:
                yield content

        if data.get("done"):
            break


def chat(messages: list[dict]) -> str:
    """
    Get a non-streaming chat completion from Ollama.
    Useful for RAG calls that need the full answer at once.
    """
    response = requests.post(
        OLLAMA_URL,
        json={
            "model": MODEL,
            "messages": messages,
            "stream": False,
        },
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()

    data = response.json()
    return data.get("message", {}).get("content", "").strip()


def generate_text(prompt: str, system_prompt: Optional[str] = None) -> str:
    """
    Convenience wrapper for prompt-style calls.
    Converts a plain prompt into the chat message format expected by Ollama.
    """
    messages: list[dict] = []

    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})

    messages.append({"role": "user", "content": prompt})

    return chat(messages)