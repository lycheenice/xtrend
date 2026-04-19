---
name: brief-packager
description: Finalize a BriefPackage for miraclefarms consumption
model: cheap
---

# brief-packager skill

Input: a BriefPackage draft from the `research` skill.
Output: the same package with:
- `title` prefixed with `AI Infra 早报｜` if category is `infra`, else plain descriptive title
- All required fields validated
- `slug` normalized to kebab-case (lowercase, no spaces, <60 chars)

If any required field is missing or invalid, return `{"error": "...description..."}` at `$OUTPUT_PATH` instead.

Output format: same JSON schema as research output.
