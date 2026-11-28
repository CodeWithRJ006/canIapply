import hashlib
import math
from typing import Protocol

from app.config import settings


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class FastEmbedEmbedder(Embedder):
    def __init__(self, model_name: str = "BAAI/bge-small-en-v1.5") -> None:
        from fastembed import TextEmbedding

        self.model = TextEmbedding(model_name=model_name)

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        embeddings_iter = self.model.embed(texts, batch_size=32)
        return [embedding.tolist() for embedding in embeddings_iter]


class FakeEmbedder(Embedder):
    """Deterministic, sha256-seeded, L2-normalized embedding generator (dim 384)."""

    def __init__(self, dim: int = 384) -> None:
        self.dim = dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        results: list[list[float]] = []
        for text in texts:
            vec: list[float] = []
            # Generate deterministic floats seeded by sha256
            for i in range(self.dim):
                seed_str = f"{text}_{i}"
                digest = hashlib.sha256(seed_str.encode("utf-8")).digest()
                # Take first 4 bytes as unsigned int
                val = int.from_bytes(digest[:4], "big") / (2**32) - 0.5
                vec.append(val)

            # L2-normalize
            norm = math.sqrt(sum(x * x for x in vec))
            if norm > 0:
                vec = [x / norm for x in vec]
            results.append(vec)

        return results


def get_embedder() -> Embedder:
    provider = settings.EMBEDDER
    if provider == "fastembed":
        return FastEmbedEmbedder()
    elif provider == "fake":
        return FakeEmbedder()
    else:
        raise ValueError(f"Unknown EMBEDDER: {provider}")
