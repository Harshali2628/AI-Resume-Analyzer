"""Tests for the RAG pipeline. A fake hash-based embedder keeps them offline
and fast (no model download); the Gemini model is mocked."""

import hashlib
import json
import math
import re

import pytest

from utils import rag
from utils.gemini_helper import (
    CRITERIA,
    AnalysisError,
    analyze_resume,
    compute_ats_score,
)

DIM = 64


def fake_embed(texts):
    """Bag-of-words hashing embedding, L2-normalised (deterministic)."""
    vectors = []
    for text in texts:
        vec = [0.0] * DIM
        for word in re.findall(r"[a-z0-9+#]+", text.lower()):
            idx = int(hashlib.md5(word.encode()).hexdigest(), 16) % DIM
            vec[idx] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        vectors.append([v / norm for v in vec])
    return vectors


RESUME = (
    "Harshali Panchal\nB.Tech in Computer Science, VIT Bhopal, CGPA 9.00\n\n"
    "PROJECTS\nCustomer Churn Prediction using Python, Pandas and a Random Forest "
    "classifier with 87 percent accuracy.\n"
    "AI Resume Analyzer built with Streamlit and Gemini API.\n\n"
    "CERTIFICATIONS\nData Science with Generative AI, PW Skills.\n"
) * 3

JD = """We are looking for a candidate with:
- Strong Python and Pandas skills for data analysis
- Experience building machine learning models with scikit-learn
- Knowledge of SQL databases
"""


class FakeResponse:
    def __init__(self, text):
        self.text = text


class FakeModel:
    def __init__(self, payload):
        self.payload = payload
        self.prompt = None

    def generate_content(self, prompt, generation_config=None):
        self.prompt = prompt
        return FakeResponse(self.payload)


def good_payload(score=10):
    return json.dumps(
        {
            "criteria": [
                {"name": n, "score": score, "reason": "ok"} for n, _ in CRITERIA
            ],
            "matching_skills": ["Python"],
            "missing_skills": ["SQL"],
            "strengths": [],
            "weaknesses": [],
            "suggestions": [],
            "interview_questions": [],
        }
    )


def test_chunk_text_overlap_and_size():
    text = "word " * 400
    chunks = rag.chunk_text(text, chunk_size=200, overlap=40)
    assert len(chunks) > 1
    assert all(len(c) <= 200 for c in chunks)
    # neighbouring chunks share some text (overlap)
    assert chunks[0][-20:].split()[-1] in chunks[1]


def test_chunk_text_empty_and_invalid():
    assert rag.chunk_text("   \n  ") == []
    with pytest.raises(ValueError):
        rag.chunk_text("abc", chunk_size=10, overlap=10)


def test_extract_requirements_strips_bullets():
    reqs = rag.extract_requirements(JD)
    assert "Strong Python and Pandas skills for data analysis" in reqs
    assert all(not r.startswith("-") for r in reqs)


def test_retrieval_finds_relevant_chunk():
    chunks = rag.chunk_text(RESUME, chunk_size=200, overlap=40)
    collection = rag.build_index(chunks, embed_fn=fake_embed)
    try:
        out = rag.retrieve(
            collection, ["Python Pandas Random Forest"], k=2, embed_fn=fake_embed
        )
    finally:
        rag.drop_index(collection)
    top = out[0]["matches"][0]
    assert "Python" in top["text"] or "Pandas" in top["text"]
    assert 0 < top["similarity"] <= 1


def test_ats_score_is_weighted_sum():
    full = [{"score": 10, "weight": w} for _, w in CRITERIA]
    half = [{"score": 5, "weight": w} for _, w in CRITERIA]
    assert compute_ats_score(full) == 100
    assert compute_ats_score(half) == 50
    assert sum(w for _, w in CRITERIA) == 100


def test_analyze_resume_end_to_end_with_mock():
    model = FakeModel(good_payload(score=8))
    result = analyze_resume(RESUME, JD, model=model, embed_fn=fake_embed)
    assert result["ats_score"] == 80
    assert len(result["criteria"]) == len(CRITERIA) == 10
    assert result["retrieved"] and result["chunk_count"] > 0
    # the prompt is grounded in retrieved evidence, not the raw resume
    assert "EVIDENCE" in model.prompt and "similarity" in model.prompt


def test_json_in_markdown_fences_is_handled():
    model = FakeModel("```json\n" + good_payload() + "\n```")
    assert analyze_resume(RESUME, JD, model=model, embed_fn=fake_embed)["ats_score"] == 100


def test_scores_are_clamped_and_missing_criteria_default_to_zero():
    payload = json.dumps(
        {"criteria": [{"name": "Skills Match", "score": 99, "reason": "x"}]}
    )
    result = analyze_resume(
        RESUME, JD, model=FakeModel(payload), embed_fn=fake_embed
    )
    assert result["criteria"][0]["score"] == 10  # clamped from 99
    assert result["ats_score"] == 20             # only Skills Match (weight 20)


def test_invalid_json_raises_friendly_error():
    with pytest.raises(AnalysisError):
        analyze_resume(RESUME, JD, model=FakeModel("not json"), embed_fn=fake_embed)


def test_empty_resume_raises_friendly_error():
    with pytest.raises(AnalysisError):
        analyze_resume("   ", JD, model=FakeModel(good_payload()), embed_fn=fake_embed)
