import pytest
from xtrend.adapters.llm import MockLLM, LLMRouter, BudgetDeniedLLM
from xtrend.core.budget import BudgetExceeded


def test_mock_returns_canned_response():
    m = MockLLM(responses={"smart": "smart-answer", "cheap": "cheap-answer"})
    out = m.chat(system="s", user="u", model_hint="smart")
    assert out.text == "smart-answer"
    assert out.provider == "mock"


def test_router_tries_providers_in_order_on_failure():
    failing = BudgetDeniedLLM(provider="a")
    working = MockLLM(responses={"smart": "from-b"}, provider="b")
    router = LLMRouter(smart_chain=[failing, working], cheap_chain=[working])
    out = router.chat(system="s", user="u", model_hint="smart")
    assert out.text == "from-b"
    assert out.provider == "b"


def test_router_raises_when_all_providers_fail():
    a = BudgetDeniedLLM(provider="a")
    b = BudgetDeniedLLM(provider="b")
    router = LLMRouter(smart_chain=[a, b], cheap_chain=[a])
    with pytest.raises(BudgetExceeded):
        router.chat(system="s", user="u", model_hint="smart")


def test_cheap_hint_uses_cheap_chain():
    cheap = MockLLM(responses={"cheap": "cheap-out"}, provider="cheap-p")
    smart = MockLLM(responses={"smart": "smart-out"}, provider="smart-p")
    router = LLMRouter(smart_chain=[smart], cheap_chain=[cheap])
    out = router.chat(system="s", user="u", model_hint="cheap")
    assert out.provider == "cheap-p"
