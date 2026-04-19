# xtrend

追踪 X（Twitter）上 AI 领域最新趋势，红警即时触达飞书，深度调研自动产出选题包交给 miraclefarms 发布。飞书 Bot = 双向交互界面。

本地 macmini 运行，月度预算 **≤ $10**。

设计文档：`docs/superpowers/specs/2026-04-19-xtrend-design.md`

---

## 快速开始

### 1. 安装依赖

```bash
cd /Users/lychee/mycode/xtrend
uv sync
```

### 2. 配置 Secrets

在项目根目录创建 `.env`（已被 gitignore）：

```bash
cat > .env <<'EOF'
ANTHROPIC_API_KEY=sk-ant-...        # 必须，smart 模型链
OPENROUTER_API_KEY=sk-or-...        # 必须，cheap 模型链
APIFY_TOKEN=...                     # 可选，无此 key 会自动降级到 Nitter
MINIMAX_API_KEY=...                 # 可选，进一步降级
FEISHU_APP_ID=cli_xxx               # 飞书机器人，如需飞书交互则必填
FEISHU_APP_SECRET=xxx
FEISHU_VERIFY_TOKEN=xxx             # 自选值，需与飞书后台配置一致
EOF
```

**最小可用配置**：只需 `ANTHROPIC_API_KEY` + `OPENROUTER_API_KEY`，即可运行 `tick` 全流程（飞书相关功能降级为 console 输出）。

### 3. 初始化数据库

```bash
uv run xtrend init-db
```

这会创建 `data/xtrend.db`（SQLite）并将 `config/people.yaml` 中的种子人物写入。

### 4. 运行一次采集

```bash
uv run xtrend tick
```

`tick` 是完整流水线：harvest → classify → detect → research → publish，默认抓取最近 6 小时的推文。

### 5. 验证结果

```bash
# 查看采集到的推文数
uv run python -c "
from xtrend.core import db
c = db.connect('data/xtrend.db')
n = c.execute('SELECT COUNT(*) FROM posts').fetchone()[0]
e = c.execute('SELECT COUNT(*) FROM events').fetchone()[0]
print(f'{n} posts, {e} events')
"

# 查看预算消耗
uv run python -c "
from xtrend.core import db
c = db.connect('data/xtrend.db')
print('x_data: $', db.month_spend(c, category='x_data'))
print('llm:    $', db.month_spend(c, category='llm'))
"
```

---

## 架构

```
硬核 Python (<1000 LOC):           软核 .claude/skills/:
├─ harvest / dedup / storage       ├─ classify       (归类 + topic_key)
├─ adapter routing (4 Protocol)    ├─ detect-redalert (规则 + LLM 评分)
├─ cron & scheduling               ├─ research       (深度调研，smart model)
└─ FastAPI webhook                 └─ brief-packager (打包给 miraclefarms)
```

数据流：

```
X 数据源 (Apify/Nitter)
    │ 每 2h
    ▼
harvest → dedup → posts (SQLite)
                      │
                      ▼
            classify skill → events (category, topic_key)
                      │
                      ▼
            detect-redalert (R1/R2/R3 规则)
                      │
        ┌─────────────┼──────────────┐
        ▼             ▼              ▼
  daily-brief    红警触发      events.status=open
  (每日 08:00)   │              (留待后续窗口观察)
                 ▼
          research skill
                 │
                 ▼
          brief-packager skill
                 │
                 ▼
          飞书通知 + miraclefarms briefs_inbox/
```

---

## 命令详解

| 命令 | 用途 | 自动调度 |
|------|------|----------|
| `uv run xtrend init-db` | 首次初始化数据库 + 导入种子人物 | 仅首次 |
| `uv run xtrend tick` | 完整流水线：采集→分类→红警检测→深研→提交 | cron 每 2h |
| `uv run xtrend harvest` | 仅采集 X 推文 | - |
| `uv run xtrend classify` | 仅分类未归类推文 | - |
| `uv run xtrend detect` | 仅运行红警检测 | - |
| `uv run xtrend daily-brief` | 发送每日摘要到飞书 | cron 08:00 |
| `uv run xtrend drain-tasks` | 消费飞书下发的临时任务 | cron 每 10min |
| `uv run xtrend serve` | 启动 FastAPI webhook 服务 | launchd 常驻 |

