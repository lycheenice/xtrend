# xtrend

追踪 X 上 AI 趋势的本地系统。设计文档：`docs/superpowers/specs/2026-04-19-xtrend-design.md`。

## 开发

```bash
uv sync
uv run pytest
uv run xtrend --help
```

## 运行

见 `scripts/crontab.example` 和 `scripts/launchd/xtrend-webhook.plist`。

## 部署到 macmini

### 1. 安装 webhook 服务（launchd）

```bash
cp scripts/launchd/xtrend-webhook.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/com.lychee.xtrend-webhook.plist
launchctl list | grep xtrend
```

### 2. 安装 cron 任务

```bash
# 预览
cat scripts/crontab.example
# 合并到现有 crontab
(crontab -l 2>/dev/null; cat scripts/crontab.example) | crontab -
```

### 3. 配置 secrets（.env）

```bash
cat > .env <<EOF
APIFY_TOKEN=...
ANTHROPIC_API_KEY=...
OPENROUTER_API_KEY=...
FEISHU_APP_ID=...
FEISHU_APP_SECRET=...
FEISHU_VERIFY_TOKEN=...
EOF
```

Update `config/sources.yaml` with your actual Feishu `chat_id` values (replace `oc_*_placeholder`).

### 4. 暴露 webhook（cloudflare tunnel）

```bash
brew install cloudflared
cloudflared tunnel --url http://localhost:3721
# Copy the https URL into Feishu 开发者后台 → 事件订阅 → Request URL
```
