---
name: classify
description: Classify X posts into 5 xtrend categories + extract topic_key
model: cheap
---

# classify skill

Input: a JSON file at `$INPUT_PATH` containing `{"posts": [{...post...}], "categories": {...}}`.

Output: a JSON file at `$OUTPUT_PATH` containing `{"classified": [{"post_id": str, "category": str, "topic_key": str, "tags": [str]}]}`.

Category must be exactly one of: `infra`, `agent`, `foundation`, `app`, `research`. If no fit, use the closest match — never invent new categories.

`topic_key` should be a short, normalized phrase (<60 chars) capturing the core topic of the post, suitable for grouping multiple posts about the same thing. Example: "vllm h2o kv cache pruning", "deepseek v4 release".

`tags`: 2-5 short English tags.

Do not include prose in the output. Output the JSON only.

## How this skill is invoked

This skill is invoked by `xtrend classify` via `claude -p` subprocess. See `.claude/skills/classify/prompt.py` for the exact prompt template used.
