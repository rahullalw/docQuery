import litellm
from app.core.config import get_settings

litellm.suppress_debug_info = True


def _resolve_model(model: str) -> str:
    settings = get_settings()
    if settings.openrouter_api_key and not model.startswith(("openrouter/", "ollama/", "openai/", "anthropic/")):
        return f"openrouter/{model}"
    return model


def embed_texts(texts: list[str], batch_size: int = 64) -> list[list[float]]:
    """Embed strings in batches using the configured OpenRouter/LiteLLM embedding model."""
    if not texts:
        return []
    model = _resolve_model(get_settings().embedding_model)
    vectors: list[list[float]] = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        resp = litellm.embedding(model=model, input=batch)
        vectors.extend(item["embedding"] for item in resp.data)
    return vectors


def chat_completion(
    messages: list[dict[str, str]],
    *,
    json_mode: bool = False,
    temperature: float = 0.0,
) -> str:
    """Run a chat completion via LiteLLM/OpenRouter and return assistant text."""
    model = _resolve_model(get_settings().llm_model)
    kwargs: dict = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
    }
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    resp = litellm.completion(**kwargs)
    return resp.choices[0].message.content or ""

