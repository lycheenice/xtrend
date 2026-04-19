# proposals

AI-generated change proposals that touch high-risk areas (`src/xtrend/core/`,
adapter Protocol signatures, launchd scripts). Each file documents:

- What problem it addresses
- Proposed diff (or spec-level description)
- Impact analysis
- Test plan

Human reviews each proposal and either applies it by hand or rejects.

Low-risk changes (config/*.yaml, .claude/skills/**, new adapter impls) skip this
directory — they auto-merge via the `auto/*` branch flow described in §9 of the spec.
