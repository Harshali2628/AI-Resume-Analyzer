"""Lightweight RAG pipeline for the AI Resume Analyzer.

Flow:  resume text -> chunks -> embeddings -> ChromaDB -> top-k retrieval per
job requirement -> evidence passed to Gemini (see gemini_helper.py).
"""

import re
import uuid
from functools import lru_cache

import chromadb

EMBED_MODEL_NAME = "all-MiniLM-L6-v2"   # 384-dimensional sentence embeddings
CHUNK_SIZE = 400                        # characters per chunk
CHUNK_OVERLAP = 80                      # characters shared between neighbours
TOP_K = 3                               # chunks retrieved per requirement

# Always retrieve evidence for these, so criteria like education, projects and
# certifications are judged even if the job description never mentions them.
STANDARD_QUERIES = [
    "education degree university CGPA",
    "projects built and technologies used",
    "certifications and courses completed",
    "quantified achievements with numbers and percentages",
    "internship or work experience",
]


# --------------------------------------------------------------------------
# Embeddings
# --------------------------------------------------------------------------
@lru_cache(maxsize=1)
def _load_model():
    # Imported lazily so the heavy torch import only happens when needed.
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(EMBED_MODEL_NAME)


def embed_texts(texts):
    """Return L2-normalised embeddings as plain lists (cosine-ready)."""
    model = _load_model()
    vectors = model.encode(
        list(texts), normalize_embeddings=True, show_progress_bar=False
    )
    return vectors.tolist()


# --------------------------------------------------------------------------
# Chunking
# --------------------------------------------------------------------------
def chunk_text(text, chunk_size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
    """Split text into overlapping chunks, preferring to cut at whitespace."""
    if overlap >= chunk_size:
        raise ValueError("overlap must be smaller than chunk_size")

    text = re.sub(r"[ \t]+", " ", text or "")
    text = re.sub(r"\n{2,}", "\n", text).strip()
    if not text:
        return []

    chunks, start, n = [], 0, len(text)
    while start < n:
        end = min(start + chunk_size, n)
        if end < n:
            cut = max(text.rfind("\n", start, end), text.rfind(" ", start, end))
            if cut > start + chunk_size // 2:
                end = cut
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= n:
            break
        start = max(end - overlap, start + 1)
    return chunks


# --------------------------------------------------------------------------
# Job description -> list of requirements (used as retrieval queries)
# --------------------------------------------------------------------------
_BULLET_PREFIX = re.compile(r"^[\s\u2022\u25cf\u25aa\u25e6\u00b7*\-\u2013\u2014\d.)]+")


def extract_requirements(job_description, max_items=15):
    requirements = []
    for line in (job_description or "").splitlines():
        line = _BULLET_PREFIX.sub("", line).strip()
        for sentence in re.split(r"(?<=[.;!?])\s+", line):
            sentence = sentence.strip()
            if 15 <= len(sentence) <= 300 and sentence not in requirements:
                requirements.append(sentence)

    if not requirements:  # unstructured JD: fall back to chunking it
        requirements = chunk_text(job_description or "")

    return requirements[:max_items]


# --------------------------------------------------------------------------
# Vector store (ChromaDB, in-memory, one temporary collection per analysis)
# --------------------------------------------------------------------------
_client = None


def _get_client():
    global _client
    if _client is None:
        _client = chromadb.EphemeralClient()
    return _client


def build_index(chunks, embed_fn=embed_texts):
    """Embed chunks and store them in a fresh cosine-similarity collection."""
    collection = _get_client().create_collection(
        name=f"resume_{uuid.uuid4().hex}",
        metadata={"hnsw:space": "cosine"},
    )
    collection.add(
        ids=[f"chunk_{i}" for i in range(len(chunks))],
        documents=chunks,
        embeddings=embed_fn(chunks),
        metadatas=[{"chunk_index": i} for i in range(len(chunks))],
    )
    return collection


def drop_index(collection):
    _get_client().delete_collection(collection.name)


# --------------------------------------------------------------------------
# Retrieval
# --------------------------------------------------------------------------
def retrieve(collection, queries, k=TOP_K, embed_fn=embed_texts):
    """Top-k most similar resume chunks for every query.

    ChromaDB returns cosine *distance*; similarity = 1 - distance.
    """
    queries = list(queries)
    if not queries:
        return []

    k = min(k, collection.count())
    result = collection.query(
        query_embeddings=embed_fn(queries),
        n_results=k,
        include=["documents", "distances"],
    )

    retrieved = []
    for query, docs, dists in zip(queries, result["documents"], result["distances"]):
        retrieved.append(
            {
                "requirement": query,
                "matches": [
                    {"text": doc, "similarity": round(1 - dist, 3)}
                    for doc, dist in zip(docs, dists)
                ],
            }
        )
    return retrieved


def format_context(retrieved):
    """Turn retrieval results into the evidence block placed in the prompt."""
    blocks = []
    for i, item in enumerate(retrieved, start=1):
        lines = [f"[{i}] REQUIREMENT: {item['requirement']}"]
        for match in item["matches"]:
            text = match["text"].replace("\n", " ")
            lines.append(f"    - (similarity {match['similarity']}) {text}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)
