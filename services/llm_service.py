import os
import json
from dotenv import load_dotenv

load_dotenv()

# ── Ollama (Local) via direct ollama library ────────────────────────
# We bypass LangChain's ChatOllama wrapper because langchain-core 1.4.x
# raises "model output must contain either output text or tool calls"
# when llama3.2 returns an empty string through LangChain's AIMessage.
# Using the ollama library directly avoids this validation entirely.

import ollama as _ollama


def _chat(prompt: str, format_json: bool = False, num_ctx: int = 4096) -> str:
    """
    Internal helper — calls Ollama directly and returns the content string.
    Never throws on empty response; returns empty string instead.
    """
    model = os.getenv("OLLAMA_MODEL", "llama3.2")
    base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    temperature = float(os.getenv("LLM_TEMPERATURE", "0"))

    kwargs = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "options": {
            "temperature": temperature,
            "num_ctx": num_ctx,
        },
    }
    if format_json:
        kwargs["format"] = "json"

    # Allow custom base_url if not default
    client = _ollama.Client(host=base_url)
    response = client.chat(**kwargs)
    return response.message.content or ""


def _chat_structured(prompt: str, schema: dict, num_ctx: int = 8192) -> str:
    """
    Internal helper — calls Ollama with a JSON schema format for structured output.
    Uses Ollama's native grammar-based structured output (most reliable).
    """
    model = os.getenv("OLLAMA_MODEL", "llama3.2")
    base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")

    client = _ollama.Client(host=base_url)
    response = client.chat(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        format=schema,          # Ollama native structured output via JSON schema
        options={
            "temperature": 0,   # Always 0 for structured output
            "num_ctx": num_ctx,
        },
    )
    return response.message.content or ""


# ── Public LangChain-compatible shim ────────────────────────────────
# The agents call self.llm.invoke(prompt) and expect response.content.
# This shim provides that interface without using LangChain at all.

class _OllamaShim:
    """Drop-in replacement for ChatOllama. Wraps ollama library directly."""

    class _Response:
        def __init__(self, content: str):
            self.content = content

    def invoke(self, prompt: str) -> "_OllamaShim._Response":
        content = _chat(prompt, format_json=False, num_ctx=4096)
        return self._Response(content)


class _OllamaStructuredShim:
    """Shim for structured (JSON) output via native Ollama schema format."""

    class _Response:
        def __init__(self, content: str):
            self.content = content

    def invoke(self, prompt: str) -> "_OllamaStructuredShim._Response":
        content = _chat(prompt, format_json=True, num_ctx=8192)
        return self._Response(content)

    def invoke_structured(self, prompt: str, schema: dict) -> str:
        """Invoke with a JSON schema for grammar-constrained output."""
        return _chat_structured(prompt, schema=schema, num_ctx=8192)


def get_llm() -> _OllamaShim:
    """General-purpose LLM shim for summarization, reasoning, output formatting."""
    return _OllamaShim()


def get_structured_llm() -> _OllamaStructuredShim:
    """
    Structured-output LLM shim for intent extraction.
    Uses Ollama's native JSON schema format — most reliable approach
    for local models that don't support tool-calling well.
    """
    return _OllamaStructuredShim()


# ── Gemini (Cloud) — uncomment to switch back ─────────────────────
# from langchain_google_genai import ChatGoogleGenerativeAI
#
# class _GeminiShim:
#     class _Response:
#         def __init__(self, content): self.content = content
#     def __init__(self):
#         self._llm = ChatGoogleGenerativeAI(
#             model="gemini-2.5-flash",
#             temperature=0,
#             google_api_key=os.getenv("GEMINI_API_KEY")
#         )
#     def invoke(self, prompt):
#         return self._llm.invoke(prompt)
#
# def get_llm(): return _GeminiShim()
# def get_structured_llm(): return _GeminiShim()
