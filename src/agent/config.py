import os
from dataclasses import dataclass
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

@dataclass
class Settings:
    provider: str = os.getenv("LLM_PROVIDER", "gemini").lower()
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")
    max_steps: int = int(os.getenv("MAX_STEPS", "8"))
    temperature: float = float(os.getenv("TEMPERATURE", "0.1"))

def get_client_and_model(settings: Settings) -> tuple[OpenAI, str]:
    if settings.provider == "ollama":
        client = OpenAI(base_url=settings.ollama_base_url, api_key="ollama")
        return client, settings.ollama_model

    if not settings.gemini_api_key:
        raise ValueError("GEMINI_API_KEY is missing in .env")

    client = OpenAI(
        api_key=settings.gemini_api_key,
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
    )
    return client, settings.gemini_model