`tick` 支持 `--since-hours` 参数（默认 6），控制抓取多长时间内的推文。

---

## 配置文件

所有配置在 `config/` 目录下，修改后下次 cron 执行时生效。

### config/people.yaml — 追踪人物

```yaml
people:
  - { handle: sama, display_name: "Sam Altman", category: foundation, weight: 3 }
  - { handle: karpathy, display_name: "Andrej Karpathy", category: foundation, weight: 3 }
```

- `handle`：X 用户名（不含 @）
- `category`：五大分类之一（`infra` / `agent` / `foundation` / `app` / `research`）
- `weight`：权重 1-3，weight ≥ 2 的人物参与红警 R1 跨人规则判定
- `display_name`：可选，显示名

### config/categories.yaml — 分类与关键词

```yaml
categories:
  infra:
    label: "AI Infra"
    keywords: [vllm, sglang, triton, cuda, ...]
```

每个分类有 `label`（中文名）和 `keywords`（用于分类推文的参考关键词列表）。

### config/sources.yaml — 数据源配置

```yaml
x:
  primary: apify          # apify | nitter | mock
  apify:
    token_env: APIFY_TOKEN
    actor: "apidojo/tweet-scraper"
  nitter:
    instances:
      - https://nitter.net
      - https://nitter.privacydev.net
```

- `primary`：首选数据源，apify 需 token，无 token 自动降级到 nitter
- `llm`：配置 smart/cheap 模型链和降级顺序
- `feishu`：配置飞书 App 凭证和频道 chat_id
- `miraclefarms`：配置本地 miraclefarms 仓库路径

### config/runtime.yaml — 运行时参数

```yaml
harvest:
  interval_hours: 2
  timeline_since_hours: 6
  max_posts_per_person: 50

redalert:
  r1_window_hours: 72       # R1 跨人规则时间窗口
  r1_min_people: 2           # R1 最少几人同时关注
  r1_min_weight: 2           # R1 人物最低权重
  r2_min_posts: 3            # R2 单人连续几条聚焦同话题
  r3_likes_threshold: 10000  # R3 病毒级点赞阈值
  r3_core_replies: 50        # R3 核心圈回复数阈值

budget:
  monthly_limit_usd: 10.0
  warn_at_pct: 80            # 80% 预算时告警
  stop_llm_at_pct: 100       # 100% 预算时停止 LLM 调用
  x_budget_usd: 5.0
  llm_budget_usd: 5.0

hot_words: []                # 额外关注的关键词，可通过飞书动态添加
```

---

## 红警规则

三条规则任一命中即触发红警：

| 规则 | 含义 | 参数 |
|------|------|------|
| **R1 跨人共识** | 72h 内 ≥2 名核心人物（weight ≥ 2）涉及同一 topic_key | `r1_window_hours`, `r1_min_people`, `r1_min_weight` |
| **R2 单人聚焦** | 单个核心人物连续 ≥3 条推文聚焦同一 topic_key | `r2_min_posts` |
| **R3 病毒级** | 核心人物推文 24h 内 ≥10k likes 且 ≥50 核心圈回复 | `r3_likes_threshold`, `r3_core_replies` |

红警触发后自动进入深研流程：research skill → brief-packager skill → 飞书通知 → 等待确认发布到 miraclefarms。

---

## 飞书交互

在飞书群中 @bot 发消息即可交互，支持以下指令（自然语言，由 LLM 解析）：

| 指令 | 示例 | 效果 |
|------|------|------|
| 新增追踪对象 | `盯一下 @dan_abramov, agent 类` | 添加到 people 表 |
| 新增关键词 | `关注 MCP 和 tool use` | 追加到 runtime.yaml 的 hot_words |
| 临时调研 | `调研 DeepSeek V4 最近两周` | 排入任务队列 |
| 状态查询 | `今天抓了多少` | 返回 24h 采集统计 |

解析失败的消息会收到"没听懂"回复。

