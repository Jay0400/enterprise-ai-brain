"""Tests against the real local Ollama. Deselected in CI (`-m "not ollama"`); run locally."""

from collections.abc import Iterator

import pytest

from app.core.config import load_settings
from app.eval.model_spike import SpikeAnswer
from app.llm.ollama import OllamaClient

pytestmark = pytest.mark.ollama


@pytest.fixture(scope="module")
def client() -> Iterator[OllamaClient]:
    settings = load_settings()
    ollama = OllamaClient.from_settings(settings)
    if not ollama.is_ready():
        pytest.fail(
            f"Ollama is not reachable at {settings.ollama_base_url}; start it or deselect -m ollama"
        )
    yield ollama
    ollama.close()


def test_embedding_model_returns_768_dimensions(client: OllamaClient) -> None:
    settings = load_settings()
    result = client.embed(
        settings.ollama_embed_model, ["leave policy", "travel policy"], "document"
    )
    assert [len(v) for v in result.vectors] == [768, 768]


def test_query_and_document_prefixes_change_the_vector(client: OllamaClient) -> None:
    settings = load_settings()
    query = client.embed(settings.ollama_embed_model, ["annual leave"], "query").vectors[0]
    doc = client.embed(settings.ollama_embed_model, ["annual leave"], "document").vectors[0]
    assert query != doc


def test_chat_model_returns_schema_valid_json(client: OllamaClient) -> None:
    settings = load_settings()
    model = settings.ollama_chat_model
    think = False if "thinking" in client.show(model).get("capabilities", []) else None
    result = client.chat(
        model,
        [
            {"role": "system", "content": "Answer only from the documents. Reply as JSON."},
            {
                "role": "user",
                "content": '<documents><document id="C1">Leave is 24 days.</document></documents>\n'
                "Question: How many leave days?",
            },
        ],
        num_ctx=settings.ollama_num_ctx,
        json_schema=SpikeAnswer.model_json_schema(),
        think=think,
    )
    SpikeAnswer.model_validate_json(result.content)
    assert result.prompt_tokens > 0
    assert result.context_limit_reached is False
