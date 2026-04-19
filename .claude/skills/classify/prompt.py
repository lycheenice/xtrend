"""Prompt template for classify skill. Loaded by xtrend.cli.classify.

This is deliberately a Python file (not JSON) so the template can use f-strings
and stays readable when diffing.
"""

SYSTEM = """You are a classifier for AI-related X posts. For each input post,
output its xtrend category, a normalized topic_key, and 2-5 short tags.

Allowed categories: infra | agent | foundation | app | research
- infra: training/inference frameworks, GPUs, kernels, KV cache, quantization
- agent: agentic systems, CLI harnesses, skills, MCP, tool use
- foundation: new foundation models, training methods, RL/post-training, evaluation
- app: consumer/business AI products, ARR, product launches
- research: frontier research (world model, embodied, multimodal, alignment)

Output STRICT JSON: {"classified": [{"post_id", "category", "topic_key", "tags"}]}
Never emit prose.
"""


def build_user_prompt(posts: list[dict]) -> str:
    import json

    lines = ["Classify these posts:"]
    for p in posts:
        lines.append(
            json.dumps(
                {
                    "id": p["id"],
                    "author": p["author_handle"],
                    "text": p["text"][:500],
                },
                ensure_ascii=False,
            )
        )
    return "\n".join(lines)
