import json
import socket
from time import perf_counter

import requests
from google import genai
from google.genai import types
from loguru import logger
from services.privacy_service import PrivacyService

from backend.config import (
    LLM_PROVIDER,
    LLM_MODEL,
    GEMINI_API_KEY,
    OLLAMA_BASE_URL,
)


# Preserve the Gemini IPv4 performance workaround.
# Avoid installing the wrapper more than once.
if not getattr(socket.getaddrinfo, "_podcastcraft_ipv4", False):

    _original_getaddrinfo = socket.getaddrinfo

    def _ipv4_getaddrinfo(
        host, port, family=0, type=0, proto=0, flags=0
    ):
        if host == "generativelanguage.googleapis.com":
            family = socket.AF_INET

        return _original_getaddrinfo(
            host, port, family, type, proto, flags
        )

    _ipv4_getaddrinfo._podcastcraft_ipv4 = True
    socket.getaddrinfo = _ipv4_getaddrinfo


class LLMService:

    def __init__(self, model=None):

        self.provider = LLM_PROVIDER
        self.model = model or LLM_MODEL
        self.client = None
        self.privacy_service = PrivacyService()

        if self.provider == "gemini":

            if not GEMINI_API_KEY:
                raise ValueError("GEMINI_API_KEY is missing")

            self.client = genai.Client(
                api_key=GEMINI_API_KEY,
                http_options=types.HttpOptions(
                    timeout=60000
                )
            )

        elif self.provider != "ollama":
            raise ValueError("Unsupported LLM provider")

    def generate(
        self,
        prompt,
        system_prompt="",
        temperature=0.2,
        output_format=None
    ):

        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("Prompt cannot be empty")

        prompt_result = self.privacy_service.sanitize_text(
            prompt
        )

        system_result = self.privacy_service.sanitize_text(
            system_prompt
        )

        prompt = prompt_result["text"]
        system_prompt = system_result["text"]

        total_redactions = (
            prompt_result["total_redactions"]
            + system_result["total_redactions"]
        )

        if total_redactions:
            logger.info(
                "[Privacy Gateway] Redacted {} sensitive values "
                "before LLM request",
                total_redactions
            )

        started = perf_counter()

        logger.info(
            "[LLM] Provider={} Model={}",
            self.provider,
            self.model
        )

        try:

            if self.provider == "gemini":

                result = self.generate_gemini(
                    prompt,
                    system_prompt,
                    temperature,
                    output_format
                )

            else:

                result = self.generate_ollama(
                    prompt,
                    system_prompt,
                    temperature,
                    output_format
                )

            if not isinstance(result, str) or not result.strip():
                raise ValueError("LLM returned an empty response")

            result = result.strip()

            if output_format is not None:
                json.loads(result)

            logger.info(
                "[LLM] Completed in {:.2f}s",
                perf_counter() - started
            )

            return result

        except Exception as error:

            logger.error(
                "[LLM] {} failed after {:.2f}s: {}",
                self.model,
                perf_counter() - started,
                type(error).__name__
            )

            raise

    def generate_gemini(
        self,
        prompt,
        system_prompt,
        temperature,
        output_format
    ):

        config = {
            "temperature": temperature
        }

        if system_prompt:
            config["system_instruction"] = system_prompt

        if output_format is not None:

            config["response_mime_type"] = "application/json"

            if isinstance(output_format, dict):
                config["response_json_schema"] = output_format

        response = self.client.models.generate_content(
            model=self.model,
            contents=prompt,
            config=types.GenerateContentConfig(**config)
        )

        return response.text

    def generate_ollama(
        self,
        prompt,
        system_prompt,
        temperature,
        output_format
    ):

        messages = []

        if system_prompt:
            messages.append({
                "role": "system",
                "content": system_prompt
            })

        messages.append({
            "role": "user",
            "content": prompt
        })

        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_ctx": 4096,
                "num_predict": 2048
            }
        }

        def simplify_schema(value):

            if isinstance(value, dict):
                return {
                    key: simplify_schema(item)
                    for key, item in value.items()
                    if not (
                        key in ("maxLength", "maxItems")
                        and isinstance(item, int)
                    )
                }

            if isinstance(value, list):
                return [
                    simplify_schema(item)
                    for item in value
                ]

            return value

        if isinstance(output_format, dict):
            payload["format"] = simplify_schema(
                output_format
            )

        elif output_format is not None:
            payload["format"] = output_format

        response = requests.post(
            f"{OLLAMA_BASE_URL.rstrip('/')}/api/chat",
            json=payload,
            timeout=(10, 360)
        )

        response.raise_for_status()

        return response.json()["message"]["content"]
