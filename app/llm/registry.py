"""Builds the configured chat and embedding providers from settings (LLM_PROVIDER,
EMBEDDING_PROVIDER). Ollama is only contacted when one of them is "ollama"."""

from __future__ import annotations

from dataclasses import dataclass

from app.core.config import Settings
from app.llm.gemini import GeminiChat, GeminiEmbeddings
from app.llm.groq import GroqChat
from app.llm.local import OllamaChat, OllamaEmbeddings
from app.llm.ollama import OllamaClient
from app.llm.provider import ChatProvider, EmbeddingProvider


@dataclass
class Providers:
    chat: ChatProvider
    embeddings: EmbeddingProvider
    # Set only when a provider uses Ollama; /health checks it then and only then.
    ollama: OllamaClient | None

    def close(self) -> None:
        self.chat.close()
        self.embeddings.close()
        if self.ollama is not None:
            self.ollama.close()


def _need(client: OllamaClient | None) -> OllamaClient:
    if client is None:  # unreachable: uses_ollama is true whenever an Ollama provider is chosen
        raise RuntimeError("Ollama provider selected but no Ollama client was created")
    return client


def build_providers(settings: Settings, ollama: OllamaClient | None = None) -> Providers:
    """`ollama` lets tests inject a fake client; otherwise one is created when needed."""
    client = (ollama or OllamaClient.from_settings(settings)) if settings.uses_ollama else None

    chat: ChatProvider
    match settings.llm_provider:
        case "groq":
            chat = GroqChat.from_settings(settings)
        case "gemini":
            chat = GeminiChat.from_settings(settings)
        case _:
            chat = OllamaChat(
                _need(client), settings.ollama_chat_model, num_ctx=settings.ollama_num_ctx
            )

    return Providers(chat=chat, embeddings=_embeddings(settings, client), ollama=client)


def _embeddings(settings: Settings, client: OllamaClient | None) -> EmbeddingProvider:
    if settings.embedding_provider == "gemini":
        return GeminiEmbeddings.from_settings(settings)
    return OllamaEmbeddings(_need(client), settings.ollama_embed_model)


def build_embeddings(settings: Settings) -> tuple[EmbeddingProvider, OllamaClient | None]:
    """Only the embedding provider (for the bulk ingest CLI). Close both when done."""
    client = (
        OllamaClient.from_settings(settings) if settings.embedding_provider == "ollama" else None
    )
    return _embeddings(settings, client), client
