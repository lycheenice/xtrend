# xtrend — 设计文档

- **日期**：2026-04-19
- **作者**：lychee + Claude
- **状态**：设计评审中
- **相关仓库**：`/Users/lychee/mycode/xtrend`（本仓库）、`/Users/lychee/mycode/miraclefarms.github.io`（下游发布仓）

---

## 1. 问题与目标

追踪 X（Twitter）上 AI 领域的最新趋势，让我在 macmini 本地自动盯盘，红警即时触达飞书，深度调研自动产出可被 `miraclefarms` 使用的选题包。

### 设计约束（不可让步）

1. **精简**：硬核 Python 代码目标 <1000 LOC；任何一个模块/skill <200 行
2. **易读**：目录结构一眼看懂；硬核看起来像普通 Python，软核看起来像 prompt 文档
3. **自主迭代**：系统能通过飞书对话动态扩展追踪目标；AI 能安全改写软核（skill / 配置）
4. **运行环境**：macmini + launchd + cron，通过 cloudflare tunnel 暴露飞书 webhook
5. **月度预算 ≤ $10**：X 数据 ~$5 + LLM ~$5

### 非目标（显式排除）

- 不做 Web UI / 前端；飞书 + markdown 文件就是全部界面
- 不做多租户 / 多用户权限
- 不做实时流（秒级）；**分钟级延迟可接受**
- 不写数据到任何云数据库；只用本地 SQLite
- 不做复杂 workflow 引擎；就一个 SQLite `tasks` 表当队列

---

## 2. 产品定义

### 2.1 五大追踪分类（≤5 硬上限）

| # | 分类 | 覆盖 | 代表人物（种子） |
|---|------|------|-----------|
| 1 | **AI Infra** | 训练/推理框架、芯片、分布式、KV cache、量化、serving | tri_dao, woosuk_k, lmsysorg, vllm_project, lucidrains |
| 2 | **AI Agent & Harness** | Agentic 系统、CLI harness、skill/tool use、MCP、workflow | swyx, hwchase17, shishirmehrotra, amasad |
| 3 | **Foundation Models** | 新模型、训练方法、post-training/RL、evaluation | sama, karpathy, ilya_sutskever, jeffrey_dean, ylecun |
| 4 | **AI App & Product** | 消费/商业化产品、ARR、形态创新 | AravSrinivas, OfficialLoganK, darioamodei |
| 5 | **AI Research Frontier** | 论文驱动的前沿：world model、embodied、multimodal、alignment | DrJimFan, polynoamial |

具体清单落到 `config/people.yaml` + `config/categories.yaml`，每类 5-10 人，支持飞书动态增删。

### 2.2 追踪的信号源

按"核心人物发言"+"社区热点"两条主线：
- **推文**：核心人物 timeline（全量）+ 关键词搜索（按分类关键词过滤）
- **外链内容（被推文提及的）**：论文（arxiv）、技术博客、GitHub 项目、视频（YouTube / B 站）
- 不做无关长尾社区抓取（HN / Reddit 暂不纳入，避免噪音和预算失守）

### 2.3 红警定义

事件（`events` 表一行）满足**任一**条件即升红警：

- **R1. 跨人物共识**：72h 窗口内 ≥2 名核心人物（weight ≥ 2）涉及同一 `topic_key`（发推/转发/回复/引用）
- **R2. 单人聚焦**：单个核心人物连续 ≥3 条推文聚焦同一 `topic_key`
- **R3. 病毒级**：核心人物发的推文 24h 内 ≥ 10k likes 且 ≥ 50 条核心圈回复

红警触发后**默认自动进入深研**（方案 B）：
1. 飞书"redalert"频道推送触发通知（含 event 摘要 + evidence posts）
2. 后台启动 `research` skill，产出 `BriefPackage`
3. 完成后飞书推"调研完成，是否推送至 miraclefarms"→ 你一键确认 / 忽略
4. 确认则写入 `miraclefarms/briefs_inbox/`，由 miraclefarms 现有 writer skill 成文

### 2.4 日常产出

- **每日 08:00**：日报到飞书"daily"频道，每分类 top 3-5 事件 + 判断段
- **红警实时**：飞书"redalert"频道，一事一条
- **深研完成**：飞书 + `miraclefarms/briefs_inbox/YYYY-MM-DD-slug.json`
- **运维报警**：飞书"ops"频道，仅异常（错误 / 预算 80% / 预算 100%）

### 2.5 飞书双向交互（自主迭代的用户入口）

