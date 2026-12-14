"""Pluggable local NLI cross-encoder scorer (ONNX INT8 / Transformers / deterministic fallback)."""

from __future__ import annotations

import json
import logging
import math
import re
from typing import Protocol

import numpy as np

from app.models import NLIScores
from app.verification.deterministic_gates import (
    check_negation_clash,
    check_numeric_and_unit_consistency,
)

logger = logging.getLogger(__name__)

_WORD_RE = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset(
    {
        "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
        "of", "to", "in", "for", "on", "with", "at", "by", "from", "as",
        "that", "this", "these", "those", "it", "its", "and", "or", "but",
        "if", "then", "than", "into", "over", "under", "within", "after",
        "must", "shall", "may", "can", "will", "should", "have", "has", "had",
    }
)


class NLIScorer(Protocol):
    """Scores (premise=evidence_span, hypothesis=atomic_claim) pairs."""

    @property
    def model_name(self) -> str: ...

    def score_pairs(self, pairs: list[tuple[str, str]]) -> list[NLIScores]: ...


def _softmax3(a: float, b: float, c: float) -> tuple[float, float, float]:
    m = max(a, b, c)
    ea, eb, ec = math.exp(a - m), math.exp(b - m), math.exp(c - m)
    total = ea + eb + ec
    return (ea / total, eb / total, ec / total)


def _softmax_rows(logits: np.ndarray) -> np.ndarray:
    shifted = logits - np.max(logits, axis=-1, keepdims=True)
    exp = np.exp(shifted)
    return exp / np.sum(exp, axis=-1, keepdims=True)


def _parse_nli_label_map(id2label: dict[object, object]) -> dict[str, int]:
    mapping: dict[str, int] = {}
    for idx, label in id2label.items():
        low = str(label).lower()
        if "entail" in low:
            mapping["entailment"] = int(idx)
        elif "contra" in low:
            mapping["contradiction"] = int(idx)
        elif "neutr" in low:
            mapping["neutral"] = int(idx)
    if len(mapping) != 3:
        raise ValueError(
            f"NLI model id2label {id2label} does not expose entailment, neutral, and contradiction."
        )
    return mapping


class OnnxNLIScorer:
    """Lightweight local ONNX INT8 NLI cross-encoder (onnxruntime + Rust tokenizers, no PyTorch)."""

    def __init__(
        self,
        model_name: str = "Xenova/nli-deberta-v3-small",
        onnx_filename: str = "onnx/model_quantized.onnx",
        batch_size: int = 16,
        max_length: int = 512,
    ) -> None:
        import onnxruntime as ort
        from huggingface_hub import hf_hub_download
        from tokenizers import Tokenizer

        self._model_name = model_name
        self._batch_size = batch_size

        config_path = hf_hub_download(repo_id=model_name, filename="config.json")
        tokenizer_path = hf_hub_download(repo_id=model_name, filename="tokenizer.json")

        model_path: str | None = None
        last_err: Exception | None = None
        for candidate in (onnx_filename, "onnx/model.onnx", "model.onnx"):
            try:
                model_path = hf_hub_download(repo_id=model_name, filename=candidate)
                break
            except Exception as exc:
                last_err = exc
        if model_path is None:
            raise RuntimeError(
                f"Could not download ONNX model weights from '{model_name}': {last_err}"
            )

        with open(config_path, "r", encoding="utf-8") as fh:
            cfg = json.load(fh)
        self._label_idx = _parse_nli_label_map(cfg.get("id2label", {}))

        pad_id = int(cfg.get("pad_token_id", 0))
        self._tokenizer = Tokenizer.from_file(tokenizer_path)
        self._tokenizer.enable_truncation(max_length=max_length)
        self._tokenizer.enable_padding(pad_id=pad_id, pad_token="[PAD]")

        sess_opts = ort.SessionOptions()
        sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self._session = ort.InferenceSession(
            model_path,
            sess_options=sess_opts,
            providers=["CPUExecutionProvider"],
        )
        self._input_names = {inp.name for inp in self._session.get_inputs()}

    @property
    def model_name(self) -> str:
        return self._model_name

    def score_pairs(self, pairs: list[tuple[str, str]]) -> list[NLIScores]:
        if not pairs:
            return []

        results: list[NLIScores] = []
        for start in range(0, len(pairs), self._batch_size):
            batch = pairs[start : start + self._batch_size]
            encodings = self._tokenizer.encode_batch(batch)

            input_ids = np.asarray([enc.ids for enc in encodings], dtype=np.int64)
            attention_mask = np.asarray([enc.attention_mask for enc in encodings], dtype=np.int64)
            feeds: dict[str, np.ndarray] = {
                "input_ids": input_ids,
                "attention_mask": attention_mask,
            }
            if "token_type_ids" in self._input_names:
                feeds["token_type_ids"] = np.asarray(
                    [enc.type_ids for enc in encodings], dtype=np.int64
                )

            logits = self._session.run(None, feeds)[0]
            probs = _softmax_rows(np.asarray(logits, dtype=np.float64))

            for row in probs:
                results.append(
                    NLIScores(
                        entailment=round(float(row[self._label_idx["entailment"]]), 4),
                        neutral=round(float(row[self._label_idx["neutral"]]), 4),
                        contradiction=round(float(row[self._label_idx["contradiction"]]), 4),
                    )
                )

        return results


