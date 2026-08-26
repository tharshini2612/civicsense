"""
AI/duplicate.py
------------------
Duplicate Complaint Detection module.

ML mode: Sentence-Transformers (all-MiniLM-L6-v2) embeddings + cosine
similarity against existing complaints in the same category. Anything
above DUPLICATE_THRESHOLD is flagged as a likely duplicate.

Fallback mode: difflib.SequenceMatcher text similarity, fully offline.
"""

import difflib
from AI.config import USE_ML_MODELS, DUPLICATE_THRESHOLD

_embedder = None


def _load_embedder():
    global _embedder
    if _embedder is not None:
        return _embedder
    try:
        from sentence_transformers import SentenceTransformer
        from AI.config import SENTENCE_MODEL_NAME
        _embedder = SentenceTransformer(SENTENCE_MODEL_NAME)
        return _embedder
    except Exception as e:
        print(f"[duplicate] Falling back to difflib mode - could not load ML model: {e}")
        _embedder = False
        return False


def _similarity_ml(text: str, existing_texts: list) -> float:
    from sentence_transformers import util
    embedder = _load_embedder()
    query_emb = embedder.encode(text, convert_to_tensor=True)
    corpus_emb = embedder.encode(existing_texts, convert_to_tensor=True)
    hits = util.cos_sim(query_emb, corpus_emb)[0]
    return float(hits.max()) if len(hits) else 0.0, int(hits.argmax()) if len(hits) else -1


def _similarity_difflib(text: str, existing_texts: list):
    best_score, best_idx = 0.0, -1
    for i, other in enumerate(existing_texts):
        score = difflib.SequenceMatcher(None, text.lower(), other.lower()).ratio()
        if score > best_score:
            best_score, best_idx = score, i
    return best_score, best_idx


def check_duplicate(text: str, existing_complaints: list):
    """
    existing_complaints: list of dicts with keys 'complaint_id' and 'complaint'
    (already filtered to same category by the caller for speed/accuracy).

    Returns (is_duplicate: bool, matched_complaint_id: str|None, score: float)
    """
    if not existing_complaints:
        return False, None, 0.0

    texts = [c["complaint"] for c in existing_complaints]

    score, idx = 0.0, -1
    if USE_ML_MODELS:
        embedder = _load_embedder()
        if embedder:
            try:
                score, idx = _similarity_ml(text, texts)
            except Exception as e:
                print(f"[duplicate] ML similarity failed, using difflib: {e}")
                score, idx = _similarity_difflib(text, texts)
        else:
            score, idx = _similarity_difflib(text, texts)
    else:
        score, idx = _similarity_difflib(text, texts)

    if idx >= 0 and score >= DUPLICATE_THRESHOLD:
        return True, existing_complaints[idx]["complaint_id"], round(score, 3)
    return False, None, round(score, 3)
