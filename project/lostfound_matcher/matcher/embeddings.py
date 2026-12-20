"""OPTIONAL neural sentence-embedding backend (multilingual).

Not required to run the project. Install with:  pip install sentence-transformers
The first run downloads the model from the Hugging Face hub, so it needs internet access.
"""
import numpy as np

MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"


class SentenceEmbedder:
    def __init__(self, model_name: str = MODEL_NAME):
        from sentence_transformers import SentenceTransformer  # lazy import
        self.model = SentenceTransformer(model_name)

    def encode(self, texts):
        vecs = self.model.encode(list(texts), normalize_embeddings=True, show_progress_bar=False)
        return np.asarray(vecs, dtype=float)


def try_load_embedder():
    """Return a SentenceEmbedder, or None if the library / model is unavailable."""
    try:
        return SentenceEmbedder()
    except Exception as exc:  # ImportError, network error, ...
        print(f"[embeddings] not available ({type(exc).__name__}: {exc}). Skipping.")
        return None
