"""Text Summarizer tool with local extractive NLP and optional Gemini enhancement."""

from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

from config import ALLOWED_WORKSPACE_ROOTS, SAMPLE_DATA_DIR, get_gemini_api_key, get_runtime_config
from safety.permissions import ensure_within_workspace
from safety.validator import ValidationError, scan_untrusted_document_text, validate_existing_file
from utils.helpers import to_json_safe

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "he",
    "in", "is", "it", "its", "of", "on", "that", "the", "to", "was", "were",
    "will", "with", "this", "these", "those", "or", "but", "not", "can", "could",
    "should", "would", "we", "you", "they", "their", "our", "your", "have", "had",
}


def _split_sentences(text: str) -> list[str]:
    raw_sentences = re.split(r"(?<=[.!?])\s+|\n+", text.strip())
    return [s.strip() for s in raw_sentences if len(s.strip()) > 15]


def _extractive_summarize(text: str, max_points: int = 5) -> tuple[str, list[str], list[str]]:
    sentences = _split_sentences(text)
    if not sentences:
        cleaned = text.strip()
        return cleaned, [cleaned] if cleaned else [], []

    words = re.findall(r"[a-zA-Z0-9']+", text.lower())
    filtered_words = [w for w in words if w not in _STOPWORDS and len(w) > 2]
    freq = Counter(filtered_words)
    top_keywords = [word for word, _ in freq.most_common(8)]

    if not freq:
        chosen = sentences[:max_points]
        return " ".join(chosen), chosen, top_keywords

    max_freq = max(freq.values())
    scored: list[tuple[int, float, str]] = []
    for idx, sent in enumerate(sentences):
        sent_words = [
            w for w in re.findall(r"[a-zA-Z0-9']+", sent.lower())
            if w not in _STOPWORDS and len(w) > 2
        ]
        if not sent_words:
            continue
        score = sum(freq[w] / max_freq for w in sent_words) / math.sqrt(len(sent_words))
        # Slight boost for opening context sentences
        if idx < 2:
            score *= 1.15
        scored.append((idx, score, sent))

    top_scored = sorted(scored, key=lambda item: item[1], reverse=True)[:max_points]
    ordered = sorted(top_scored, key=lambda item: item[0])
    key_points = [item[2] for item in ordered]
    summary = " ".join(key_points[:3]) if len(key_points) >= 3 else " ".join(key_points)
    return summary, key_points, top_keywords


def run_text_summarizer(
    file_path: str | Path | None = None,
    text: str | None = None,
    max_points: int = 5,
    ai_provider: str | None = None,
    allowed_roots: tuple[Path, ...] = ALLOWED_WORKSPACE_ROOTS,
    **_: Any,
) -> dict[str, Any]:
    """Read a workspace text document or inline text and extract key points + summary."""
    source_name = "inline_text"
    if text and text.strip():
        content = text.strip()
    else:
        target = file_path or (SAMPLE_DATA_DIR / "sample_notes.txt")
        resolved = ensure_within_workspace(target, allowed_roots=allowed_roots, allow_write=False)
        validate_existing_file(resolved, allowed_extensions={".txt", ".md"})
        content = resolved.read_text(encoding="utf-8", errors="replace").strip()
        source_name = resolved.name

    if not content:
        raise ValidationError("Text source is empty; nothing to summarize.")

    security_scan = scan_untrusted_document_text(content, source_name=source_name)
    words = re.findall(r"\S+", content)
    word_count = len(words)
    line_count = len([ln for ln in content.splitlines() if ln.strip()])
    sentences = _split_sentences(content)
    reading_minutes = round(max(0.1, word_count / 200.0), 1)

    summary, key_points, keywords = _extractive_summarize(content, max_points=max_points)
    method = "Local Extractive Summarizer (TF-Frequency)"

    cfg = get_runtime_config(preferred_provider=ai_provider)
    if cfg.ai_provider == "gemini" and cfg.has_gemini_key:
        try:
            from google import genai  # type: ignore

            client = genai.Client(api_key=get_gemini_api_key())
            response = client.models.generate_content(
                model=cfg.gemini_model,
                contents=(
                    "Summarize the following document in 2-3 clear sentences. "
                    "Do not invent facts not present in the text.\n\n"
                    f"{content[:6000]}"
                ),
            )
            if response and getattr(response, "text", None):
                summary = response.text.strip()
                method = f"Gemini AI Summary ({cfg.gemini_model}) + Local Key Point Extraction"
        except Exception:
            # Keep deterministic extractive summary cleanly on API failure
            pass

    return {
        "status": "success",
        "tool": "text_summarizer",
        "summary": f"Summarized `{source_name}` ({word_count} words, {len(key_points)} key points extracted).",
        "data": to_json_safe(
            {
                "source": source_name,
                "method": method,
                "word_count": word_count,
                "sentence_count": len(sentences),
                "line_count": line_count,
                "estimated_reading_minutes": reading_minutes,
                "executive_summary": summary,
                "key_points": key_points,
                "top_keywords": keywords,
                "untrusted_content_scan": security_scan,
            }
        ),
        "charts": [],
        "artifacts": [],
    }