class LexicalHeuristicNLIScorer:
    """Deterministic zero-download NLI scorer for offline tests and CPU-light fallback."""

    def __init__(self) -> None:
        self._model_name = "verity-lexical-nli-fallback"

    @property
    def model_name(self) -> str:
        return self._model_name

    def _score_one(self, premise: str, hypothesis: str) -> NLIScores:
        p_tokens = [w for w in _WORD_RE.findall(premise.lower()) if w not in _STOPWORDS]
        h_tokens = [w for w in _WORD_RE.findall(hypothesis.lower()) if w not in _STOPWORDS]
        if not p_tokens or not h_tokens:
            return NLIScores(entailment=0.05, neutral=0.90, contradiction=0.05)

        p_set = set(p_tokens)
        h_set = set(h_tokens)
        coverage = len(h_set & p_set) / max(1, len(h_set))

        p_bigrams = {(p_tokens[i], p_tokens[i + 1]) for i in range(len(p_tokens) - 1)}
        h_bigrams = {(h_tokens[i], h_tokens[i + 1]) for i in range(len(h_tokens) - 1)}
        bigram_cov = (
            len(h_bigrams & p_bigrams) / max(1, len(h_bigrams)) if h_bigrams else coverage
        )

        combined_cov = 0.65 * coverage + 0.35 * bigram_cov

        num_mismatch, unit_mismatch, _ = check_numeric_and_unit_consistency(hypothesis, premise)
        neg_clash, _ = check_negation_clash(hypothesis, premise)

        if (num_mismatch or unit_mismatch or neg_clash) and coverage >= 0.35:
            contra_logit = 1.8 + 2.2 * combined_cov
            entail_logit = -1.2
            neutral_logit = 0.2
        elif combined_cov >= 0.55:
            entail_logit = 1.4 + 2.6 * combined_cov
            neutral_logit = 0.4
            contra_logit = -1.4
        elif combined_cov >= 0.28:
            entail_logit = 0.3 + 1.2 * combined_cov
            neutral_logit = 0.65
            contra_logit = -0.8
        else:
            entail_logit = -1.5
            neutral_logit = 2.0
            contra_logit = -1.5

        ent, neu, con = _softmax3(entail_logit, neutral_logit, contra_logit)
        return NLIScores(
            entailment=round(ent, 4),
            neutral=round(neu, 4),
            contradiction=round(con, 4),
        )

    def score_pairs(self, pairs: list[tuple[str, str]]) -> list[NLIScores]:
        return [self._score_one(premise, hypothesis) for premise, hypothesis in pairs]


class TransformersNLIScorer:
    """Optional PyTorch Transformers NLI cross-encoder."""

    def __init__(
        self,
        model_name: str = "MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli",
        batch_size: int = 16,
    ) -> None:
        import torch  # type: ignore
        from transformers import AutoModelForSequenceClassification, AutoTokenizer  # type: ignore

        self._torch = torch
        self._model_name = model_name
        self._batch_size = batch_size
        self._tokenizer = AutoTokenizer.from_pretrained(model_name)
        self._model = AutoModelForSequenceClassification.from_pretrained(model_name)
        self._model.eval()
        self._label_idx = _parse_nli_label_map(self._model.config.id2label)

    @property
    def model_name(self) -> str:
        return self._model_name

    def score_pairs(self, pairs: list[tuple[str, str]]) -> list[NLIScores]:
        if not pairs:
            return []

        results: list[NLIScores] = []
        torch = self._torch

        for start in range(0, len(pairs), self._batch_size):
            batch = pairs[start : start + self._batch_size]
            premises = [p for p, _ in batch]
            hypotheses = [h for _, h in batch]
            encoded = self._tokenizer(
                premises,
                hypotheses,
                padding=True,
                truncation=True,
                max_length=512,
                return_tensors="pt",
            )
            with torch.no_grad():
                logits = self._model(**encoded).logits
                probs = torch.softmax(logits, dim=-1).cpu().tolist()

            for row in probs:
                results.append(
                    NLIScores(
                        entailment=round(float(row[self._label_idx["entailment"]]), 4),
                        neutral=round(float(row[self._label_idx["neutral"]]), 4),
                        contradiction=round(float(row[self._label_idx["contradiction"]]), 4),
                    )
                )

        return results


def build_nli_scorer(
    backend: str = "auto",
    model_name: str = "Xenova/nli-deberta-v3-small",
) -> NLIScorer:
    """Instantiate configured local NLI cross-encoder backend."""
    normalized = backend.strip().lower()
    if normalized == "heuristic":
        return LexicalHeuristicNLIScorer()
    if normalized == "onnx":
        return OnnxNLIScorer(model_name=model_name)
    if normalized == "transformers":
        return TransformersNLIScorer(model_name=model_name)
    if normalized == "auto":
        try:
            return OnnxNLIScorer(model_name=model_name)
        except Exception as onnx_exc:
            logger.warning(
                "Local ONNX NLI unavailable (%s); trying Transformers fallback.",
                onnx_exc,
            )
        try:
            return TransformersNLIScorer(model_name=model_name)
        except Exception as torch_exc:
            logger.warning(
                "Local Transformers NLI unavailable (%s); using LexicalHeuristicNLIScorer fallback.",
                torch_exc,
            )
            return LexicalHeuristicNLIScorer()
    raise ValueError(
        f"Unknown NLI backend '{backend}'. Use 'auto', 'onnx', 'transformers', or 'heuristic'."
    )
