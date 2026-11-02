import os
import json
import logging
import time
from pathlib import Path
from dotenv import load_dotenv
import requests

# Load .env relative to project root (parent of scraper/) - for local dev
project_root = Path(__file__).resolve().parent.parent
dotenv_path = project_root / ".env"
load_dotenv(dotenv_path=dotenv_path)

logger = logging.getLogger(__name__)

# Free OpenRouter models
FREE_MODELS = [
    "nvidia/nemotron-3-ultra:free",
    "meta-llama/llama-3.1-70b-instruct:free",
    "microsoft/phi-3-medium-128k-instruct:free",
    "google/gemma-2-9b-it:free",
    "mistralai/mistral-7b-instruct:free",
]

# Startup diagnostic
logger.info(f".env file found: {dotenv_path.exists()}")


class OpenRouterKeyManager:
    def __init__(self):
        self.api_key = os.getenv("OPENROUTER_API_KEY")
        if not self.api_key or self.api_key == "your_openrouter_api_key_here":
            raise ValueError("OPENROUTER_API_KEY not configured")

        self.models = FREE_MODELS
        self.current_model_index = 0
        self.current_model = self.models[self.current_model_index]

        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/highrascal9098/autoForge",
            "X-Title": "AutoForge Job Scraper"
        })

        logger.info(f"Initialized OpenRouterKeyManager with {len(self.models)} free model(s).")
        logger.info(f"Starting model: {self.current_model}")

    def rotate_model(self):
        if len(self.models) > 1:
            self.current_model_index = (self.current_model_index + 1) % len(self.models)
            self.current_model = self.models[self.current_model_index]
            logger.warning(f"Rotating to OpenRouter model: {self.current_model}")

    def generate_content_with_retry(self, prompt: str, max_retries: int = 3):
        """
        Attempts content generation with model rotation on rate limits or errors using OpenRouter.
        """
        retries = 0
        max_total_retries = max_retries * len(self.models)

        while retries < max_total_retries:
            try:
                payload = {
                    "model": self.current_model,
                    "messages": [
                        {"role": "user", "content": prompt}
                    ],
                    "temperature": 0.3,
                    "max_tokens": 4000,
                }

                response = self.session.post(
                    "https://openrouter.ai/api/v1/chat/completions",
                    json=payload,
                    timeout=60
                )

                if response.status_code == 429:
                    logger.warning(f"Rate limited on model {self.current_model}, rotating...")
                    self.rotate_model()
                    retries += 1
                    time.sleep(2)
                    continue

                response.raise_for_status()
                data = response.json()

                if "choices" not in data or not data["choices"]:
                    raise RuntimeError(f"Unexpected response format: {data}")

                content = data["choices"][0]["message"]["content"]

                # Create a response-like object compatible with the existing interface
                class Response:
                    def __init__(self, text):
                        self.text = text

                return Response(content.strip())

            except requests.exceptions.Timeout:
                logger.warning(f"Timeout on model {self.current_model}, rotating...")
                self.rotate_model()
                retries += 1
                time.sleep(2)
                continue
            except requests.exceptions.RequestException as e:
                error_str = str(e).lower()
                logger.warning(f"OpenRouter error on model {self.current_model}: {e}")
                if "429" in str(e) or "rate limit" in error_str or "quota" in error_str:
                    self.rotate_model()
                else:
                    self.rotate_model()
                retries += 1
                time.sleep(2)
                continue
            except Exception as e:
                logger.warning(f"OpenRouter generation error with model {self.current_model}: {e}")
                self.rotate_model()
                retries += 1
                time.sleep(2)
                continue

        raise RuntimeError("All OpenRouter free models exhausted or failed during content generation.")

    def rotate_model(self):
        if len(self.models) > 1:
            self.current_model_index = (self.current_model_index + 1) % len(self.models)
            self.current_model = self.models[self.current_model_index]
            logger.warning(f"Rotating to OpenRouter model: {self.current_model}")


# Global instance - lazy initialization
_openrouter_client = None
_gemini_client = None

def get_openrouter_client():
    """Get or create the OpenRouter client (lazy initialization)."""
    global _openrouter_client
    if _openrouter_client is None:
        _openrouter_client = OpenRouterKeyManager()
    return _openrouter_client

def get_gemini_client():
    """Get or create the Gemini client alias (lazy initialization)."""
    global _gemini_client
    if _gemini_client is None:
        _gemini_client = get_openrouter_client()
    return _gemini_client

# Backward compatibility - these will initialize on first access
class _LazyClient:
    def __getattr__(self, name):
        return getattr(get_openrouter_client(), name)

openrouter_client = _LazyClient()
gemini_client = _LazyClient()
