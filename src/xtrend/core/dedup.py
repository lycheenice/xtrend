from __future__ import annotations
import hashlib
import re
from xtrend.core.models import Post

_URL_RE = re.compile(r"https?://\S+")
_HANDLE_RE = re.compile(r"@\w+")
_NON_WORD = re.compile(r"[^\w\u4e00-\u9fff]+")


def dedup_posts(posts: list[Post]) -> list[Post]:
    seen: set[str] = set()
    out: list[Post] = []
    for p in posts:
        if p.id in seen:
            continue
        seen.add(p.id)
        out.append(p)
    return out


def topic_key_from_text(text: str, max_tokens: int = 8) -> str:
    t = text.lower()
    t = _URL_RE.sub(" ", t)
    t = _HANDLE_RE.sub(" ", t)
    t = _NON_WORD.sub(" ", t)
    tokens = [w for w in t.split() if len(w) >= 2]
    stopwords = {
        "the",
        "a",
        "an",
        "of",
        "and",
        "or",
        "to",
        "is",
        "are",
        "on",
        "in",
        "at",
        "it",
        "this",
        "that",
        "for",
        "with",
        "be",
        "by",
    }
    tokens = [w for w in tokens if w not in stopwords]
    top = sorted(set(tokens))[:max_tokens]
    canonical = " ".join(top)
    h = hashlib.md5(canonical.encode("utf-8")).hexdigest()[:10]
    return f"{canonical[:60]}#{h}"
