"""
agents/llm_client.py
--------------------
Unified LLM provider supporting:
1. Google Gemini API (google-generativeai) when GEMINI_API_KEY is configured
2. Optional local Ollama server when OLLAMA_BASE_URL is configured
3. Grounded evidence-based template synthesis fallback (zero-hallucination mode)
   when running offline or without external LLM credentials.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from backend.app.config import get_settings
from backend.app.security import sanitize_prompt_input

logger = logging.getLogger(__name__)


class LLMClient:
    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def active_provider(self) -> str:
        if self.settings.GEMINI_API_KEY:
            return f"gemini:{self.settings.GEMINI_MODEL}"
        if self.settings.OLLAMA_BASE_URL:
            return f"ollama:{self.settings.OLLAMA_MODEL}"
        return "grounded-evidence-synthesizer"

    def generate(self, system_prompt: str, user_prompt: str, fallback_text: str) -> dict[str, Any]:
        clean_user, injection_flagged = sanitize_prompt_input(user_prompt)

        if self.settings.GEMINI_API_KEY:
            try:
                import google.generativeai as genai

                genai.configure(api_key=self.settings.GEMINI_API_KEY)
                model = genai.GenerativeModel(
                    model_name=self.settings.GEMINI_MODEL,
                    system_instruction=system_prompt,
                )
                response = model.generate_content(clean_user)
                text = (getattr(response, "text", None) or "").strip()
                if text:
                    return {
                        "text": text,
                        "provider": f"gemini:{self.settings.GEMINI_MODEL}",
                        "injection_flagged": injection_flagged,
                    }
            except Exception as exc:
                logger.warning("Gemini API call failed, falling back: %s", exc)

        if self.settings.OLLAMA_BASE_URL:
            try:
                resp = httpx.post(
                    f"{self.settings.OLLAMA_BASE_URL.rstrip('/')}/api/generate",
                    json={
                        "model": self.settings.OLLAMA_MODEL,
                        "prompt": f"{system_prompt}\n\n{clean_user}",
                        "stream": False,
                    },
                    timeout=12.0,
                )
                if resp.status_code == 200:
                    text = (resp.json().get("response") or "").strip()
                    if text:
                        return {
                            "text": text,
                            "provider": f"ollama:{self.settings.OLLAMA_MODEL}",
                            "injection_flagged": injection_flagged,
                        }
            except Exception as exc:
                logger.warning("Ollama call failed, falling back: %s", exc)

        return {
            "text": fallback_text,
            "provider": "grounded-evidence-synthesizer",
            "injection_flagged": injection_flagged,
        }