---

## 部署到 macmini

### 1. 配置飞书频道 ID

编辑 `config/sources.yaml`，将 placeholder 替换为真实的飞书群 chat_id：

```yaml
feishu:
  channels:
    daily: "oc_xxxxxxx"       # 日报频道
    redalert: "oc_xxxxxxx"    # 红警频道
    ops: "oc_xxxxxxx"         # 运维告警频道
```

### 2. 启动 webhook 服务

```bash
# 方式一：launchd（推荐，开机自启 + 自动重启）
cp scripts/launchd/xtrend-webhook.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/com.lychee.xtrend-webhook.plist

# 方式二：手动前台运行（调试用）
uv run xtrend serve
```

服务监听 `127.0.0.1:3721`。

### 3. 暴露公网（cloudflare tunnel）

```bash
brew install cloudflared
cloudflared tunnel --url http://localhost:3721
```

将输出的 https URL 填入飞书开发者后台 → 事件订阅 → Request URL。

### 4. 安装 cron 定时任务

```bash
# 预览
cat scripts/crontab.example

# 合并到现有 crontab
(crontab -l 2>/dev/null; cat scripts/crontab.example) | crontab -
```

cron 调度：
- **每 2 小时**：`xtrend tick`（采集 + 分类 + 红警 + 深研）
- **每日 08:00**：`xtrend daily-brief`（早晨日报）
- **每 10 分钟**：`xtrend drain-tasks`（消费飞书下发的任务）

---

## 数据目录

```
data/                    # gitignore，本地运行时状态
├── xtrend.db            # SQLite 数据库（6 张表）
├── raw/                 # 按 YYYY-MM-DD.jsonl 存原始推文，滚动 14 天
└── briefs/              # 深研产出的选题包目录

logs/                    # gitignore
├── xtrend.log           # 结构化 JSON 日志
├── self-evolve.md       # AI 自改审计
├── webhook.out.log      # launchd webhook 标准输出
└── webhook.err.log      # launchd webhook 错误输出
```

---

## 自主迭代

- **低风险改动**（config/\*.yaml、.claude/skills/\*\*）：AI 自动提交到 `auto/*` 分支，pytest + dry-run 通过后 fast-forward 到 main，审计记录在 `logs/self-evolve.md`
- **高风险改动**（core/ 代码、Protocol 签名）：AI 写提案到 `proposals/`，通过飞书 ops 频道通知人工 review

---

## 开发

```bash
uv sync                  # 安装依赖
uv run pytest            # 运行全部测试（51 tests）
uv run pytest -v         # 详细输出
uv run ruff check .      # lint
uv run ruff format .     # 格式化
uv run xtrend --help     # 查看所有命令
```

### 测试文件说明

| 测试文件 | 覆盖模块 |
|----------|----------|
| test_models.py | Pydantic 数据模型 |
| test_db.py | SQLite schema + 查询 |
| test_config.py | 配置加载 |
| test_dedup.py | 去重 + topic_key |
| test_budget.py | 预算守卫 |
| test_x_source.py | X 数据源 (Mock + Nitter 解析) |
| test_llm_router.py | LLM 路由 + 降级 |
| test_feishu_intent.py | 飞书意图解析 |
| test_miraclefarms.py | miraclefarms 文件输出 |
| test_harvest.py | 采集流程 |
| test_detect.py | 红警检测 R1/R2/R3 |
| test_research.py | 深研输入构建 + 校验 |
| test_tick_e2e.py | 端到端流水线 |
| test_tasks.py | 任务队列 + drain |
| test_webhook.py | FastAPI webhook |
| test_smoke.py | CLI 可用性 + 全模块可导入 |

---

## 预算追踪

```bash
uv run python -c "
from xtrend.core import db
c = db.connect('data/xtrend.db')
print('x_data:', db.month_spend(c, category='x_data'))
print('llm:   ', db.month_spend(c, category='llm'))
print('total: ', db.month_spend(c))
"
```

月度预算 $10，其中 X 数据 $5 + LLM $5。预算耗尽后 LLM 链路自动停止，X 采集不受影响（但不产研判）。
