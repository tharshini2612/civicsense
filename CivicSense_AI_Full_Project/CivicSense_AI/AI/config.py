"""
AI/config.py
-------------
Central switch for the AI layer.

USE_ML_MODELS = False   -> uses real Hugging Face DistilBERT sentiment pipeline
                           and Sentence-Transformers embeddings (downloads
                           models on first run, needs internet, ~1-2 min).
USE_ML_MODELS = False  -> uses fast, fully offline rule/keyword based logic.
                           Great for hackathon demos with flaky wifi or
                           when you just want instant startup.

Every AI module (classifier.py, sentiment.py, duplicate.py) checks this
flag and automatically falls back to the rule-based path if the ML
libraries are not installed or fail to load, so the app NEVER crashes
because a model didn't download in time.
"""

USE_ML_MODELS = True

# Sentence-Transformers model used for duplicate detection (semantic
# similarity) and, when enabled, for zero-shot-style category matching.
SENTENCE_MODEL_NAME = "all-MiniLM-L6-v2"

# Hugging Face sentiment pipeline model (this is the actual DistilBERT
# checkpoint fine-tuned for sentiment - matches the "DistilBERT" +
# "Hugging Face Sentiment Pipeline" items in the tech stack).
SENTIMENT_MODEL_NAME = "distilbert-base-uncased-finetuned-sst-2-english"

# Duplicate detection similarity threshold (0-1)
DUPLICATE_THRESHOLD = 0.80