出站：出自前面的产出通道。入站（你 @bot 发消息）：
- 新增追踪对象：`"盯一下 @dan_abramov, agent 类"`
- 新增关键词：`"关注 MCP 和 tool use"`
- 临时调研：`"调研 DeepSeek V4 最近两周"`
- 状态查询：`"今天抓了多少"`

解析由 LLM（cheap model_hint）把自然语言转为结构化 intent 写入 `tasks` 表，下一轮 cron 消费。

---

## 3. 架构

### 3.1 两层分层

硬核（Python）—— **确定性、重复、廉价**：数据抓取、去重、存储、路由、调度、webhook。
软核（`.claude/skills/`）—— **开放性、需要判断**：分类、红警研判、深度调研、选题包打包。

两层通过明确接口通信：硬核 `subprocess.run(["claude", "-p", prompt])` 触发 skill，skill 读写 `data/` 下的 JSON 交换文件。

### 3.2 目录骨架

```
xtrend/
├── README.md
├── pyproject.toml                # uv 管理
├── config/
│   ├── people.yaml
│   ├── categories.yaml
│   ├── sources.yaml
│   └── runtime.yaml
├── src/xtrend/
│   ├── __main__.py               # typer CLI：tick / daily-brief / drain-tasks / ...
│   ├── core/
│   │   ├── db.py
│   │   ├── dedup.py
│   │   ├── budget.py
│   │   ├── scheduler.py
│   │   └── tasks.py
│   ├── adapters/
│   │   ├── x_source.py           # ApifyXSource / NitterXSource / MockXSource
│   │   ├── llm.py                # AnthropicLLM / OpenRouterLLM / MiniMaxLLM + Router
│   │   ├── feishu.py
│   │   └── miraclefarms.py
│   └── server/
│       └── webhook.py            # FastAPI, 飞书事件订阅
├── .claude/skills/
│   ├── classify/SKILL.md
│   ├── detect-redalert/SKILL.md
│   ├── research/SKILL.md
│   └── brief-packager/SKILL.md
├── data/                         # gitignore，本地状态
│   ├── xtrend.db                 # SQLite
│   ├── raw/                      # 滚动 14 天原始 jsonl
│   └── briefs/                   # 已产出的选题包
├── logs/                         # gitignore
├── tests/
├── docs/superpowers/specs/       # 本文档所在位置
└── scripts/
    ├── launchd/xtrend-webhook.plist
    └── crontab.example
```

### 3.3 数据流

```
[X sources]
    │ 每 2h
    ▼
harvest ──► raw jsonl ──► dedup ──► posts (SQLite)
                                        │
                                        ▼
                        classify skill → events (category, topic_key, tags)
                                        │
                                        ▼
                        detect-redalert skill（规则 + LLM 评分）
                                        │
                ┌───────────────────────┼────────────────────────┐
                ▼                       ▼                        ▼
        daily-brief (08:00)        redalert 触发        events.status=open
                │                       │                  （不触发动作，
                │                       │                   留待后续窗口观察）
                │                       ▼
                │               research skill
                │               （抓外链论文/blog/repo，综合判断）
                │                       │
                │                       ▼
                │               brief-packager skill
                │                       │
                ▼                       ▼
        飞书 daily 频道          飞书 redalert 频道
                                        │
                                   你确认后
                                        ▼
                              miraclefarms/briefs_inbox/
```

---

## 4. 存储

### 4.1 SQLite Schema（6 张表）

完整定义见实现计划，关键表：

- `posts`：原始推文
- `people`：核心人物清单（weight、category、active）
- `events`：分类后的事件（category、topic_key、signal_score、status）
- `redalerts`：红警记录（触发规则、通知时间、关联 research task）
- `tasks`：统一任务队列（cron 任务 + 飞书下发的临时任务）
- `budget_ledger`：每次付费 API 调用的记账（X / LLM）

索引：`posts.posted_at`、`events.(category, updated_at)`、`tasks.status`。

### 4.2 文件存储

- `data/raw/YYYY-MM-DD.jsonl`：当日原始 X 抓取结果，滚动保留 14 天
- `data/briefs/YYYY-MM-DD-slug/`：每个深研产出一个目录（package.json + 引用资料）
- `logs/xtrend.log`：结构化 JSON 日志
- `logs/self-evolve.md`：AI 自动演进审计

---

## 5. Adapter 契约

四个外部系统接入点全部用 Protocol 定义，禁止调用方写 vendor 特定代码。

