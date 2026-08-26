"""
AI/sentiment.py
-----------------
Sentiment Analysis module.

ML mode: Hugging Face `sentiment-analysis` pipeline running the
DistilBERT checkpoint `distilbert-base-uncased-finetuned-sst-2-english`
(this is the literal DistilBERT model from the tech stack).

Fallback mode: small lexicon-based scorer, fully offline.
"""

from AI.config import USE_ML_MODELS, SENTIMENT_MODEL_NAME

_pipeline = None

NEGATIVE_WORDS = [
    "not", "no", "never", "problem", "issue", "broken", "damaged", "bad",
    "worst", "delay", "ignored", "nobody", "fail", "failed", "leak",
    "overflow", "unsafe", "dirty", "smell", "stink", "urgent", "danger",
]
POSITIVE_WORDS = ["good", "great", "thanks", "thank you", "resolved", "fixed", "clean", "excellent", "happy"]


def _load_pipeline():
    global _pipeline
    if _pipeline is not None:
        return _pipeline
    try:
        from transformers import pipeline
        _pipeline = pipeline("sentiment-analysis", model=SENTIMENT_MODEL_NAME)
        return _pipeline
    except Exception as e:
        print(f"[sentiment] Falling back to lexicon mode - could not load DistilBERT: {e}")
        _pipeline = False
        return False


def _sentiment_lexicon(text: str) -> str:
    text_lower = text.lower()
    neg = sum(1 for w in NEGATIVE_WORDS if w in text_lower)
    pos = sum(1 for w in POSITIVE_WORDS if w in text_lower)
    if neg > pos:
        return "Negative"
    if pos > neg:
        return "Positive"
    return "Neutral"


def analyze_sentiment(text: str) -> str:
    """Returns 'Positive' | 'Negative' | 'Neutral'."""
    if USE_ML_MODELS:
        pipe = _load_pipeline()
        if pipe:
            try:
                result = pipe(text[:512])[0]  # DistilBERT max token safety truncation
                label = result["label"]
                if label == "POSITIVE":
                    return "Positive"
                elif label == "NEGATIVE":
                    return "Negative"
                return "Neutral"
            except Exception as e:
                print(f"[sentiment] ML inference failed, using lexicon: {e}")
    return _sentiment_lexicon(text)
