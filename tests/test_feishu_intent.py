from xtrend.adapters.feishu import parse_intent
from xtrend.adapters.llm import MockLLM
import json


def _llm(payload: dict) -> MockLLM:
    return MockLLM(responses={"cheap": json.dumps(payload)})


def test_parse_add_person():
    llm = _llm(
        {
            "intent": "add_person",
            "params": {"handle": "dan_abramov", "category": "agent"},
        }
    )
    out = parse_intent(llm, "盯一下 @dan_abramov, agent 类")
    assert out.intent == "add_person"
    assert out.params["handle"] == "dan_abramov"


def test_parse_adhoc_research():
    llm = _llm(
        {"intent": "adhoc_research", "params": {"query": "DeepSeek V4 最近两周"}}
    )
    out = parse_intent(llm, "调研 DeepSeek V4 最近两周")
    assert out.intent == "adhoc_research"


def test_parse_fallback_on_bad_json():
    llm = MockLLM(responses={"cheap": "not json at all"})
    out = parse_intent(llm, "???")
    assert out.intent == "unknown"
