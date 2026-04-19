from xtrend.core.models import Post, Person, Event, BriefPackage


def test_post_roundtrip():
    p = Post(
        id="1234567890",
        author_handle="karpathy",
        author_name="Andrej",
        text="hello",
        url="https://x.com/karpathy/status/1234567890",
        posted_at=1700000000,
        fetched_at=1700000100,
        lang="en",
        metrics={"likes": 100, "retweets": 10, "replies": 5},
    )
    assert p.id == "1234567890"
    assert p.metrics["likes"] == 100


def test_person_defaults():
    p = Person(handle="karpathy", category="foundation")
    assert p.weight == 1
    assert p.active is True


def test_event_status_values():
    e = Event(category="infra", topic_key="vllm-kv-cache")
    assert e.status == "open"


def test_brief_package_required_fields():
    pkg = BriefPackage(
        slug="test-slug",
        category="infra",
        title="Test",
        summary="A test summary",
        key_judgements=["j1", "j2"],
        references=[{"url": "https://x.com/a/status/1", "label": "src"}],
        evidence_post_ids=["1"],
    )
    assert pkg.slug == "test-slug"
