import json
import re
import time
from typing import Any, Dict, Optional
from config import Config

def extract_retry_delay_seconds(error_str: str) -> Optional[int]:
    """Extract recommended retry delay seconds from Gemini 429 error message."""
    # Match patterns like "'retryDelay': '8s'" or '"retryDelay": "14s"'
    match = re.search(r"['\"]retryDelay['\"]\s*:\s*['\"](\d+)s['\"]", error_str)
    if match:
        return int(match.group(1))

    # Match patterns like "retry in 14s" or "retry after 14s"
    match2 = re.search(r"retry\s+(?:after|in)\s+(\d+)s", error_str, re.IGNORECASE)
    if match2:
        return int(match2.group(1))

    return None


class LLMClient:
    """LLM Client supporting Google Gemini via the official google-genai SDK."""

    def __init__(self, config: Optional[Config] = None):
        self.config = config or Config()
        self.config.validate()

        self._init_gemini_client()

    def _init_gemini_client(self) -> None:
        """Initialize Google GenAI client."""
        try:
            from google import genai
            self.gemini_client = genai.Client(api_key=self.config.gemini_api_key)
        except Exception as e:
            raise RuntimeError(f"Failed to initialize Google GenAI SDK: {e}")

    def generate(self, prompt: str, system_instruction: Optional[str] = None, max_retries: int = 3) -> str:
        """Generate content using Gemini with intelligent retry delay for 429 rate limits."""
        from google.genai import types

        config_params = {}
        if system_instruction:
            config_params["system_instruction"] = system_instruction

        gen_config = types.GenerateContentConfig(**config_params) if config_params else None

        for attempt in range(1, max_retries + 1):
            try:
                response = self.gemini_client.models.generate_content(
                    model=self.config.gemini_model,
                    contents=prompt,
                    config=gen_config,
                )
                if response and response.text:
                    return response.text.strip()
                raise ValueError("Empty response received from Gemini model.")
            except Exception as e:
                err_str = str(e)
                if attempt == max_retries:
                    raise RuntimeError(f"Gemini API request failed after {max_retries} attempts: {err_str}")

                is_429 = "429" in err_str or "RESOURCE_EXHAUSTED" in err_str or "Quota" in err_str
                server_delay = extract_retry_delay_seconds(err_str)

                if server_delay is not None:
                    wait_time = server_delay + 2  # 2s safety buffer
                    print(f"[RETRY] Gemini 429 Rate Limit (Server requested {server_delay}s). Sleeping {wait_time}s before API retry {attempt}/{max_retries}...")
                elif is_429:
                    wait_time = 15 * (2 ** (attempt - 1))  # 15s, 30s backoff for 429
                    print(f"[RETRY] Gemini 429 Rate Limit detected. Sleeping {wait_time}s before API retry {attempt}/{max_retries}...")
                else:
                    wait_time = 3 * attempt
                    print(f"[RETRY] Gemini API call attempt {attempt} failed ({err_str[:80]}...). Retrying in {wait_time}s...")

                time.sleep(wait_time)

        raise RuntimeError("Gemini API generation failed.")


def clean_and_parse_json(text: str) -> Dict[str, Any]:
    """
    Safely extract and parse JSON object from LLM response text.
    Handles Markdown code fences (```json ... ```) and leading/trailing whitespace.
    """
    if not text or not text.strip():
        raise ValueError("Cannot parse JSON from empty text.")

    cleaned = text.strip()

    markdown_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", cleaned, re.IGNORECASE)
    if markdown_match:
        cleaned = markdown_match.group(1).strip()

    first_brace = cleaned.find("{")
    last_brace = cleaned.rfind("}")

    if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
        cleaned = cleaned[first_brace:last_brace + 1]

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as e:
        raise ValueError(f"Failed to parse valid JSON from response: {e}\nRaw output:\n{text}")
