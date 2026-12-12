import re

# твои ключевые навыки (можно расширять)
MY_SKILLS = {
    "python", "django", "fastapi", "flask", "celery", "kafka",
    "postgresql", "mysql", "sqlite", "redis", "rest", "webrtc",
    "linux", "git", "ci/cd", "kubernetes", "helm", "argocd", "sql"
}

def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower())

def score_relevance(title: str, body: str) -> float:
    txt = normalize(title + " " + body)
    hits = 0
    for kw in MY_SKILLS:
        if kw in txt:
            hits += 1
    return hits / max(6, len(MY_SKILLS))  # мягкая нормализация
