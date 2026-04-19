from xtrend.core.dedup import dedup_posts, topic_key_from_text
from xtrend.core.models import Post


def _mk(pid: str, text: str = "hi", handle: str = "a") -> Post:
    return Post(
        id=pid,
        author_handle=handle,
        text=text,
        url=f"https://x.com/{handle}/status/{pid}",
        posted_at=100,
        fetched_at=200,
    )


def test_dedup_removes_duplicate_ids():
    posts = [_mk("1"), _mk("1"), _mk("2")]
    out = dedup_posts(posts)
    assert [p.id for p in out] == ["1", "2"]


def test_dedup_preserves_first_seen():
    a = _mk("1", text="first")
    b = _mk("1", text="second")
    out = dedup_posts([a, b])
    assert out[0].text == "first"


def test_topic_key_normalizes_case_and_whitespace():
    k1 = topic_key_from_text("vLLM v0.6 launched!")
    k2 = topic_key_from_text("  VLLM  V0.6 launched   ")
    assert k1 == k2


def test_topic_key_strips_urls_and_handles():
    k = topic_key_from_text("@karpathy shared https://arxiv.org/abs/2401 on RL")
    assert "karpathy" not in k
    assert "arxiv" not in k
    assert "rl" in k
