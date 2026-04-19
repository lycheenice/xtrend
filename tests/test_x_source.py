from pathlib import Path
from xtrend.adapters.x_source import MockXSource, parse_nitter_html

FIXTURES = Path(__file__).parent / "fixtures"


def test_mock_returns_seeded():
    src = MockXSource(
        posts=[
            {
                "id": "1",
                "author_handle": "a",
                "text": "hi",
                "url": "https://x.com/a/status/1",
                "posted_at": 100,
                "fetched_at": 200,
            }
        ]
    )
    out = src.fetch_user_timeline("a", since=0)
    assert len(out) == 1
    assert out[0].id == "1"


def test_mock_filters_by_since():
    src = MockXSource(
        posts=[
            {
                "id": "1",
                "author_handle": "a",
                "text": "old",
                "url": "u",
                "posted_at": 100,
                "fetched_at": 200,
            },
            {
                "id": "2",
                "author_handle": "a",
                "text": "new",
                "url": "u",
                "posted_at": 300,
                "fetched_at": 400,
            },
        ]
    )
    out = src.fetch_user_timeline("a", since=200)
    assert [p.id for p in out] == ["2"]


def test_parse_nitter_html_extracts_post():
    html = (FIXTURES / "nitter_sample.html").read_text()
    posts = parse_nitter_html(html, author_handle="karpathy")
    assert len(posts) == 1
    p = posts[0]
    assert p.id == "1800000001"
    assert p.author_handle == "karpathy"
    assert "RL" in p.text
    assert p.metrics["likes"] == 123