```python
class XSource(Protocol):
    def fetch_user_timeline(self, handle: str, since: int) -> list[Post]: ...
    def search(self, query: str, since: int, limit: int) -> list[Post]: ...

class LLM(Protocol):
    def chat(self, *, system: str, user: str, model_hint: Literal["smart", "cheap"]) -> LLMResponse: ...

class Feishu(Protocol):
    def send(self, channel: str, text: str, card: dict | None = None) -> None: ...

class MiraclefarmsSink(Protocol):
    def submit_brief_package(self, pkg: BriefPackage) -> SubmitResult: ...
```

### 5.1 LLM 路由策略

`model_hint="cheap"` 降级链：OpenRouter(gemini-2.5-flash / deepseek-v3) → MiniMax → Anthropic(Haiku)
`model_hint="smart"` 降级链：Anthropic(Sonnet) → OpenRouter(Claude Sonnet) → MiniMax

每一跳前调用 `budget.guard(provider, est_cost)`，超预算抛 `BudgetExceeded`，调用方决定降级或放弃。

### 5.2 X 数据源策略

默认实现：`ApifyXSource`（apify 每月 $5 免费额度，用 tweet-scraper actor）+ `NitterXSource`（白嫖兜底，nitter 实例列表在 `config/sources.yaml`）。
开发期用 `MockXSource` 读固定 jsonl。

### 5.3 miraclefarms 集成

默认实现：`FileBriefSink` —— 写 `briefs_inbox/YYYY-MM-DD-slug.json`（含主题、摘要、引用链接、核心判断），由 miraclefarms 自身的 `.claude/skills/` writer 处理。
备选实现（未来）：通过 MCP 或 `claude -p` 直接在 miraclefarms 目录起 Claude 子进程写成文。

---

## 6. 软核 Skill 设计

| Skill | 输入 | 输出 | 触发 | model_hint |
|---|---|---|---|---|
| `classify` | 未分类 posts 的 jsonl 路径 | 逐条 `(category, topic_key, tags)` 回写 events 表 | 每次 harvest 后 | cheap |
| `detect-redalert` | 最近 72h events 查询结果（JSON） | 命中 event_id 列表 + 触发规则 | 每小时 | cheap（规则先筛，LLM 仅对候选评分） |
| `research` | 单个 redalert event（含 evidence + 外链列表） | `BriefPackage` 草稿 | 红警触发时 | smart |
| `brief-packager` | `BriefPackage` 草稿 | 符合 miraclefarms 前 matter 的最终 package | research 完成后 | cheap |

每个 skill 的 `SKILL.md` ≤ 150 行。skill 内可带 bash/python 辅助脚本（读写 `data/`）。

---

## 7. 运行与调度

### 7.1 macmini 常驻

**launchd 拉起的 webhook 服务**：
- `scripts/launchd/xtrend-webhook.plist`
- 监听 `127.0.0.1:3721`，cloudflare tunnel 把它暴露为公网 https
- 只负责接收飞书事件 → 解析意图 → 写 `tasks` 表，不在 webhook 内跑 LLM（避免请求超时）

**crontab**：

```cron
# 每 2 小时增量采集 + 分类 + 红警检测（含自动深研链路）
0 */2 * * * cd /Users/lychee/mycode/xtrend && uv run xtrend tick
# 每日 08:00 日报
0 8 * * *   cd /Users/lychee/mycode/xtrend && uv run xtrend daily-brief
# 每 10 分钟消费飞书下发的临时任务
*/10 * * * * cd /Users/lychee/mycode/xtrend && uv run xtrend drain-tasks
```

### 7.2 `xtrend tick` 的流水线

```
harvest → dedup → classify → detect-redalert →
    (if 有红警) research → brief-packager → feishu-notify
```

每一步是独立子命令，可单独执行（便于 debug 与重放）。

### 7.3 飞书入站指令 DSL

webhook 收到消息 → `parse_intent`（LLM cheap）→ 结构化 intent 写入 `tasks`：

| intent | 效果 |
|---|---|
| `add_person` | `INSERT INTO people`，记 `added_by=feishu:uid` |
| `add_watchword` | 追加到 `config/runtime.yaml` 的 `hot_words` |
| `adhoc_research` | 插 `tasks(kind='ad_hoc', payload={query})` |
| `status` | 查询 SQL 反馈 |
| `config_update` | 修改 `config/*.yaml`（走 §9 低风险自改护栏） |
| `skill_update` | 修改 `.claude/skills/`（走 §9 低风险自改护栏） |

解析失败兜底：回"没听懂，命令样例如下..."。

---

## 8. 错误处理

