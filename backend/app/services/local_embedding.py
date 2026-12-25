"""
The local MiniLM model without torch or sentence-transformers.

Hosted embedding models get retired (NVIDIA returned 410 Gone for ours), and the
LITE image has no torch. This runs the same quantized ONNX file on onnxruntime
alone, so real semantic clustering survives a provider outage in a small image.
The Dockerfile puts the files in LOCAL_EMBEDDING_DIR.
"""

import os
from pathlib import Path
from typing import List

import numpy as np

DIMENSION = 384

# Kept small for the 512 MB Heroku dyno. With onnxruntime's defaults and batches
# of 64, embedding 3,000 real reviews took the app to 549 MB; with these, 380 MB
# (and 2.4s instead of 1.8s).
_BATCH_SIZE = 16
_THREADS = 2


class LocalOnnxEmbedder:
    """Drop-in for the parts of SentenceTransformer this app uses."""

    def __init__(self, model_dir: str, max_seq_length: int = 128):
        import onnxruntime
        from tokenizers import Tokenizer

        path = Path(model_dir)
        self._tokenizer = Tokenizer.from_file(str(path / "tokenizer.json"))
        self._tokenizer.enable_truncation(max_length=max_seq_length)
        self._tokenizer.enable_padding()
        options = onnxruntime.SessionOptions()
        options.enable_cpu_mem_arena = False
        options.intra_op_num_threads = _THREADS
        self._session = onnxruntime.InferenceSession(
            str(path / "model.onnx"), options, providers=["CPUExecutionProvider"]
        )
        self._inputs = {i.name for i in self._session.get_inputs()}

    def encode(self, texts: List[str], **_kwargs) -> np.ndarray:
        """Mean-pooled, unit-length embeddings, one row per text.

        A caller's batch_size is ignored in favour of _BATCH_SIZE.
        """
        # Similar lengths together, so short reviews are not padded to long ones.
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        out = np.zeros((len(texts), DIMENSION), dtype="float32")
        for start in range(0, len(order), _BATCH_SIZE):
            rows = order[start:start + _BATCH_SIZE]
            encoded = self._tokenizer.encode_batch([texts[i] for i in rows])
            mask = np.array([e.attention_mask for e in encoded], dtype="int64")
            feeds = {
                "input_ids": np.array([e.ids for e in encoded], dtype="int64"),
                "attention_mask": mask,
                "token_type_ids": np.zeros_like(mask),
            }
            tokens = self._session.run(None, {k: v for k, v in feeds.items() if k in self._inputs})[0]
            weights = mask[..., None].astype("float32")
            pooled = (tokens * weights).sum(axis=1) / np.maximum(weights.sum(axis=1), 1e-9)
            out[rows] = pooled / np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12)
        return out

    def get_sentence_embedding_dimension(self) -> int:
        return DIMENSION


def load(max_seq_length: int) -> LocalOnnxEmbedder:
    model_dir = os.getenv("LOCAL_EMBEDDING_DIR", "")
    if not model_dir:
        raise RuntimeError("no torch, and LOCAL_EMBEDDING_DIR is not set")
    return LocalOnnxEmbedder(model_dir, max_seq_length)
