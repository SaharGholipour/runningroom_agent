import os, asyncio
from typing import List, Dict
import httpx

# Simple abstraction for OpenAI or Ollama backends
# Messages format: list of dicts with "role" and "content"

OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.1")
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "ollama").lower()

def _to_openai_messages(msgs):
    return [{"role": m.role, "content": m.content} for m in msgs]

async def llm_complete(msgs) -> str:
    if LLM_PROVIDER == "openai":
        return await _openai_complete(_to_openai_messages(msgs))
    elif LLM_PROVIDER == "ollama":
        return await _ollama_complete([{"role": m.role, "content": m.content} for m in msgs])
    else:
        raise RuntimeError(f"Unknown LLM_PROVIDER: {LLM_PROVIDER}")

async def _openai_complete(messages: List[Dict]) -> str:
    api_key = os.environ["OPENAI_API_KEY"]
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {
        "model": OPENAI_MODEL,
        "messages": messages,
        "temperature": 0.2,
    }
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.post("https://api.openai.com/v1/chat/completions", headers=headers, json=payload)
        r.raise_for_status()
        data = r.json()
        return data["choices"][0]["message"]["content"].strip()

async def _ollama_complete(messages: List[Dict]) -> str:
    # Requires `ollama serve` running locally and model pulled.
    payload = {
        "model": OLLAMA_MODEL,
        "messages": messages,
        "options": {"temperature": 0.2},
        "stream": False,
    }
    async with httpx.AsyncClient(timeout=120) as client:
        r = await client.post("http://localhost:11434/api/chat", json=payload)
        r.raise_for_status()
        data = r.json()
        return data["message"]["content"].strip()
