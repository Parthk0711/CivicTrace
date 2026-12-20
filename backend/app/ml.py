import csv
import os
from functools import lru_cache

from .db import ROOT
from .resources import heavy_work

@lru_cache(maxsize=1)
def model():
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import accuracy_score, f1_score
    from sklearn.model_selection import train_test_split
    from sklearn.pipeline import make_pipeline

    with (ROOT / "datasets" / "routing.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    x, y = [r["text"] for r in rows], [r["category"] for r in rows]
    train, test, train_y, test_y = train_test_split(x, y, stratify=y, test_size=.25, random_state=42)
    classifier = make_pipeline(TfidfVectorizer(ngram_range=(1, 2)), LogisticRegression(C=12, random_state=42))
    classifier.fit(train, train_y)
    predictions = classifier.predict(test)
    metrics = {
        "training_cases": len(train),
        "test_cases": len(test),
        "accuracy": accuracy_score(test_y, predictions),
        "macro_f1": f1_score(test_y, predictions, average="macro"),
    }
    return classifier, metrics, list(zip(test, test_y))

def predict(text):
    with heavy_work:
        classifier, _, _ = model()
        probabilities = classifier.predict_proba([text])[0]
    best = probabilities.argmax()
    confidence = float(probabilities[best])
    threshold = float(os.getenv("ROUTING_CONFIDENCE", ".25"))
    return {"category": str(classifier.classes_[best]), "confidence": confidence,
            "threshold": threshold, "needs_review": confidence < threshold}

def similarities(text, candidates):
    if not candidates:
        return []
    try:
        with heavy_work:
            from sklearn.feature_extraction.text import TfidfVectorizer
            from sklearn.metrics.pairwise import cosine_similarity
            vectors = TfidfVectorizer(ngram_range=(1, 2)).fit_transform([text, *candidates])
            return cosine_similarity(vectors[:1], vectors[1:])[0].tolist()
    except ValueError:  # No tokenizable text.
        return [0.0] * len(candidates)