| 层级 | 失败模式 | 策略 |
|---|---|---|
| X adapter | 429 / 网络抖动 | 指数退避 3 次 → 换 adapter → 都失败则记 task error + 飞书 ops 告警 |
| LLM adapter | token / 429 / 超时 | 降级 provider → 降级 model_hint → 放弃并记录 |
| Skill | Claude 超时 / 输出 schema 不合法 | JSON schema 校验，失败重跑 1 次，再失败 `tasks.status=failed`，**不吞错** |
| 预算 | 80% 告警 / 100% 硬停 LLM | `budget.guard` 每次调用前查 ledger |
| Webhook | 签名校验失败 / 格式错 | 400 返回，日志打点，**不回写任何表** |

全局兜底：未捕获异常 → `logs/xtrend.log` + 飞书 ops 频道。

---

## 9. 自主迭代机制（Option 3 关键）

### 9.0 触发场景

"AI 自改代码"**不是**系统定时自反思（MVP 期不上，避免失控）。触发源仅两类：
- **你在 Claude Code 会话里显式要求**（"帮我把 research skill 改成同时看 GitHub trending"）
- **你通过飞书下发的 meta 指令**（"调整红警阈值 R3 改为 20k likes"）→ 飞书解析为 intent `config_update` / `skill_update`

这两类触发都走下面的"分级 + 护栏"流程。

### 9.1 改动分级

**低风险（AI 可直接自改）**：
- `config/*.yaml`
- `.claude/skills/**`
- 新增 adapter 实现（不改 Protocol）

**高风险（必须人工 review）**：
- `src/xtrend/core/`
- `src/xtrend/adapters/` 的 Protocol 签名
- `scripts/launchd/*.plist`

### 9.2 机制

- 低风险改动：AI 在本地切 `auto/YYYY-MM-DD-HH-MM` 分支提交 → 本地跑 `pytest` + `xtrend tick --dry-run`（mock adapter）→ 全绿则本地 `git merge --ff-only` 回 main → 飞书通知（附 diff 链接 / 摘要）。不 push 远端（本地仓是权威副本，远端仅作备份，手动 push）
- 高风险改动：AI 不得直接改 `src/xtrend/core/` 或 Protocol 签名；改动意图写到 `proposals/YYYY-MM-DD-xxx.md`（含问题、提案 diff、影响面），飞书通知你人工 review + merge

### 9.3 审计

每次自动合入前追加一行到 `logs/self-evolve.md`：时间 / 改了什么 / 原因 / commit hash。

---

## 10. 测试策略

**单测**：
- `core/dedup`
- `core/budget`（阈值、ledger 写入）
- `adapters/llm` Router（含降级逻辑）
- 飞书意图解析器（用 recorded LLM responses）

**集成测**：
- 端到端 `tick`：`MockXSource` 喂固定 jsonl + `MockLLM` 返回预录 JSON → 断言 `events` / `redalerts` 表状态
- 红警 → research → package 全链路，用 mock

**不测**：
- 真实 X API / 真实 LLM / 真实飞书 webhook → 靠手动 smoke test

**CI**：GitHub Actions 跑单测 + 集成测，目标 <2 分钟。

---

## 11. 预算假设（月度）

| 项 | 估算 |
|---|---|
| X 数据（apify tweet-scraper） | $3-5（约 15k 推文） |
| LLM smart（Claude Sonnet，仅红警深研） | ~$3（每月约 30-50 次深研 × ~500 tokens 输出 + 上下文） |
| LLM cheap（OpenRouter gemini-flash 等，分类/解析/摘要） | ~$1-2 |
| cloudflare tunnel | $0 |
| **合计** | **$7-10** |

**缓冲**：预算接近 $8 时 cheap 降级到 MiniMax plan（若有）；超 $10 `BudgetExceeded` 硬停 LLM 链路，X 抓取照常（不产研判）。

---

## 12. 风险与未决

| 风险 | 缓解 |
|---|---|
| Apify 免费额度耗尽 | Nitter RSS 兜底；预算 ledger 提前告警 |
| X 推文抓取被限流 | 错峰、批量化、换实例 |
| LLM 产出劣化导致误报红警 | 规则先过 R1-R3 硬筛，LLM 只做打分；红警频率监控，异常飞 ops |
| AI 自改代码把系统搞坏 | 高风险区禁改；改前必过 pytest + dry-run；git 可 revert |
| 飞书 webhook 公网暴露安全 | 飞书签名校验 + cloudflare tunnel 访问控制 |

**未决**（进入实施后再定）：
- `topic_key` 归一化算法（embedding 聚类 vs 简单关键词 hash）→ 先用 hash，不够再上 embedding
- skill 失败时 Claude Code 子进程的超时上限 → 先定 120s
- 红警"病毒级"阈值 10k likes 是否合适 → 前两周观察再调
