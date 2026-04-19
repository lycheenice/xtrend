# xtrend

Track AI trends on X, detect red-alerts when core figures converge on a topic,
auto-research and hand off a brief package to [`miraclefarms`](https://github.com/miraclefarms/miraclefarms.github.io) for publishing.
Feishu bot = bidirectional user interface.

Runs locally on a macmini. Budget target: **≤ $10/month**.

See:
- `docs/superpowers/specs/2026-04-19-xtrend-design.md` — full design
- `docs/superpowers/plans/2026-04-19-xtrend.md` — implementation plan

## Architecture (2 layers)

```
Hard core (Python, <1000 LOC):    Soft core (.claude/skills/):
├─ harvest / dedup / storage      ├─ classify      (归类 + topic_key)
├─ adapter routing                ├─ detect-redalert (规则 + LLM 评分)
├─ cron & scheduling              ├─ research      (深度调研)
└─ webhook                        └─ brief-packager (交给 miraclefarms)
```

## Commands

```bash
uv run xtrend init-db       # first-time setup
uv run xtrend harvest       # fetch timelines
uv run xtrend classify      # classify into events
uv run xtrend detect        # find red-alerts
uv run xtrend tick          # full pipeline (harvest → publish)
uv run xtrend daily-brief   # send morning digest
uv run xtrend drain-tasks   # consume feishu-queued tasks
uv run xtrend serve         # run webhook server (for feishu)
```

## Development

```bash
uv sync
uv run pytest
```

## Deployment (macmini)

### 1. Secrets (.env)

Minimum required envs (system reads these via `os.environ`):

```
APIFY_TOKEN=                  # optional; falls back to nitter
ANTHROPIC_API_KEY=            # smart model chain
OPENROUTER_API_KEY=           # cheap model chain
MINIMAX_API_KEY=              # optional further fallback
FEISHU_APP_ID=
FEISHU_APP_SECRET=
FEISHU_VERIFY_TOKEN=          # you choose this; put same value in feishu event config
```

### 2. Feishu channel IDs

Edit `config/sources.yaml` → `feishu.channels` to real `oc_*` chat IDs.

### 3. Webhook via cloudflare tunnel (free)

```bash
brew install cloudflared
cloudflared tunnel --url http://localhost:3721
```

Copy the https URL to Feishu 开发者后台 → 事件订阅 → Request URL.

### 4. Install services

```bash
cp scripts/launchd/xtrend-webhook.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/com.lychee.xtrend-webhook.plist

(crontab -l 2>/dev/null; cat scripts/crontab.example) | crontab -
```

## Self-iteration

- **Config changes / skill tweaks** = low-risk; AI auto-commits to `auto/*` branches after pytest + dry-run pass, then fast-forwards to main. Audit in `logs/self-evolve.md`.
- **Core code / Protocol changes** = high-risk; AI writes a proposal to `proposals/` and notifies you via Feishu ops channel. You review and apply.

## Budget tracking

```bash
uv run python -c "from xtrend.core import db; from xtrend.core.config import load_config; from pathlib import Path; c = db.connect('data/xtrend.db'); print('x_data:', db.month_spend(c, category='x_data')); print('llm:', db.month_spend(c, category='llm'))"
```
