import json
import os
import re

import google.generativeai as genai
import streamlit as st
from dotenv import load_dotenv
from utils.rag import (
    STANDARD_QUERIES,
    build_index,
    chunk_text,
    drop_index,
    embed_texts,
    extract_requirements,
    format_context,
    retrieve,
)

load_dotenv()

MODEL_NAME = "gemini-2.5-flash"

# (criterion, weight) - weights add up to 100, so the final ATS score is a
# weighted sum computed in code, not a number the LLM makes up.
CRITERIA = [
    ("Skills Match", 20),
    ("Experience Relevance", 15),
    ("Role Alignment", 15),
    ("Keyword Coverage", 10),
    ("Projects", 10),
    ("Quantified Achievements", 10),
    ("Education", 5),
    ("Certifications", 5),
    ("Soft Skills", 5),
    ("Technical Depth", 5),
]


class AnalysisError(Exception):
    """Raised with a user-friendly message when analysis cannot complete."""


_model = None


def _get_api_key():
    # Laptop pe .env se, cloud pe Streamlit Secrets se
    key = os.getenv("GOOGLE_API_KEY")
    if key:
        return key
    try:
        return st.secrets["GOOGLE_API_KEY"]
    except Exception:
        return None


def _get_model():
    global _model
    if _model is None:
        api_key = _get_api_key()
        if not api_key:
            raise AnalysisError(
                "GOOGLE_API_KEY not found. Add it to your .env file "
                "(local) or Streamlit Secrets (cloud)."
            )
        genai.configure(api_key=api_key)
        _model = genai.GenerativeModel(MODEL_NAME)
    return _model


def _build_prompt(context, job_description):
    names = "\n".join(f"- {name}" for name, _ in CRITERIA)
    return f"""
You are an ATS Resume Analyzer.

You are NOT given the full resume. You are given EVIDENCE: resume excerpts that
were retrieved from a vector database for each job requirement, together with a
similarity score (0 to 1, higher = more relevant).

Rules:
- Base every judgement ONLY on the evidence below. Never invent skills.
- If a requirement has no relevant excerpt (low similarity), treat it as missing.
- Score each criterion from 0 to 10 and give a one-sentence reason.

Criteria (return all of them, in this order):
{names}

Return ONLY valid JSON in exactly this format:
{{
  "criteria": [{{"name": "Skills Match", "score": 0, "reason": ""}}],
  "matching_skills": [],
  "missing_skills": [],
  "strengths": [],
  "weaknesses": [],
  "suggestions": [],
  "interview_questions": []
}}

EVIDENCE:
{context}

JOB DESCRIPTION:
{job_description}
"""


def _parse_json(raw):
    raw = (raw or "").strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw).strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise AnalysisError(
            "Gemini returned an invalid response. Please try again."
        ) from exc


def _normalise_criteria(returned):
    """Make sure all 10 criteria exist, in order, with scores clamped to 0-10."""
    by_name = {}
    for item in returned or []:
        try:
            by_name[str(item.get("name", "")).strip().lower()] = item
        except AttributeError:
            continue

    criteria = []
    for name, weight in CRITERIA:
        item = by_name.get(name.lower(), {})
        try:
            score = float(item.get("score", 0))
        except (TypeError, ValueError):
            score = 0.0
        score = max(0.0, min(10.0, score))
        criteria.append(
            {
                "name": name,
                "weight": weight,
                "score": score,
                "reason": item.get("reason", "Not returned by the model."),
            }
        )
    return criteria


def compute_ats_score(criteria):
    """Weighted sum of criterion scores -> integer 0-100."""
    total = sum(c["score"] / 10 * c["weight"] for c in criteria)
    return int(round(total))


def analyze_resume(resume_text, job_description, model=None, embed_fn=embed_texts):
    chunks = chunk_text(resume_text)
    if not chunks:
        raise AnalysisError(
            "No readable text found in the PDF. Scanned resumes are not supported."
        )

    requirements = extract_requirements(job_description)
    queries = requirements + STANDARD_QUERIES

    collection = build_index(chunks, embed_fn=embed_fn)
    try:
        retrieved = retrieve(collection, queries, embed_fn=embed_fn)
    finally:
        drop_index(collection)

    prompt = _build_prompt(format_context(retrieved), job_description)

    try:
        response = (model or _get_model()).generate_content(
            prompt,
            generation_config=genai.GenerationConfig(
                temperature=0.2, response_mime_type="application/json"
            ),
        )
    except AnalysisError:
        raise
    except Exception as exc:  # network / quota / API errors
        raise AnalysisError(f"Gemini request failed: {exc}") from exc

    data = _parse_json(response.text)

    criteria = _normalise_criteria(data.get("criteria"))
    result = {
        "ats_score": compute_ats_score(criteria),
        "criteria": criteria,
        "matching_skills": data.get("matching_skills", []),
        "missing_skills": data.get("missing_skills", []),
        "strengths": data.get("strengths", []),
        "weaknesses": data.get("weaknesses", []),
        "suggestions": data.get("suggestions", []),
        "interview_questions": data.get("interview_questions", []),
        "retrieved": retrieved,
        "chunk_count": len(chunks),
    }
    return result
