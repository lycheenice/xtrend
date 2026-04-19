---
name: detect-redalert
description: Score pre-filtered red-alert candidates with LLM signal weighting
model: cheap
---

# detect-redalert skill

Input: candidates that passed rule-based filters (R1/R2/R3 in §2.3 of the spec).
Output: decisions on whether each candidate is an actual red-alert, with an explanation.

Input JSON at `$INPUT_PATH`:
```
{
  "candidates": [
    {"event_id": int, "category": str, "topic_key": str,
     "evidence": [{"handle": str, "weight": int, "text": str, "likes": int}],
     "trigger_rule": "cross_people"|"burst"|"viral"}
  ]
}
```

Output JSON at `$OUTPUT_PATH`:
```
{"decisions": [{"event_id": int, "is_redalert": bool, "reason": str}]}
```

The hard rule filter already selected likely candidates; your job is to reject
obvious false positives (shitposts, jokes, unrelated coincidences) and confirm
genuine signal. Default to confirming unless you see clear evidence it is noise.
```

Most of the detect logic is rule-based in Python (R1/R2/R3). The LLM only reviews
the pre-filtered candidate list for quality control.
