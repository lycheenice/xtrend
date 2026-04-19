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
