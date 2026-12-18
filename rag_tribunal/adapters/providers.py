from __future__ import annotations
import hashlib, json, os
from abc import ABC, abstractmethod
from typing import Any, Callable, Dict, Optional
import httpx

class LLMProvider(ABC):
    def __init__(self, model_name: str, provider_family: str) -> None:
        self.model_name = model_name
        self.provider_family = provider_family

    @abstractmethod
    async def generate_json(self, system_prompt: str, user_prompt: str) -> Dict[str, Any]:
        """Return a structured JSON object from the underlying model."""

class OpenAICompatibleProvider(LLMProvider):
    def __init__(self, model_name: str, provider_family: str, base_url: str, api_key: Optional[str] = None, timeout: float = 30.0) -> None:
        super().__init__(model_name=model_name, provider_family=provider_family)
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key or ""
        self.timeout = timeout

    async def generate_json(self, system_prompt: str, user_prompt: str) -> Dict[str, Any]:
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        payload = {
            "model": self.model_name,
            "temperature": 0.0,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(f"{self.base_url}/chat/completions", headers=headers, json=payload)
            resp.raise_for_status()
            return json.loads(resp.json()["choices"][0]["message"]["content"])

class GeminiProvider(LLMProvider):
    def __init__(self, model_name: str = "gemini-2.5-flash", api_key: Optional[str] = None, timeout: float = 30.0) -> None:
        super().__init__(model_name=model_name, provider_family="google-gemini")
        self.api_key = api_key or os.getenv("GEMINI_API_KEY", "")
        self.timeout = timeout

    async def generate_json(self, system_prompt: str, user_prompt: str) -> Dict[str, Any]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model_name}:generateContent?key={self.api_key}"
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {"temperature": 0.0, "responseMimeType": "application/json"},
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            return json.loads(resp.json()["candidates"][0]["content"]["parts"][0]["text"])

class OfflineDeterministicProvider(LLMProvider):
    def __init__(self, model_name: str = "offline-mock-v1", provider_family: str = "mock", handler: Optional[Callable[[str, str], Dict[str, Any]]] = None) -> None:
        super().__init__(model_name=model_name, provider_family=provider_family)
        self.handler = handler

    async def generate_json(self, system_prompt: str, user_prompt: str) -> Dict[str, Any]:
        if self.handler is not None:
            return self.handler(system_prompt, user_prompt)
        digest = hashlib.sha256((system_prompt + user_prompt).encode("utf-8")).hexdigest()[:12]
        return {"argument": f"Deterministic offline output ({digest}).", "rebuttal_points": [], "cited_doc_ids": [], "confidence": 0.90, "fatal_flaw_found": False, "fatal_flaw_reason": ""}

def build_provider(backend: str, model_name: str, api_key: Optional[str] = None) -> LLMProvider:
    key_map = {
        "nvidia": ("https://integrate.api.nvidia.com/v1", "NVIDIA_API_KEY"),
        "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
        "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY"),
    }
    b = backend.lower().strip()
    if b == "gemini":
        return GeminiProvider(model_name=model_name, api_key=api_key)
    if b in key_map:
        base_url, env_var = key_map[b]
        return OpenAICompatibleProvider(model_name=model_name, provider_family=b, base_url=base_url, api_key=api_key or os.getenv(env_var, ""))
    return OfflineDeterministicProvider(model_name=model_name, provider_family="mock")