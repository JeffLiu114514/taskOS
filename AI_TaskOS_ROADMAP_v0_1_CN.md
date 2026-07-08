---
title: AI TaskOS Roadmap
version: 0.1.0
status: implementation-roadmap-draft
language: zh-CN
primary_audience: coding agents, implementation agents, project maintainers
created_at: 2026-07-07
related_design_book: AI_TaskOS_IMPLEMENTATION_PLAN_v0_3_CN.md
---

# AI TaskOS Roadmap：从 MVP 到 v1.0 的可执行实施路线图

> 本文不是 Design Book。Design Book 负责解释产品愿景、架构原则、实体语义和长期方向；本文负责告诉实现 Agent：每个版本到底要做什么、怎么做、交付什么、怎样验收。  
> 除非用户另行确认，后续实施应把 `AI_TaskOS_IMPLEMENTATION_PLAN_v0_3_CN.md` 视为设计规范，把本文视为执行路线图。

---

## 0. 如何使用本文

### 0.1 版本阶段

本文将项目拆成五个阶段：

| 阶段 | 定位 | 主要目标 |
|---|---|---|
| MVP | Developer dogfood vertical slice | 做出最小闭环，验证核心数据流、UI 和日程安排体验 |
| v0.1 | Single-device local alpha | 单设备本地可长期使用，接入 Gmail 与 Google Calendar |
| v0.2 | LAN Personal Hub beta | Personal Hub 局域网多设备访问，加入 Outlook、Slack、规则、通知配置 |
| v1.0 | Stable personal release | 稳定个人版，安全、备份、远程访问可选、插件框架、测试与文档完整 |
| Future | Post-v1 expansion | 公网/BYO server、更多来源、MCP、移动原生、多主同步、Rust/Go 下沉 |

### 0.2 Agent 工作方式

实现 Agent 应按以下顺序工作：

1. 先完成当前版本的 `Release Gate`。
2. 再按 `Epic` 顺序实现 ticket。
3. 每个 ticket 必须满足 acceptance criteria 才能标记完成。
4. 不允许跳过 schema、migration、测试和日志。
5. 涉及自动化行为、外部 API、模型调用、日历发布的功能，必须默认保守，不得静默执行现实世界动作。
6. 所有用户可见文字必须走 i18n key，不得写死中文或英文。
7. 所有易混淆设置必须在 help tooltip registry 中有说明。

### 0.3 Agent 角色约定

本文中的 owner agent 是职责标签，不代表一定要由不同模型执行。

| Agent | 主要职责 |
|---|---|
| `architect-agent` | repo 结构、跨模块接口、版本边界、技术决策 |
| `core-agent` | Core API、数据库、认证、settings、logs、domain service |
| `frontend-agent` | React UI、Calendar、Inbox、Control Center、drawer/overlay、i18n |
| `connector-agent` | Gmail、Google Calendar、Outlook、Slack、source polling、OAuth |
| `ai-agent` | ModelRouter、prompt/schema、WorkItemDraft extraction、Rule Compiler |
| `scheduler-agent` | schedule_one_task、schedule options、OR-Tools 或 greedy scheduler |
| `security-agent` | secrets、credential store、redaction、auth、device pairing、LAN security |
| `qa-agent` | unit/e2e/integration tests、fixtures、release gate、debug bundle |
| `docs-agent` | user manual book、agent-readable index、settings help tooltips |

### 0.4 技术栈基线

除非某个 ticket 另行说明，使用以下技术栈：

```text
Frontend:
  React + TypeScript + Vite
  TanStack Query
  Zustand or Jotai
  FullCalendar or Schedule-X
  shadcn-style local components

Desktop:
  Tauri 2 preferred
  MVP 可先用 browser + local dev server，v0.1 必须完成 Tauri shell
  Desktop shell 必须保持 macOS / Windows / Linux 三大 OS 兼容

Core:
  Python FastAPI for MVP/v0.1
  Pydantic for schemas
  SQLAlchemy or SQLModel
  Alembic migrations
  SQLite for MVP
  SQLCipher optional in v0.1, required before v1.0

Scheduler:
  MVP: deterministic greedy scheduler
  v0.1+: OR-Tools optional; 只有三大 OS 安装/测试/打包路径验证后才能进入 required path

Model Runtime:
  MVP: mock model + optional Ollama adapter
  v0.1: Ollama adapter + OpenAI-compatible endpoint adapter
  v0.2+: model routing presets and fallback thresholds

Testing:
  pytest for backend
  Vitest for frontend units
  Playwright for UI smoke/e2e
  Ruff + mypy for Python
  ESLint + TypeScript strict mode for frontend

Packaging:
  pnpm workspace
  pnpm scripts are canonical across macOS / Windows / Linux
  Makefile/justfile only as convenience wrappers; Windows setup must not depend on POSIX make
  uv owns Python dependency resolution and lockfile
  Tauri package configs must cover macOS / Windows / Linux bundle targets
```

### 0.4.1 三大 OS 兼容性要求

任何进入 required path 的 stack 都必须满足：

```text
[ ] macOS / Windows / Linux installation documented
[ ] macOS / Windows / Linux validation command documented
[ ] native wheels/build artifacts produced on the target OS/arch, not copied from another OS
[ ] secrets use OS credential store, never memory outside tests
[ ] path handling covers spaces, separators, app-data dirs, temp dirs, and long Windows paths
[ ] localhost/LAN behavior covers port conflict, firewall prompt, IPv4/IPv6, and CORS/TLS policy
[ ] UI automation / notifications / tray / file watcher features declare per-OS permission and fallback behavior
```

High-risk stacks that must get an explicit compatibility matrix before becoming required:

```text
Tauri packaging, bundled Python core/.venv, SQLCipher, OR-Tools, Ollama/vLLM/SGLang,
desktop notifications, LAN discovery/pairing, export/import file pickers,
debug bundle redaction, platform-specific connectors or automation.
```

### 0.5 Monorepo 目标结构

实现 Agent 应将 repo 收敛到如下结构。MVP 可以先创建空壳，但路径和命名应提前稳定。

```text
ai-taskos/
  apps/
    web/                         # React UI
    desktop/                     # Tauri shell
  services/
    core/                        # FastAPI core service
      app/
        api/
        domain/
        db/
        connectors/
        ai/
        scheduler/
        settings/
        logs/
        i18n/
        manual/
      tests/
      alembic/
  packages/
    shared-schemas/              # JSON Schema / generated TS types
    ui/                          # optional shared UI components
  docs/
    design-book/                 # existing design docs
    roadmap/                     # this roadmap
    manual-book/                 # agent-readable user manual source
  fixtures/
    source-events/
    canonical-inputs/
    work-item-drafts/
    calendars/
  scripts/
  Makefile
  pnpm-workspace.yaml
  README.md
```

---

## 1. 当前 MVP 应该是什么样子

### 1.1 MVP 的一句话定义

MVP 是一个**单设备、本地运行、可手动导入消息并生成任务/事件草稿、经过 Inbox 确认后显示在 Calendar、并能为 task 生成日程安排候选的最小闭环产品**。

它不是最终可商业化版本，也不是完整个人版。MVP 的目标是验证：

```text
CanonicalInput → WorkItemDraft → Human Review → ConfirmedWorkItem → Calendar → ScheduleBlock
```

这条链路在真实 UI 中是否顺畅。

### 1.2 MVP 用户看到的产品

用户打开 TaskOS 后看到一个本地桌面应用，默认进入 Calendar 页面。

Calendar 页面像一个简化版 Google Calendar：

- 事件显示在具体时间格子里。
- task 显示在 deadline 当天的 task lane 中。
- 没有 deadline 的 task 显示在左侧 Unscheduled / Backlog rail。
- 点击任意 item 打开右侧详情 drawer。
- task drawer 中有 `Schedule` 按钮，可以让系统找一个合适时间块。
- 安排后的 task 在日历上显示为 `ScheduleBlock`，但 task 本体仍然是 task。

MVP 中，用户可以通过一个 `Manual Capture` 输入框粘贴一段消息，例如：

```text
请周五前把 A 客户报价方案发我，预计需要两小时。
```

系统会把它变成 `CanonicalInput`，调用 mock model 或本地 Ollama 模型生成 `WorkItemDraft`，放进 Inbox。

用户在 Inbox 中看到：

- AI 推断的 task/event 类型。
- 标题。
- deadline。
- estimated duration。
- priority draft。
- 原始文本。
- evidence snippet。
- 字段置信度。

用户可以修改任意字段，然后选择：

- Confirm as Task
- Confirm as Event
- Confirm & Schedule
- Ignore

确认后，task/event 出现在 Calendar 上。

### 1.3 MVP 平台形态

MVP 只要求单设备：

```text
Tauri desktop or local browser
  ↓
localhost FastAPI Core
  ↓
SQLite local DB
```

MVP 不要求：

- 局域网访问。
- 手机端访问。
- Tailscale。
- Cloudflare Tunnel。
- 公网 IP。
- Google/Gmail 生产 OAuth。
- Slack/Outlook。

MVP 可以包含 Google Calendar/Gmail 的 mock fixtures，但不把它们作为 release gate。

### 1.4 MVP 数据能力

MVP 必须真实落库以下实体：

- `CanonicalInput`
- `WorkItemDraft`
- `ConfirmedWorkItem`
- `ScheduleBlock`
- `Setting`
- `LogEvent`
- `ManualBookEntry`

MVP 不允许只把状态存在前端内存里。

### 1.5 MVP AI 能力

MVP 不需要强模型。必须实现 model abstraction，但默认可以是：

```text
mock_structured_extractor
```

同时提供 optional Ollama adapter：

```text
ollama/qwen3.5:4b or user-configured model
```

MVP 的 AI 目标不是追求最高准确率，而是确保 pipeline 可以替换模型：

```text
input text
  ↓
model job
  ↓
schema-valid WorkItemDraft JSON
  ↓
validation
  ↓
Inbox
```

### 1.6 MVP Scheduler 能力

MVP scheduler 可以是简单 greedy，不要求 CP-SAT：

```text
输入：task duration, deadline, working hours, existing events, locked blocks
输出：1-3 个 ScheduleOption
```

必须满足：

- 不和 existing event 冲突。
- 不安排到工作时间之外。
- 尽量安排在 deadline 前。
- 输出 reason codes。
- 用户确认后创建 `ScheduleBlock`。

### 1.7 MVP UI 页面

MVP 最少页面：

```text
/calendar
/inbox
/preference-chat
/control-center
```

小图标 drawer：

```text
/settings drawer
/logs drawer
```

MVP 中 Control Center 可以先是 shell，但必须有：

- Sources tab：Manual Source enabled，其他 source disabled placeholder。
- Rules tab：空规则库 + future placeholder。
- Models tab：Mock model / Ollama endpoint settings。

### 1.8 MVP 默认自动化行为

MVP 默认：

| 行为 | 默认值 |
|---|---:|
| Auto generate draft from manual capture | on |
| Auto create confirmed task/event | off |
| Require confirmation before task/event | on |
| Require confirmation before hard constraints | on |
| Auto schedule confirmed task | off |
| Ask before creating ScheduleBlock | on |
| Auto publish to external calendar | off，不实现 |
| Preference Chat rule auto active before confirm | off |
| Preference Chat rule active after confirm | on |

### 1.9 MVP 可交付物

MVP 完成时，应该能交付：

1. 一个可运行的本地应用。
2. 一个本地 SQLite 数据库。
3. 一个 Calendar UI。
4. 一个 Inbox UI。
5. 一个 Manual Capture → Draft → Confirm → Calendar 的完整 demo。
6. 一个 `Schedule` 按钮，可以把 task 安排成 calendar block。
7. Settings drawer 中能切换至少 5 个自动化设置。
8. Logs drawer 中能看到 pipeline 事件。
9. 中英文 UI key 基础设施。
10. User Manual Book skeleton 与 index。
11. README 中有从零运行说明。

---

## 2. 全局 Release Gate

### 2.1 每个版本必须满足的通用 gate

每个版本 release 前必须满足：

```text
[ ] make dev 或 pnpm dev + core dev 可以启动
[ ] backend unit tests pass
[ ] frontend typecheck pass
[ ] frontend unit tests pass
[ ] 至少一个 Playwright smoke test pass
[ ] DB migration 从空库可运行
[ ] seed fixtures 可加载
[ ] logs 不泄露 token/API key/raw secret
[ ] settings 中所有复杂项有 tooltip
[ ] zh-CN 和 en-US 两套基础文案存在
[ ] manual book index 可被程序读取
[ ] README 更新
[ ] 新增或变更的 native/package/runtime 依赖有 macOS、Windows、Linux 三大 OS 的安装与验证说明
```

### 2.2 任何版本都不得破坏的不变量

```text
[ ] Source connector 不得直接创建 ConfirmedWorkItem
[ ] AI 不得直接创建 hard constraint
[ ] AI 不得直接发布外部 calendar event
[ ] Task 被安排后仍然是 Task，不转换成 Event
[ ] 每个 WorkItemDraft 必须有 traceability
[ ] 每个 ConfirmedWorkItem 必须有 source provenance
[ ] 用户可见说明走 i18n
[ ] 自动行为有 setting toggle
```

---

# 3. MVP Roadmap：Developer Dogfood Vertical Slice

## 3.1 MVP 范围

### In scope

- 单设备本地运行。
- Monorepo 基础结构。
- FastAPI Core。
- SQLite DB。
- React Calendar UI。
- Manual Capture Source。
- CanonicalInput normalize。
- WorkItemDraft generation with mock model and optional Ollama.
- Inbox review。
- ConfirmedWorkItem。
- Task/Event/ScheduleBlock Calendar rendering。
- Basic greedy schedule_one_task。
- Settings drawer。
- Logs drawer。
- Control Center shell。
- Preference Chat shell。
- i18n foundation。
- Tooltip registry foundation。
- Agent-readable manual book skeleton。

### Out of scope

- Gmail production OAuth。
- Google Calendar production sync。
- Outlook。
- Slack。
- LAN Personal Hub。
- Tailscale/Cloudflare。
- Webhook。
- External calendar publish。
- SQLCipher mandatory encryption。
- CP-SAT full optimizer。
- NotificationRule advanced UI。
- Rule compiler production quality。

## 3.2 MVP Epics

### MVP-E0：Repo 与开发环境

#### MVP-E0-T001：创建 monorepo 基础结构

Owner: `architect-agent`

Purpose: 建立统一代码库，确保后续 frontend/core/shared schemas 可并行开发。

Implementation steps:

1. 创建顶层目录结构：`apps/web`, `apps/desktop`, `services/core`, `packages/shared-schemas`, `docs`, `fixtures`, `scripts`。
2. 初始化 `pnpm-workspace.yaml`。
3. 在 `apps/web` 初始化 Vite React TypeScript。
4. 在 `services/core` 初始化 Python package。
5. 添加顶层 `Makefile` 或 `justfile`。
6. 添加 `.editorconfig`, `.gitignore`, `.env.example`。
7. 添加 README，说明 dev commands。

Files:

```text
pnpm-workspace.yaml
Makefile
README.md
apps/web/package.json
services/core/pyproject.toml
.env.example
```

Acceptance criteria:

```text
[ ] pnpm install 成功
[ ] make dev-web 可以启动 web dev server
[ ] make dev-core 可以启动 core service
[ ] README 中包含最小启动步骤
```

Tests:

```text
pnpm --filter web typecheck
cd services/core && pytest
```

---

#### MVP-E0-T002：建立 shared schema 工作流

Owner: `architect-agent`

Purpose: 确保前后端使用同一套实体定义，避免 UI 与 API schema 漂移。

Implementation steps:

1. 在 `packages/shared-schemas/schemas` 添加 JSON Schema 文件。
2. MVP 必须包含：
   - `CanonicalInput.schema.json`
   - `WorkItemDraft.schema.json`
   - `ConfirmedWorkItem.schema.json`
   - `ScheduleBlock.schema.json`
   - `Setting.schema.json`
   - `LogEvent.schema.json`
3. 添加脚本从 JSON Schema 生成 TypeScript types。
4. 后端 Pydantic model 与 JSON Schema 字段保持一致。
5. 添加 schema validation test。

Files:

```text
packages/shared-schemas/schemas/*.schema.json
packages/shared-schemas/src/generated.ts
scripts/generate-types.ts
services/core/app/domain/schemas.py
```

Acceptance criteria:

```text
[ ] schemas 可被 ajv 或等效工具 validate
[ ] TypeScript generated types 可被 web app import
[ ] 后端 Pydantic model 字段与 schema 对齐
```

---

### MVP-E1：Core Service 与数据库

#### MVP-E1-T001：FastAPI Core skeleton

Owner: `core-agent`

Purpose: 提供本地 API，作为 UI、pipeline、scheduler、settings、logs 的统一入口。

Implementation steps:

1. 创建 FastAPI app。
2. 添加 `/health` endpoint。
3. 添加 `/version` endpoint。
4. 添加 CORS，仅允许 localhost dev origins。
5. 添加 request id middleware。
6. 添加 structured error response。

Files:

```text
services/core/app/main.py
services/core/app/api/health.py
services/core/app/api/version.py
services/core/app/core/config.py
services/core/app/core/errors.py
```

Acceptance criteria:

```text
[ ] GET /health 返回 {status: "ok"}
[ ] GET /version 返回 app version
[ ] API error 有稳定格式
```

---

#### MVP-E1-T002：SQLite DB 与 migration

Owner: `core-agent`

Purpose: 建立真实持久化，MVP 不允许只用内存状态。

Implementation steps:

1. 配置 SQLite database path：默认 `~/.taskos/taskos.sqlite`，dev 可用 `.local/taskos.dev.sqlite`。
2. 初始化 SQLAlchemy/SQLModel。
3. 初始化 Alembic。
4. 创建 MVP tables：
   - `canonical_inputs`
   - `work_item_drafts`
   - `confirmed_work_items`
   - `schedule_blocks`
   - `settings`
   - `log_events`
   - `manual_book_entries`
5. 添加 migration test：空库 migrate 到 head。

Files:

```text
services/core/app/db/session.py
services/core/app/db/models.py
services/core/alembic/*
services/core/tests/test_migrations.py
```

Acceptance criteria:

```text
[ ] alembic upgrade head 成功
[ ] 数据库表存在
[ ] pytest migration test pass
```

---

#### MVP-E1-T003：Settings service

Owner: `core-agent`

Purpose: 自动化行为必须可配置，MVP 至少支持核心 toggle。

Implementation steps:

1. 实现 `Setting` model：`key`, `value_json`, `updated_at`。
2. 实现 default settings registry。
3. 实现 API：
   - `GET /settings`
   - `GET /settings/{key}`
   - `PATCH /settings/{key}`
4. MVP default settings：
   - `automation.auto_generate_drafts`
   - `automation.require_confirmation_before_work_item`
   - `automation.require_confirmation_before_hard_constraints`
   - `automation.auto_schedule_confirmed_tasks`
   - `automation.ask_before_schedule_block`
   - `language.ui_language`
   - `language.agent_output_language`
   - `models.active_preset`
5. 添加 validation：未知 key 不能随意写入，除非 dev mode。

Files:

```text
services/core/app/settings/defaults.py
services/core/app/settings/service.py
services/core/app/api/settings.py
```

Acceptance criteria:

```text
[ ] GET /settings 返回 default values
[ ] PATCH 已知 setting 后持久化
[ ] invalid key 返回 400
```

---

#### MVP-E1-T004：Log service

Owner: `core-agent`

Purpose: 所有 pipeline 事件都进入 logs，方便 debug。

Implementation steps:

1. 实现 `LogEvent` model。
2. 实现 log event writer。
3. 实现 API：
   - `GET /logs`
   - `GET /logs/{log_id}`
   - `POST /logs/dev-test` 仅 dev mode 可用
4. 日志字段：
   - timestamp
   - severity
   - stage
   - message
   - related IDs
   - details_json
5. 添加 redaction utility，确保 token/secret 不写入 details。

Files:

```text
services/core/app/logs/service.py
services/core/app/logs/redaction.py
services/core/app/api/logs.py
```

Acceptance criteria:

```text
[ ] pipeline 关键事件会写 log
[ ] logs API 支持 severity/stage 过滤
[ ] 包含 token/password/secret 的 details 被 redacted
```

---

### MVP-E2：Domain Entities 与 API

#### MVP-E2-T001：CanonicalInput API

Owner: `core-agent`

Purpose: 所有来源输入必须标准化为 CanonicalInput。

Implementation steps:

1. 实现 `CanonicalInput` Pydantic model。
2. 实现 DB model 与 CRUD。
3. 实现 API：
   - `POST /inputs/manual`
   - `GET /inputs`
   - `GET /inputs/{input_id}`
4. `POST /inputs/manual` 接收：
   - raw_text
   - source_label optional
   - occurred_at optional
   - language optional
5. Manual input 生成：
   - source.provider = `manual`
   - source.capture_mode = `manual`
   - visibility.text_fidelity = `full_text`
   - traceability.deep_link = null
   - traceability.traceability_level = `text_only`
6. 创建 input 后写 log。

Files:

```text
services/core/app/domain/canonical_input.py
services/core/app/api/inputs.py
services/core/app/connectors/manual.py
```

Acceptance criteria:

```text
[ ] 用户可通过 API 创建 manual CanonicalInput
[ ] 结果落库
[ ] logs 中记录 canonical_input_created
```

---

#### MVP-E2-T002：WorkItemDraft API

Owner: `core-agent`

Purpose: Inbox 消费 WorkItemDraft，用户确认前不能进入正式 task/event。

Implementation steps:

1. 实现 `WorkItemDraft` model。
2. 实现 API：
   - `GET /drafts`
   - `GET /drafts/{draft_id}`
   - `PATCH /drafts/{draft_id}`
   - `POST /drafts/{draft_id}/confirm`
   - `POST /drafts/{draft_id}/ignore`
3. `confirm` payload 支持用户覆盖字段。
4. confirm 后创建 `ConfirmedWorkItem`。
5. draft status 改为 `confirmed`。
6. 写 user edit diff。
7. 写 log。

Files:

```text
services/core/app/domain/work_item_draft.py
services/core/app/api/drafts.py
```

Acceptance criteria:

```text
[ ] draft 可查询
[ ] draft 可编辑
[ ] confirm 后创建 ConfirmedWorkItem
[ ] ignored draft 不出现在 pending list
```

---

#### MVP-E2-T003：ConfirmedWorkItem API

Owner: `core-agent`

Purpose: 管理正式 Task/Event。

Implementation steps:

1. 实现 `ConfirmedWorkItem` model。
2. 支持 kind：`task`, `event`。
3. 支持 status：`backlog`, `ready`, `scheduled`, `in_progress`, `completed`, `cancelled`。
4. 实现 API：
   - `GET /work-items`
   - `POST /work-items`
   - `GET /work-items/{id}`
   - `PATCH /work-items/{id}`
   - `POST /work-items/{id}/complete`
   - `POST /work-items/{id}/cancel`
5. `POST /work-items` 用于手动创建正式 task/event。
6. 每个 item 必须有 provenance，手动创建时 provenance.source = `manual_create`。

Files:

```text
services/core/app/domain/work_item.py
services/core/app/api/work_items.py
```

Acceptance criteria:

```text
[ ] 可创建 task
[ ] 可创建 event
[ ] task 可完成
[ ] event 可编辑 start/end
[ ] 缺 provenance 创建失败或自动补 manual provenance
```

---

#### MVP-E2-T004：ScheduleBlock API

Owner: `scheduler-agent`

Purpose: task 安排到日历上时创建 ScheduleBlock，不改变 task 类型。

Implementation steps:

1. 实现 `ScheduleBlock` model。
2. 实现 API：
   - `GET /schedule-blocks`
   - `POST /work-items/{id}/schedule-options`
   - `POST /work-items/{id}/schedule`
   - `POST /schedule-blocks/{id}/unschedule`
   - `PATCH /schedule-blocks/{id}`
3. `schedule-options` 返回 1-3 个候选时间。
4. `schedule` 接受用户选择 option，创建 block。
5. ScheduleBlock 必须引用 parent task。

Files:

```text
services/core/app/domain/schedule_block.py
services/core/app/api/schedule.py
services/core/app/scheduler/greedy.py
```

Acceptance criteria:

```text
[ ] 对 task 调用 schedule-options 返回候选
[ ] 对 event 调用 schedule-options 返回 400
[ ] schedule 后 Calendar API 可看到 ScheduleBlock
[ ] task kind 不改变
```

---

### MVP-E3：AI Pipeline 最小闭环

#### MVP-E3-T001：ModelRouter interface

Owner: `ai-agent`

Purpose: MVP 可以用 mock model，但架构必须能替换为 Ollama 或其他模型。

Implementation steps:

1. 定义 `ModelJob`：
   - job_type
   - input_text
   - schema_name
   - language_hint
   - risk_level
2. 定义 `ModelResult`：
   - raw_output
   - parsed_json
   - confidence
   - model_id
   - latency_ms
3. 实现 providers：
   - `mock_structured`
   - `ollama_optional`
4. 实现 settings-driven routing：MVP 只读 `models.active_preset`。
5. 所有 model call 写 log。

Files:

```text
services/core/app/ai/model_router.py
services/core/app/ai/providers/mock.py
services/core/app/ai/providers/ollama.py
services/core/app/ai/jobs.py
```

Acceptance criteria:

```text
[ ] mock provider 可生成 schema-valid draft
[ ] Ollama endpoint 未配置时系统不崩溃
[ ] model call latency 写入 logs
```

---

#### MVP-E3-T002：WorkItemDraft extraction job

Owner: `ai-agent`

Purpose: 从 CanonicalInput 生成 WorkItemDraft。

Implementation steps:

1. 实现 `POST /inputs/{input_id}/analyze`。
2. pipeline：
   - load CanonicalInput
   - create ModelJob
   - call ModelRouter
   - validate WorkItemDraft schema
   - persist draft
   - log stages
3. Mock extraction 规则：
   - 如果文本包含“开会/meeting/meet/call”并包含时间，输出 event draft。
   - 如果文本包含“前/截止/due/by/please/请”，输出 task draft。
   - 否则输出 fyi/unknown draft 或 no draft，取决于 setting。
4. 对相对日期，MVP 可以只支持简单规则：今天、明天、周五、Friday。
5. 每个 draft 必须包含 evidence 中的 raw quote。

Files:

```text
services/core/app/ai/extract_work_item.py
services/core/app/api/analyze.py
services/core/app/ai/prompts/work_item_extraction.md
```

Acceptance criteria:

```text
[ ] 手动输入一段任务消息后可生成 pending draft
[ ] draft 有 traceability
[ ] draft 有 evidence quote
[ ] schema validation failure 会写 log 并返回可读错误
```

---

#### MVP-E3-T003：Preference Chat shell 与 RuleDraft mock

Owner: `ai-agent`

Purpose: MVP 不需要完整 rule compiler，但需要页面和数据流骨架。

Implementation steps:

1. 实现 `POST /preference-chat/messages`。
2. 保存 user message。
3. Mock compiler 支持三类规则：
   - 包含“上午/9/11/精力/deep work” → `energy_window`
   - 包含“优先级/priority” → `project_priority_delta`
   - 包含“不要/不排” → `unavailable_window`
4. 生成 `ConstraintRuleDraft`，默认 inactive。
5. 实现 `POST /rules/{rule_id}/confirm`，confirm 后 active。

Files:

```text
services/core/app/domain/rules.py
services/core/app/api/preference_chat.py
services/core/app/api/rules.py
services/core/app/ai/rule_compiler_mock.py
```

Acceptance criteria:

```text
[ ] Preference Chat 可以发送消息
[ ] 系统生成 rule draft
[ ] confirm 前 rule 不 active
[ ] confirm 后 rule active
```

---

### MVP-E4：Frontend 基础 UI

#### MVP-E4-T001：App shell 与 routing

Owner: `frontend-agent`

Purpose: 建立主导航和页面框架。

Implementation steps:

1. 创建 routes：
   - `/calendar`
   - `/inbox`
   - `/preference-chat`
   - `/control-center`
2. 默认重定向到 `/calendar`。
3. 顶部或侧边导航包含四个主入口。
4. 右上角 icons：settings、logs。
5. 实现 API client。
6. 实现 loading/error empty states。

Files:

```text
apps/web/src/App.tsx
apps/web/src/routes/*
apps/web/src/api/client.ts
apps/web/src/components/AppShell.tsx
```

Acceptance criteria:

```text
[ ] 四个页面可切换
[ ] settings/logs drawer 可打开关闭
[ ] API 错误有统一 toast 或 inline error
```

---

#### MVP-E4-T002：Calendar UI MVP

Owner: `frontend-agent`

Purpose: Calendar 是主页面，必须展示 task/event/schedule block。

Implementation steps:

1. 选择 FullCalendar 或 Schedule-X。
2. 实现 week view。
3. 查询 `/work-items` 与 `/schedule-blocks`。
4. EventWorkItem 渲染为 time block。
5. TaskWorkItem 渲染为 deadline day task lane。
6. 无 deadline task 渲染到 left unscheduled rail。
7. ScheduleBlock 渲染为 time block，并关联 parent task。
8. 点击 item 打开 detail drawer。

Files:

```text
apps/web/src/routes/CalendarPage.tsx
apps/web/src/components/calendar/CalendarGrid.tsx
apps/web/src/components/calendar/TaskLane.tsx
apps/web/src/components/calendar/UnscheduledRail.tsx
apps/web/src/components/work-item/WorkItemDrawer.tsx
```

Acceptance criteria:

```text
[ ] task 出现在 deadline 当天 task lane
[ ] event 出现在 start/end 时间格
[ ] scheduled task block 出现在时间格
[ ] 无 deadline task 出现在 unscheduled rail
[ ] 点击任意 item 打开 drawer
```

---

#### MVP-E4-T003：WorkItem detail drawer

Owner: `frontend-agent`

Purpose: 所有 calendar item 点击后显示简洁详情。

Implementation steps:

1. Drawer 顶部显示 type badge、title、project、priority、deadline/time。
2. 分区显示：When、Plan、Source、Constraints、History。
3. 默认展开 When、Plan、Source。
4. Task 显示 `Schedule` button。
5. Scheduled block 显示 `Unschedule` 与 `Open parent task`。
6. Event 显示 locked indicator。
7. Source section 显示 raw text snapshot 与 deep link，如果无 link 显示 traceability level。

Files:

```text
apps/web/src/components/work-item/WorkItemDrawer.tsx
apps/web/src/components/work-item/SourcePanel.tsx
apps/web/src/components/work-item/ConstraintPanel.tsx
```

Acceptance criteria:

```text
[ ] task/event/scheduled block drawer 内容不同但风格统一
[ ] raw source text 可见
[ ] missing hyperlink 时 UI 不崩溃
[ ] 点击 Schedule 会请求 schedule-options
```

---

#### MVP-E4-T004：Inbox UI MVP

Owner: `frontend-agent`

Purpose: 用户确认 WorkItemDraft 的核心界面。

Implementation steps:

1. Draft list 查询 `/drafts?status=pending`。
2. Draft editor 显示字段：kind、title、deadline/start/end、duration、priority、constraints、dependencies。
3. Source/Evidence panel 显示 raw text、source label、evidence snippets、confidence。
4. 用户可编辑字段。
5. Buttons：Confirm as Task、Confirm as Event、Confirm & Schedule、Ignore。
6. Confirm 后跳转或刷新 Calendar。

Files:

```text
apps/web/src/routes/InboxPage.tsx
apps/web/src/components/inbox/DraftList.tsx
apps/web/src/components/inbox/DraftEditor.tsx
apps/web/src/components/inbox/EvidencePanel.tsx
```

Acceptance criteria:

```text
[ ] pending draft 可见
[ ] 用户可修改字段
[ ] Confirm as Task 创建 task
[ ] Confirm as Event 创建 event
[ ] Ignore 后 draft 消失
```

---

#### MVP-E4-T005：Manual Capture UI

Owner: `frontend-agent`

Purpose: MVP 的唯一真实来源是手动输入。

Implementation steps:

1. 在 Calendar 或 Inbox 顶部添加 `Capture` button。
2. 打开 modal 输入 raw text、source label optional。
3. Submit 调用 `/inputs/manual`。
4. 如果 `automation.auto_generate_drafts = true`，随后调用 `/inputs/{id}/analyze`。
5. 成功后跳转 Inbox 或显示 toast。

Files:

```text
apps/web/src/components/capture/ManualCaptureModal.tsx
```

Acceptance criteria:

```text
[ ] 粘贴消息后生成 CanonicalInput
[ ] auto_generate_drafts on 时自动生成 Draft
[ ] 用户能进入 Inbox 审阅
```

---

#### MVP-E4-T006：Settings drawer MVP

Owner: `frontend-agent`

Purpose: 自动行为必须可配置。

Implementation steps:

1. 实现 settings drawer。
2. 分组：General、Automation、Models。
3. 读取 `/settings`。
4. 修改 setting 后调用 PATCH。
5. 每个复杂 setting 带 `?` tooltip。
6. tooltip 内容从 registry 读取，不写死在组件中。

Files:

```text
apps/web/src/components/settings/SettingsDrawer.tsx
apps/web/src/components/settings/SettingRow.tsx
apps/web/src/components/help/HelpTooltip.tsx
apps/web/src/help/tooltipRegistry.ts
```

Acceptance criteria:

```text
[ ] 用户可开关 auto_generate_drafts
[ ] 用户可开关 auto_schedule_confirmed_tasks
[ ] auto_import_calendar_items tooltip 存在，即使 MVP 尚未实现 calendar source
[ ] tooltip 支持 zh-CN 和 en-US
```

---

#### MVP-E4-T007：Logs drawer MVP

Owner: `frontend-agent`

Purpose: pipeline 透明可 debug。

Implementation steps:

1. 实现 logs drawer。
2. 查询 `/logs`。
3. 支持 severity/stage filter。
4. 每条 log 可展开查看 details。
5. 支持跳转到 related input/draft/work item，如果有 ID。

Files:

```text
apps/web/src/components/logs/LogsDrawer.tsx
apps/web/src/components/logs/LogEventRow.tsx
```

Acceptance criteria:

```text
[ ] 创建 input/analyze/confirm/schedule 时 logs 更新
[ ] logs 可过滤
[ ] redacted details 显示正常
```

---

#### MVP-E4-T008：Control Center shell

Owner: `frontend-agent`

Purpose: 为 Sources/Rules/Models 提供未来扩展位置。

Implementation steps:

1. 创建 Control Center page。
2. 左侧 subcategory：Sources、Rules、Models。
3. Sources 显示 Manual Source enabled，其它 Gmail/Outlook/Slack/Google Calendar placeholder。
4. Rules 显示 active/draft rules list。
5. Models 显示 active preset 与 Ollama endpoint input。

Files:

```text
apps/web/src/routes/ControlCenterPage.tsx
apps/web/src/components/control-center/*
```

Acceptance criteria:

```text
[ ] 三个 subcategory 可切换
[ ] Manual source 状态显示 enabled
[ ] Models tab 可修改 model preset setting
```

---

#### MVP-E4-T009：Preference Chat shell

Owner: `frontend-agent`

Purpose: 提供自然语言偏好入口，即使 MVP 只是 mock compiler。

Implementation steps:

1. 实现 chat message list。
2. 输入框发送消息到 `/preference-chat/messages`。
3. 右侧显示 generated rule drafts。
4. rule draft 支持 Confirm/Edit/Reject。
5. confirm 后 rule 显示 active。

Files:

```text
apps/web/src/routes/PreferenceChatPage.tsx
apps/web/src/components/preference-chat/*
```

Acceptance criteria:

```text
[ ] 用户发送偏好后看到 rule draft
[ ] confirm 后 rule active
[ ] confirm 前 rule 不影响 scheduler
```

---

### MVP-E5：Scheduler MVP

#### MVP-E5-T001：Greedy schedule_one_task

Owner: `scheduler-agent`

Purpose: 不等待复杂优化器，先提供可用的“帮我安排日程”。

Implementation steps:

1. 输入 task：duration、deadline、preferred windows optional。
2. 读取 existing EventWorkItem 与 ScheduleBlock。
3. 读取 working hours setting，默认 Mon-Fri 09:00-18:00。
4. 找未来 7 天空档。
5. 生成最多 3 个 options：
   - earliest feasible
   - best before deadline with buffer
   - least disruptive
6. 输出 reason codes：
   - `before_deadline`
   - `within_working_hours`
   - `no_conflict`
   - `uses_default_duration`
7. 如果无可行时间，返回 infeasible reason。

Files:

```text
services/core/app/scheduler/greedy.py
services/core/app/scheduler/reason_codes.py
services/core/tests/test_greedy_scheduler.py
```

Acceptance criteria:

```text
[ ] 不与 event 冲突
[ ] 不在 working hours 外
[ ] 有 deadline 时优先 deadline 前
[ ] 无可行时间返回明确原因
```

---

#### MVP-E5-T002：Schedule option UI

Owner: `frontend-agent`

Purpose: 用户点击 Schedule 后看到候选，而不是系统直接写入。

Implementation steps:

1. WorkItem drawer 中 `Schedule` 调用 schedule-options。
2. 弹出 schedule option overlay。
3. 每个 option 显示 start/end、reason。
4. 用户选择 option 后调用 schedule API。
5. Calendar 刷新并显示 ScheduleBlock。

Files:

```text
apps/web/src/components/scheduler/ScheduleOptionsOverlay.tsx
```

Acceptance criteria:

```text
[ ] schedule options 可见
[ ] 用户确认后创建 block
[ ] block 显示在 Calendar
[ ] 没有直接自动安排
```

---

### MVP-E6：i18n、Tooltip、Manual Book Skeleton

#### MVP-E6-T001：i18n foundation

Owner: `frontend-agent`

Purpose: App 原生支持中文和 English，可扩展到更多语言。

Implementation steps:

1. 建立 locale files：`zh-CN.json`, `en-US.json`。
2. 所有主导航、按钮、settings label、tooltip 走 i18n key。
3. Settings 支持切换 UI language。
4. 数据层存 enum，不存 UI 文案。
5. 添加 locale missing key 检查脚本。

Files:

```text
apps/web/src/i18n/index.ts
apps/web/src/i18n/locales/zh-CN.json
apps/web/src/i18n/locales/en-US.json
scripts/check-i18n.ts
```

Acceptance criteria:

```text
[ ] UI 可切换中文/English
[ ] 主页面没有硬编码文案
[ ] missing key check pass
```

---

#### MVP-E6-T002：Help tooltip registry

Owner: `docs-agent`

Purpose: 所有可能歧义的设置项都有 `?` tooltip。

Implementation steps:

1. 定义 tooltip registry schema：
   - key
   - title i18n key
   - body i18n key
   - examples optional
   - related manual entry optional
2. MVP 添加至少以下 tooltip：
   - `automation.auto_generate_drafts`
   - `automation.require_confirmation_before_work_item`
   - `automation.require_confirmation_before_hard_constraints`
   - `automation.auto_schedule_confirmed_tasks`
   - `calendar.auto_import_calendar_items`
   - `language.agent_output_language`
   - `models.active_preset`
3. `SettingRow` 根据 setting key 自动显示 tooltip。

Files:

```text
apps/web/src/help/tooltipRegistry.ts
apps/web/src/components/help/HelpTooltip.tsx
```

Acceptance criteria:

```text
[ ] 每个复杂 setting 有问号图标
[ ] hover/click 显示解释
[ ] auto_import_calendar_items 解释清楚开/关差异
```

Tooltip wording example for `calendar.auto_import_calendar_items`:

```text
开启后，已连接的日历来源中的事件和任务会直接同步到 TaskOS，成为可在日历中查看和安排的正式事项。关闭后，这些日历项目会先作为草稿进入 Inbox，你确认或修改后才会变成正式 Task/Event。
```

---

#### MVP-E6-T003：Agent-readable Manual Book skeleton

Owner: `docs-agent`

Purpose: 为未来帮助 Agent 提供可检索的高级功能手册。

Implementation steps:

1. 在 `docs/manual-book` 建立 manual source。
2. 添加 `manual-index.json`。
3. 添加初始 entries：
   - Getting Started
   - Calendar Basics
   - Inbox Review
   - Scheduling a Task
   - Settings Automation
   - Model Settings
   - Logs and Debugging
4. 每个 entry 包含：
   - id
   - title
   - aliases
   - user_intents
   - settings_paths
   - steps
   - caveats
   - related_entries
5. Core 提供 `/manual/index` 和 `/manual/entries/{id}`。

Files:

```text
docs/manual-book/manual-index.json
docs/manual-book/entries/*.md
services/core/app/manual/service.py
services/core/app/api/manual.py
```

Acceptance criteria:

```text
[ ] manual index 可被 API 返回
[ ] 可按 id 读取 entry
[ ] entry 中包含 “Confirm & Schedule 后如何自动发布到 Google Calendar” 的 placeholder
```

---

## 3.3 MVP Release Gate

MVP 标记完成必须满足：

```text
[ ] 用户可以启动本地 app
[ ] 用户可以手动粘贴消息
[ ] 系统生成 CanonicalInput
[ ] 系统生成 WorkItemDraft
[ ] Inbox 可审阅并修改 draft
[ ] 用户可 Confirm as Task/Event
[ ] Calendar 同时显示 task lane 和 event block
[ ] 用户可对 task 点击 Schedule
[ ] 系统显示 schedule options
[ ] 用户确认后生成 ScheduleBlock
[ ] Logs 记录 input/analyze/confirm/schedule
[ ] Settings 中核心自动行为可开关
[ ] Tooltip 可解释复杂设置
[ ] zh-CN/en-US 基础切换可用
[ ] Manual Book skeleton 可通过 API 读取
```

---

# 4. v0.1 Roadmap：Single-Device Local Alpha

## 4.1 v0.1 目标

v0.1 是第一个**单设备本地可长期使用版本**。它要从 MVP 的手动 demo 进化到真实个人工作流：Gmail 可拉取消息，Google Calendar 可同步事件，用户可以在本地长期维护 task/event/schedule。

## 4.2 v0.1 In Scope

- Tauri desktop shell 稳定化。
- Gmail polling source。
- Google Calendar source。
- Google Calendar busy read。
- Calendar source auto import setting。
- CalendarItemDraft when auto import off。
- External calendar event locked busy block。
- Basic calendar publish for TaskOS-created ScheduleBlock，默认 ask before publish。
- Source capability manifest。
- More complete Control Center Sources UI。
- Real ModelRouter presets。
- Ollama adapter production path。
- OpenAI-compatible endpoint adapter optional。
- WorkItemDraft extraction prompt/schema 改进。
- Settings drawer 完整第一版。
- Logs drawer 完整第一版。
- Data export/import simple JSON。
- Basic local backup。
- Tauri packaging。

## 4.3 v0.1 Out of Scope

- LAN Personal Hub。
- Device pairing。
- Outlook。
- Slack。
- Tailscale/Cloudflare。
- NotificationRule UI 完整版。
- Full CP-SAT global optimize。
- SQLCipher 强制。
- Webhooks。

## 4.4 v0.1 Epics

### V01-E1：Desktop App Stabilization

#### V01-E1-T001：Tauri desktop shell

Owner: `frontend-agent`

Implementation steps:

1. 在 `apps/desktop` 初始化 Tauri 2。
2. Tauri 启动时检测 Core Service 是否运行。
3. 如果 Core 未运行，启动 `services/core` local process。
4. Web UI 通过 localhost 调用 Core。
5. 实现 app menu：Open Logs、Open Settings、Quit。
6. 实现 dev/prod config 区分。
7. 明确 port conflict、IPv4/IPv6、OS firewall prompt、CORS allowlist。

Acceptance criteria:

```text
[ ] 双击桌面 App 可打开 UI
[ ] Core 随 App 启动
[ ] App 关闭时 Core 优雅停止或继续作为 hub daemon 的行为明确
[ ] macOS `.app` / `.dmg` 可在 macOS runner/机器上 build + launch smoke
[ ] Windows NSIS / MSI 可在 Windows runner/VM 上 build + launch smoke
[ ] Linux AppImage / `.deb` / `.rpm` 可在 Linux runner/VM 上 build + launch smoke
[ ] localhost port conflict 时 UI 给出可恢复错误或自动选择安全 fallback
```

---

#### V01-E1-T002：Local vault path and app data directory

Owner: `core-agent`

Implementation steps:

1. 不再默认使用 repo 下 `.local`。
2. 默认 vault path：
   - macOS: `~/Library/Application Support/TaskOS/`
   - Windows: `%APPDATA%/TaskOS/`
   - Linux: `~/.local/share/taskos/`
3. Settings 中显示 vault path。
4. 支持 dev override。
5. 明确 path precedence：`TASKOS_DB_PATH` > `TASKOS_VAULT_DIR` > OS app-data directory > repo-local dev default。
6. Windows path 支持 spaces、separator、long path；Linux 遵守 XDG data directory。

Acceptance criteria:

```text
[ ] production app 使用系统 app data directory
[ ] 用户可在 settings 中看到 vault path
[ ] dev/test 不污染 production vault
[ ] override precedence 有 unit/integration coverage
```

---

### V01-E2：Connector Framework v1

#### V01-E2-T001：Connector manifest system

Owner: `connector-agent`

Implementation steps:

1. 定义 `ConnectorManifest` schema。
2. 字段包括：connector_id、display_name、category、auth_methods、capture_modes、supports_deep_link、supports_thread_context、supports_sender_identity、supports_attachments、supports_polling、supports_webhook_optional、outputs。
3. Core 提供：
   - `GET /connectors/manifests`
   - `GET /connectors/status`
4. Manual/Gmail/Google Calendar 都通过 manifest 注册。
5. UI Sources tab 由 manifest 渲染 source cards。

Acceptance criteria:

```text
[ ] 添加一个新 manifest 不需要修改 Control Center 结构
[ ] Sources UI 能展示 connector capability
[ ] core 不出现 provider-specific UI 文案
```

---

#### V01-E2-T002：Connector status and polling job framework

Owner: `connector-agent`

Implementation steps:

1. 定义 `ConnectorInstance`：connector_id、account_label、enabled、polling_interval、last_sync_at、last_error。
2. 实现 polling scheduler。
3. 实现 API：
   - `GET /connectors/instances`
   - `PATCH /connectors/instances/{id}`
   - `POST /connectors/instances/{id}/sync-now`
4. Polling job 必须写 logs。
5. 错误状态显示在 Sources UI。

Acceptance criteria:

```text
[ ] connector 可 enable/disable
[ ] sync-now 触发一次 polling
[ ] polling 失败进入 logs 和 UI error state
```

---

### V01-E3：Gmail Source

#### V01-E3-T001：Gmail OAuth local flow

Owner: `connector-agent`

Implementation steps:

1. 实现 Gmail connector manifest。
2. 支持用户提供 OAuth client config 或 dev config。
3. 本地 OAuth callback 使用 localhost。
4. Access/refresh token 存 OS credential store，DB 只保存 secret reference。
   - macOS: Keychain
   - Windows: Credential Manager
   - Linux: Secret Service backend，例如 GNOME Keyring / KWallet
5. Scopes 最小化，优先只读邮件。
6. UI 中显示 connected account。

Acceptance criteria:

```text
[ ] 用户可连接 Gmail account
[ ] token 不写 DB/log/localStorage
[ ] 断开连接后 token 删除
```

---

#### V01-E3-T002：Gmail polling and normalization

Owner: `connector-agent`

Implementation steps:

1. 实现 Gmail incremental polling。
2. MVP 可以先以 interval 拉取 inbox 最近 N 封，后续优化 historyId。
3. 支持 include/exclude labels。
4. 解析 sender、recipients、subject、body plain text、thread id、message id。
5. 生成 CanonicalInput。
6. Gmail deep link 生成或保存 provider link。
7. 去重：provider message id 唯一。

Acceptance criteria:

```text
[ ] 新 Gmail 邮件被同步为 CanonicalInput
[ ] CanonicalInput 有 raw_text、sender、occurred_at、deep_link
[ ] 重复 polling 不重复创建 input
[ ] Gmail source errors 出现在 logs
```

---

#### V01-E3-T003：Gmail source UI

Owner: `frontend-agent`

Implementation steps:

1. Sources tab 中 Gmail card 显示 connected/not connected。
2. Gmail detail page 显示：
   - Connect/Re-authenticate/Disconnect
   - Polling interval
   - Include labels
   - Exclude labels
   - Fetch thread context toggle
   - Auto draft toggle
   - Raw snapshot retention
3. 所有复杂设置有 tooltip。

Acceptance criteria:

```text
[ ] 用户可从 UI 连接 Gmail
[ ] 用户可修改 polling interval
[ ] 用户可暂停 Gmail source
```

---

### V01-E4：Google Calendar Source

#### V01-E4-T001：Google Calendar OAuth

Owner: `connector-agent`

Implementation steps:

1. 实现 Google Calendar connector manifest。
2. OAuth token 存 OS credential store。
3. 支持选择 read calendars。
4. 支持选择 default write calendar。
5. UI 显示 connected account 与 calendars。

Acceptance criteria:

```text
[ ] 用户可连接 Google Calendar
[ ] 用户可选择读取哪些 calendar
[ ] 用户可选择默认写入 calendar
```

---

#### V01-E4-T002：Calendar event import

Owner: `connector-agent`

Implementation steps:

1. Polling selected calendars。
2. 将 external event normalize 为 `ExternalCalendarItem`。
3. 如果 `calendar.auto_import_calendar_items = true`：
   - 创建或更新 `EventWorkItem`。
   - 标记 source = google_calendar。
   - locked = true。
4. 如果 setting false：
   - 创建 `CalendarItemDraft` 或 `WorkItemDraft`，进入 Inbox。
5. 去重：external calendar event id。
6. 外部 event 修改同步回 TaskOS。

Acceptance criteria:

```text
[ ] Google Calendar event 出现在 TaskOS calendar
[ ] auto import off 时进入 Inbox
[ ] imported event 默认 locked
[ ] 修改外部 event 后下次 sync 更新 TaskOS
```

---

#### V01-E4-T003：Publish ScheduleBlock to Google Calendar

Owner: `connector-agent`

Implementation steps:

1. 实现 Calendar Publisher service。
2. 用户确认 publish 后创建 external calendar event。
3. `PublishedCalendarEvent` 保存 external id。
4. 重复 publish 不创建重复 event。
5. 删除/unschedule 时提供是否删除外部 calendar event。
6. 默认 ask before publish。

Acceptance criteria:

```text
[ ] ScheduleBlock 可发布到 Google Calendar
[ ] 重复点击不会重复创建
[ ] publish 失败写 logs
[ ] 默认不会自动 publish
```

---

### V01-E5：ModelRouter v1

#### V01-E5-T001：Model presets

Owner: `ai-agent`

Implementation steps:

1. 实现 presets：
   - Local Cheap
   - Balanced
   - Quality First
   - Manual
2. 每个 preset 映射 stage：candidate_detection、work_item_extraction、rule_compiler、schedule_explanation。
3. Models tab 显示 preset selector。
4. Manual 模式显示每个 stage model。

Acceptance criteria:

```text
[ ] 用户可切换 model preset
[ ] 切换后新 model jobs 使用新配置
[ ] model config 有 tooltip
```

---

#### V01-E5-T002：Ollama adapter production path

Owner: `ai-agent`

Implementation steps:

1. 支持配置 Ollama base URL。
2. 支持 model name。
3. 支持 health check。
4. 支持 structured JSON extraction fallback validation。
5. 如果模型输出 invalid JSON，调用 repair 或返回 draft generation error。
6. 记录 macOS Metal、Windows/Linux CPU/GPU fallback 与 cache path 行为。

Acceptance criteria:

```text
[ ] Ollama running 时可真实生成 draft
[ ] Ollama unavailable 时 UI 显示清晰错误
[ ] invalid output 不创建坏数据
[ ] 无本地 runtime 时系统保守 fallback 到 mock/disabled path
```

---

### V01-E6：Settings, Logs, Manual v1

#### V01-E6-T001：Settings drawer full v0.1

Owner: `frontend-agent`

Add sections:

```text
General
Automation
Calendar
Data & Sync
Privacy
Models shortcut
Advanced
```

Required settings:

```text
language.ui_language
language.agent_output_language
language.fixed_agent_language
language.task_title_language
automation.auto_generate_drafts
automation.require_confirmation_before_work_item
automation.require_confirmation_before_hard_constraints
automation.require_confirmation_before_dependencies
automation.auto_schedule_confirmed_tasks
automation.ask_before_schedule_block
automation.ask_before_calendar_publish
calendar.auto_import_calendar_items
calendar.external_events_locked_by_default
calendar.default_deadline_time
calendar.working_hours
privacy.raw_snapshot_retention_days
models.active_preset
```

Acceptance criteria:

```text
[ ] 每个 setting 可持久化
[ ] 每个复杂 setting 有 tooltip
[ ] settings search 可选，但推荐实现
```

---

#### V01-E6-T002：Logs drawer full v0.1

Owner: `frontend-agent`

Required filters:

```text
severity
stage
source connector
related item id
time range
```

Required actions:

```text
open related draft/input/work item
copy error
export redacted debug bundle
```

Acceptance criteria:

```text
[ ] 用户能定位 Gmail token expired 等错误
[ ] export bundle 不包含 secret/raw token
[ ] export file picker、temp path、filename、Windows path separator/long-path 行为明确
```

---

#### V01-E6-T003：Manual Book v0.1 content

Owner: `docs-agent`

Must include entries:

```text
manual.getting_started
manual.calendar.events_vs_tasks
manual.inbox.review_draft
manual.inbox.confirm_and_schedule
manual.calendar.publish_to_google_calendar
manual.settings.auto_import_calendar_items
manual.settings.auto_publish_after_confirm_schedule
manual.sources.gmail_setup
manual.sources.google_calendar_setup
manual.models.choose_model_preset
manual.logs.debug_connector
manual.language.agent_output_language
```

Acceptance criteria:

```text
[ ] help agent can search by intent: “Confirm & Schedule 后直接发布到 Google Calendar”
[ ] manual entry returns exact settings path
[ ] each entry has zh-CN and en-US title/summary
```

---

## 4.5 v0.1 Release Gate

```text
[ ] Tauri app package runs locally on macOS, Windows, and Linux verification environments
[ ] macOS / Windows / Linux OAuth credential backend survives process restart
[ ] Gmail polling source works against real account in dev mode
[ ] Google Calendar import works
[ ] Calendar auto import on/off behavior works
[ ] Google Calendar publish works with explicit confirmation
[ ] Settings drawer full v0.1 complete
[ ] Logs drawer useful for connector errors
[ ] Model presets usable
[ ] Ollama adapter works if configured
[ ] Manual Book contains v0.1 entries
[ ] All complex settings have tooltips
[ ] i18n zh-CN/en-US coverage for v0.1 UI
```

---

# 5. v0.2 Roadmap：LAN Personal Hub Beta

## 5.1 v0.2 目标

v0.2 将 TaskOS 从单设备本地 App 升级为局域网内 Personal Hub。用户的一台主设备运行 Core Service，其他设备在同一局域网访问它。v0.2 还加入 Outlook、Slack、Rule Compiler、NotificationRule 与更完整的移动响应式体验。

## 5.2 v0.2 In Scope

- Personal Hub mode over LAN。
- Device pairing。
- Hub/client role。
- Local network auth。
- Responsive mobile web client。
- Outlook Mail connector。
- Slack polling connector。
- Rule Compiler v1。
- Rules Control Center 完整版。
- NotificationRule 配置。
- Review Inbox 强提醒规则。
- Rich schedule options。
- Calendar conflict handling v1。
- Data backup/restore v1。

## 5.3 v0.2 Out of Scope

- Tailscale/Cloudflare 默认集成。
- Public IP。
- Webhooks required。
- MCP。
- Enterprise multi-user。
- 多主同步。

## 5.4 v0.2 Epics

### V02-E1：Personal Hub LAN

#### V02-E1-T001：Hub mode settings

Owner: `core-agent`

Implementation steps:

1. Settings 添加 mode：
   - `this_device_only`
   - `personal_hub_on_this_device`
   - `connect_to_lan_hub`
2. Hub mode 启动时监听 LAN address，默认仍只允许 paired devices。
3. 显示 Hub name、LAN URL、QR pairing。
4. 非 Hub client 不运行 connector polling，除非 connector 明确 local-device-only。
5. 明确 mDNS/Bonjour 不可用时的 manual URL fallback。
6. 多网卡环境中显示可选 LAN addresses，并标记 private/public risk。
7. 记录 macOS / Windows / Linux firewall prompt 和端口开放说明。

Acceptance criteria:

```text
[ ] 用户可切换 this device only / hub mode
[ ] hub 显示 LAN URL
[ ] client 可连接 hub login screen
[ ] mDNS 不可用时仍可用 manual URL + pairing code
[ ] firewall blocked 时 UI 显示可恢复诊断
```

---

#### V02-E1-T002：Device pairing

Owner: `security-agent`

Implementation steps:

1. Hub 生成一次性 pairing token。
2. UI 显示 QR code。
3. Client 扫码或输入 URL/token。
4. Hub 创建设备 identity。
5. Device permissions：Viewer、Reviewer、Editor、Admin。
6. Token 过期时间默认 10 分钟。
7. 可 revoke device。
8. Client device credential 存本机 OS credential store。

Acceptance criteria:

```text
[ ] 新设备必须 pairing 才能访问
[ ] pairing token 过期不可用
[ ] revoke 后设备不能继续访问
[ ] 手机默认 Reviewer + Editor，非 Admin
[ ] macOS / Windows / Linux client credential restart 后仍可用
```

---

#### V02-E1-T003：LAN client session auth

Owner: `security-agent`

Implementation steps:

1. 设备有 device_id + session token。
2. API 根据权限限制操作。
3. Admin-only endpoints：sources、models、advanced settings、secrets。
4. Reviewer 可确认 Inbox。
5. Editor 可修改 schedule/work item。
6. Viewer 只读。

Acceptance criteria:

```text
[ ] 非 Admin 不能看 source secrets
[ ] Viewer 不能确认 draft
[ ] Reviewer 可以确认 draft
[ ] Editor 可以安排 task
```

---

### V02-E2：Responsive UI

#### V02-E2-T001：Mobile responsive Calendar and Inbox

Owner: `frontend-agent`

Implementation steps:

1. Calendar mobile 默认 agenda/day view。
2. Task lane 在移动端折叠为 day task list。
3. Drawer 在移动端变 full-screen sheet。
4. Inbox 移动端从三栏变单栏 drill-down。
5. Preference Chat mobile 支持 bottom input。

Acceptance criteria:

```text
[ ] 手机浏览器可审阅 draft
[ ] 手机可点击 Schedule 并选择 option
[ ] 手机可查看今天日程
```

---

### V02-E3：Outlook Mail Source

#### V02-E3-T001：Outlook OAuth and polling

Owner: `connector-agent`

Implementation steps:

1. 实现 Outlook connector manifest。
2. OAuth local flow。
3. Token 存 OS credential store。
4. Polling selected folders。
5. Normalize message to CanonicalInput。
6. Deep link when available。
7. Error handling for admin consent / scope issues。

Acceptance criteria:

```text
[ ] Outlook mail 可连接
[ ] 新邮件进入 CanonicalInput
[ ] source UI 可配置 folder include/exclude
```

---

### V02-E4：Slack Source

#### V02-E4-T001：Slack polling connector

Owner: `connector-agent`

Implementation steps:

1. 实现 Slack manifest。
2. Auth mode：workspace OAuth or token advanced。
3. MVP v0.2 默认支持：
   - saved messages
   - direct mentions
   - DMs
   - selected channels
4. 默认不要全量 channel 扫描。
5. Polling recent messages。
6. Normalize sender、channel、thread、permalink。
7. 支持 thread depth setting。

Acceptance criteria:

```text
[ ] selected Slack channels 可轮询
[ ] direct mentions 可生成 input
[ ] permalink 保存为 deep_link
[ ] 默认不扫描所有 channel
```

---

### V02-E5：Rule Compiler v1

#### V02-E5-T001：Structured rule schema and storage

Owner: `ai-agent`

Implementation steps:

1. 完善 `ConstraintRule` schema。
2. 支持 rule types：
   - project_priority_delta
   - relative_project_priority
   - energy_window
   - deep_work_window
   - light_work_window
   - unavailable_window
   - preferred_task_type_window
   - minimum_chunk_size
   - splitting_policy
   - meeting_buffer
3. Rule status：draft、active、disabled、expired。
4. Confirm 后默认 active。
5. Rule provenance 保存 preference chat raw text。

Acceptance criteria:

```text
[ ] rule draft confirm 后 active
[ ] active rules 可开关
[ ] rule 有 source provenance
```

---

#### V02-E5-T002：Rule compiler model job

Owner: `ai-agent`

Implementation steps:

1. 实现 real Rule Compiler prompt/schema。
2. 输入：user message、locale、existing active rules。
3. 输出：one or more ConstraintRuleDraft。
4. 支持复杂输入拆成多条 rule。
5. 检测冲突：例如同一时间既 unavailable 又 deep_work。
6. 不确定时生成 clarification_needed 状态。

Acceptance criteria:

```text
[ ] “上午9-11点精力最高，尽量排深度工作” → energy/deep_work rule
[ ] “A项目这两周优先级最高” → temporary project boost
[ ] 一句话多个规则能拆分
[ ] confirm 前不生效，confirm 后 active
```

---

### V02-E6：NotificationRule

#### V02-E6-T001：Notification rule schema

Owner: `core-agent`

Purpose: Review Inbox 强提醒由规则驱动，而不是固定逻辑。

Implementation steps:

1. 定义 `NotificationRule` schema：
   - source selector
   - priority selector
   - deadline window selector
   - draft type selector
   - confidence selector
   - quiet hours
   - action: badge/toast/drawer/desktop_notification
2. 默认规则：badge + toast，不强弹窗。
3. 支持 per-source override。
4. 支持 per-priority/deadline override。
5. 映射 macOS Notification Center、Windows notifications、Linux DBus/libnotify。
6. 定义权限拒绝、DND/quiet hours、无桌面通知环境下的 badge/toast fallback。

Acceptance criteria:

```text
[ ] 用户可配置 Gmail P1 且 deadline < 24h 时 desktop notification
[ ] 用户可配置 Slack 普通任务只 badge
[ ] quiet hours 生效
[ ] desktop notification unavailable 时 fallback 不丢提醒状态
```

---

#### V02-E6-T002：Notification UI in Settings or Rules

Owner: `frontend-agent`

Implementation steps:

1. 在 Settings Automation 或 Control Center Rules 添加 Notifications section。
2. 提供 rule builder：source、priority、deadline、action。
3. 每项有 tooltip。
4. 可测试规则：`Send test notification`。
5. 测试通知在 macOS / Windows / Linux 分别走对应权限和 fallback。

Acceptance criteria:

```text
[ ] 用户无需写 JSON 即可建 notification rule
[ ] rule 可启用/禁用
[ ] matching result 可预览
[ ] permission denied / unsupported backend 有清晰错误
```

---

### V02-E7：Scheduler v0.2

#### V02-E7-T001：Rules-aware schedule_one_task

Owner: `scheduler-agent`

Implementation steps:

1. Scheduler 读取 active rules。
2. energy/deep work windows 影响 option scoring。
3. unavailable windows 作为 hard constraints。
4. minimum chunk/splitting policy 生效。
5. Options 显示 applied rules。

Acceptance criteria:

```text
[ ] 高精力窗口会影响推荐时间
[ ] unavailable window 不会被安排
[ ] option reason 显示应用了哪些规则
```

---

#### V02-E7-T002：Schedule diff and limited reoptimize

Owner: `scheduler-agent`

Implementation steps:

1. 增加 `POST /schedule/reoptimize`。
2. 支持范围：today、this_week、custom range。
3. 默认只移动 unlocked task blocks。
4. 返回 diff，不直接应用。
5. 用户确认后应用。

Acceptance criteria:

```text
[ ] reoptimize 返回 move/create/remove diff
[ ] locked blocks 不移动
[ ] 用户确认前不应用
```

---

## 5.5 v0.2 Release Gate

```text
[ ] Hub mode 可在 LAN 被另一台设备访问
[ ] Device pairing 可用
[ ] 权限模型生效
[ ] Mobile responsive Inbox 可用
[ ] Outlook source 可同步邮件
[ ] Slack polling source 可同步 selected messages
[ ] Rule Compiler 支持核心规则类型
[ ] Confirm 后 rule 默认 active
[ ] NotificationRule 可按 source/priority/deadline 配置
[ ] Scheduler 读取 active rules
[ ] reoptimize 返回 diff 而不是直接应用
[ ] Desktop package smoke passes on macOS / Windows / Linux for any changed native dependency
[ ] LAN Hub host/client flows verified on at least two OS combinations, including one Windows or Linux client
```

---

# 6. v1.0 Roadmap：Stable Personal Release

## 6.1 v1.0 目标

v1.0 是可推荐给高级个人用户长期使用的稳定版本。它需要补齐安全、备份、远程访问可选项、插件框架、测试覆盖、文档与运维能力。

## 6.2 v1.0 In Scope

- Stable Personal Hub。
- Tailscale Serve / WireGuard / Cloudflare Tunnel 可选远程访问。
- Webhook optional, polling first remains supported。
- Source plugin framework stable。
- Gmail/Outlook/Slack/Google Calendar stable。
- Calendar sync conflict handling。
- SQLCipher or equivalent vault encryption。
- OS credential-store integration stable across macOS / Windows / Linux。
- Backup/restore。
- Export/import。
- Rich manual book。
- Help agent index。
- Logs/debug bundle production quality。
- Model routing stable。
- Scheduler stability controls。
- E2E tests。
- Installer/release packaging。

## 6.3 v1.0 Out of Scope

- Public IP as default。
- BYO server default。
- Enterprise multi-user。
- Full mobile native app。
- Multi-master operation-log sync。
- All possible source connectors。

## 6.4 v1.0 Epics

### V10-E1：Security and Vault Hardening

#### V10-E1-T001：SQLCipher vault encryption

Owner: `security-agent`

Implementation steps:

1. Evaluate SQLCipher library compatibility with Python stack。
2. Add vault encryption setting for new vaults。
3. Store encryption key in OS credential store。
4. Implement unlock flow。
5. Implement migration path from unencrypted dev DB to encrypted user vault。
6. Backup remains encrypted。

Acceptance criteria:

```text
[ ] 新 vault 默认加密
[ ] DB 文件不能被普通 SQLite 打开
[ ] key 不写入 DB/log/localStorage
[ ] 用户可导出 encrypted backup
```

---

#### V10-E1-T002：Secret storage audit

Owner: `security-agent`

Implementation steps:

1. Audit all connectors。
2. Ensure tokens/API keys stored only in OS credential store。
3. Add test that logs never include known secret fixture。
4. Add redaction to debug bundle。

Acceptance criteria:

```text
[ ] grep debug bundle 找不到 fixture secret
[ ] connector token refresh works after app restart
[ ] disconnect removes secret
```

---

### V10-E2：Remote Access Optional

#### V10-E2-T001：Tailscale/WireGuard/Cloudflare setup guides and UI hooks

Owner: `security-agent`

Implementation steps:

1. Data & Sync settings 添加 Remote Access section。
2. v1.0 不必内置所有客户端，但要支持配置显示和 guide。
3. 支持 Tailscale Serve recommended path。
4. 支持 Cloudflare Tunnel compromise path。
5. 清晰显示 privacy implications。
6. Manual book 添加 setup entries。

Acceptance criteria:

```text
[ ] 用户能在 UI 看到远程访问状态
[ ] manual 有 Tailscale/Cloudflare 配置步骤
[ ] 默认仍是 LAN/local only
```

---

#### V10-E2-T002：HTTPS and trusted device enforcement

Owner: `security-agent`

Implementation steps:

1. LAN mode 使用 secure session token。
2. Remote mode 要求 HTTPS 或 tunnel-provided TLS。
3. 显示 insecure warning。
4. Device revocation works across sessions。

Acceptance criteria:

```text
[ ] 未配对设备不能访问
[ ] insecure remote access 显示警告
[ ] revoked device 立即失效或下次请求失效
```

---

### V10-E3：Connector Stability

#### V10-E3-T001：Gmail/Outlook/Slack backoff and rate limit handling

Owner: `connector-agent`

Implementation steps:

1. Connector polling 添加 exponential backoff。
2. Rate limit 状态写 logs。
3. Sources UI 显示 degraded/paused/error。
4. Token expired 自动提示 re-auth。
5. Retry policy 可配置。

Acceptance criteria:

```text
[ ] API rate limit 不导致无限失败循环
[ ] token expired 显示 actionable UI
[ ] connector health 清晰可见
```

---

#### V10-E3-T002：Calendar conflict handling stable

Owner: `connector-agent`

Implementation steps:

1. 定义 conflict types：external edited, local edited, both edited, deleted externally。
2. 默认策略：
   - external-origin event: external wins
   - TaskOS-created schedule block: TaskOS wins
   - both changed: ask user
3. Calendar UI 显示 conflict badge。
4. Conflict resolution overlay。

Acceptance criteria:

```text
[ ] 外部删除 event 后 TaskOS 显示冲突或同步删除，按策略执行
[ ] TaskOS-created block 不被外部普通变更静默覆盖
[ ] 用户可手动 resolve conflict
```

---

### V10-E4：Scheduler and Automation Stability

#### V10-E4-T001：Stability penalty and lock semantics

Owner: `scheduler-agent`

Implementation steps:

1. ScheduleBlock 默认 unlocked but stability penalty。
2. Locked blocks never move。
3. Reoptimize objective includes movement penalty。
4. Settings 控制 max moved blocks per optimization。
5. Schedule diff explains movement reason。

Acceptance criteria:

```text
[ ] reoptimize 不会无故大幅移动安排
[ ] locked block 不移动
[ ] diff 中每个 move 有 reason
```

---

#### V10-E4-T002：Optional CP-SAT optimizer

Owner: `scheduler-agent`

Implementation steps:

1. 保留 greedy scheduler 作为 fallback。
2. 引入 OR-Tools CP-SAT for weekly horizon。
3. Model hard constraints：busy blocks, working hours, deadlines, dependencies, locked blocks。
4. Model soft objectives：priority, deadline urgency, energy windows, movement penalty, context switching。
5. Time limit 默认 2 秒，超时返回 best feasible。

Acceptance criteria:

```text
[ ] 200 个 task + events 在合理时间内返回 feasible or graceful fallback
[ ] infeasible reason 可解释
[ ] greedy fallback 可用
```

---

### V10-E5：Manual Book and Help Agent Readiness

#### V10-E5-T001：Manual book complete v1

Owner: `docs-agent`

Implementation steps:

1. Manual index 覆盖所有 v1.0 features。
2. 每个 advanced setting 有 manual entry。
3. 每个 source setup 有 manual entry。
4. 每个 automation toggle 有 manual entry。
5. 添加 recipes：
   - Confirm & Schedule 后自动发布到 Google Calendar
   - Gmail 只扫描某个 label
   - Slack 只处理 saved messages
   - 关闭 calendar auto import，让 item 先进 Inbox
   - 设置 P1 且 24h 内 deadline 强提醒
   - 设置上午 9-11 深度工作
   - 切换 agent 输出语言
   - 导出 debug bundle
6. Manual index 支持 intent keywords。

Acceptance criteria:

```text
[ ] 给定用户问题，agent 能通过 index 找到 entry
[ ] 每个 recipe 有 settings path 和 step-by-step
[ ] manual 与 UI 设置名称一致
```

---

### V10-E6：Testing and Release Engineering

#### V10-E6-T001：E2E test suite

Owner: `qa-agent`

Required flows:

```text
manual capture → draft → confirm task → calendar lane
manual capture event → confirm event → calendar block
task → schedule options → schedule block
settings tooltip visible
preference chat → rule draft → confirm → active
calendar auto import on/off fixture behavior
logs show pipeline events
```

Acceptance criteria:

```text
[ ] Playwright runs in CI
[ ] Critical flows pass
[ ] screenshots/videos on failure saved
```

---

#### V10-E6-T002：Release packaging

Owner: `architect-agent`

Implementation steps:

1. Build desktop packages for primary OS target。
2. Versioning strategy。
3. Migration strategy。
4. Changelog generation。
5. First-run onboarding。
6. Upgrade rollback plan。

Acceptance criteria:

```text
[ ] Clean install works
[ ] Upgrade from v0.2 DB works
[ ] First-run onboarding connects local vault
```

---

## 6.5 v1.0 Release Gate

```text
[ ] Encrypted vault available and default for user data
[ ] Secrets only in OS credential store
[ ] Personal Hub LAN stable
[ ] Optional remote access docs/UI hooks available
[ ] Gmail/Outlook/Slack/Google Calendar stable enough for daily use
[ ] Calendar conflict handling available
[ ] Scheduler has stability controls
[ ] Automation settings cover all automatic behavior
[ ] NotificationRule works
[ ] Manual Book v1 complete
[ ] Debug bundle redacted
[ ] E2E critical flows pass
[ ] Desktop release package available
```

---

# 7. Future Roadmap：Post-v1 Expansion

Future items are not committed to v1.0. They should remain modular and additive.

## 7.1 Public IP / BYO Server Advanced Mode

Goal: Allow advanced users to host TaskOS on their own server/VPS/domain.

Potential tasks:

```text
FUT-E1-T001: BYO server deployment guide
FUT-E1-T002: Docker Compose deployment
FUT-E1-T003: Reverse proxy and TLS guide
FUT-E1-T004: Admin hardening checklist
FUT-E1-T005: Server backup and restore
```

Constraints:

- Not default.
- Must clearly warn about public exposure.
- Must require strong auth.

## 7.2 More Source Connectors

Potential connectors:

```text
Feishu/Lark
DingTalk
Microsoft Teams
WeCom
Wechat manual share
Android notification experimental
Desktop UI automation experimental
Screenshot/OCR
MCP connector framework
IMAP generic mail
Apple Calendar local
Apple Reminders local
```

Implementation rule:

```text
Every connector must output CanonicalInput.
No connector can directly create ConfirmedWorkItem.
Every connector must declare capability manifest.
```

## 7.3 MCP Connector Framework

Potential tasks:

```text
FUT-E3-T001: MCP server registry
FUT-E3-T002: MCP tool permission policy
FUT-E3-T003: Local MCP health checks
FUT-E3-T004: Slack MCP adapter
FUT-E3-T005: Security sandbox for tool calls
```

## 7.4 Native Mobile Companion

Potential tasks:

```text
FUT-E4-T001: Mobile native shell
FUT-E4-T002: Push notification bridge
FUT-E4-T003: Share extension
FUT-E4-T004: Mobile screenshot/OCR import
FUT-E4-T005: Android notification connector
```

## 7.5 Multi-device Local Sync Without Always-on Hub

Potential approach:

```text
Encrypted append-only operation log
  +
Syncthing/iCloud/Dropbox user-selected sync
  +
Conflict resolution
```

Do not sync live SQLite DB directly.

Potential tasks:

```text
FUT-E5-T001: Operation log schema
FUT-E5-T002: Idempotent replay engine
FUT-E5-T003: Conflict resolution UI
FUT-E5-T004: Encrypted log segment format
FUT-E5-T005: Sync folder health check
```

## 7.6 Rust/Go Core Migration

Candidate modules to migrate after behavior stabilizes:

```text
connector manager
settings/logs service
scheduler engine wrapper
vault encryption
LAN device pairing
background daemon
```

Migration principle:

```text
Do not migrate unstable behavior.
First stabilize in Python/TypeScript, then move performance/security-critical pieces.
```

## 7.7 Stronger AI and Personalization

Potential tasks:

```text
FUT-E7-T001: User work profile summary
FUT-E7-T002: Personal duration estimator
FUT-E7-T003: Duplicate/update detection using embeddings
FUT-E7-T004: Long-context periodic summarizer
FUT-E7-T005: User feedback learning loop
```

## 7.8 Collaboration / Enterprise Optional

This is not part of personal-first roadmap.

Potential tasks:

```text
FUT-E8-T001: Multi-user workspace
FUT-E8-T002: Team admin
FUT-E8-T003: RBAC
FUT-E8-T004: Audit export
FUT-E8-T005: Enterprise connector consent flows
```

---

# 8. Cross-Version Dependency Map

```text
MVP-E0 Repo
  ↓
MVP-E1 Core + DB
  ↓
MVP-E2 Domain API
  ↓
MVP-E3 AI Pipeline
  ↓
MVP-E4 UI
  ↓
MVP-E5 Scheduler
  ↓
MVP Release
  ↓
V01 Connector Framework
  ↓
V01 Gmail / Google Calendar
  ↓
V01 ModelRouter / Tauri / Settings
  ↓
V0.1 Release
  ↓
V02 Hub / Device Pairing
  ↓
V02 Outlook / Slack / Rules / Notifications
  ↓
V0.2 Release
  ↓
V10 Security / Remote Optional / Stability / Manual / Tests
  ↓
V1.0 Release
```

Do not implement LAN Hub before MVP local persistence is stable.  
Do not implement Gmail/Google Calendar before connector manifest and secret storage are defined.  
Do not implement auto publish before explicit publish confirmation works.  
Do not implement global reoptimize before schedule diff exists.  
Do not add new connectors before CanonicalInput contract is tested.

---

# 9. Concrete API Surface by Version

## 9.1 MVP required APIs

```text
GET    /health
GET    /version

GET    /settings
GET    /settings/{key}
PATCH  /settings/{key}

GET    /logs
GET    /logs/{id}

POST   /inputs/manual
GET    /inputs
GET    /inputs/{id}
POST   /inputs/{id}/analyze

GET    /drafts
GET    /drafts/{id}
PATCH  /drafts/{id}
POST   /drafts/{id}/confirm
POST   /drafts/{id}/ignore

GET    /work-items
POST   /work-items
GET    /work-items/{id}
PATCH  /work-items/{id}
POST   /work-items/{id}/complete
POST   /work-items/{id}/cancel

GET    /schedule-blocks
POST   /work-items/{id}/schedule-options
POST   /work-items/{id}/schedule
POST   /schedule-blocks/{id}/unschedule

POST   /preference-chat/messages
GET    /rules
POST   /rules/{id}/confirm
PATCH  /rules/{id}

GET    /manual/index
GET    /manual/entries/{id}
```

## 9.2 v0.1 APIs added

```text
GET    /connectors/manifests
GET    /connectors/instances
PATCH  /connectors/instances/{id}
POST   /connectors/instances/{id}/sync-now
POST   /connectors/gmail/connect
POST   /connectors/gmail/disconnect
POST   /connectors/google-calendar/connect
POST   /connectors/google-calendar/disconnect
GET    /calendar/external-items
POST   /schedule-blocks/{id}/publish/google-calendar
POST   /debug/export-bundle
POST   /data/export
POST   /data/import
```

## 9.3 v0.2 APIs added

```text
GET    /hub/status
POST   /hub/enable
POST   /hub/disable
POST   /devices/pairing-token
POST   /devices/pair
GET    /devices
PATCH  /devices/{id}
DELETE /devices/{id}
POST   /connectors/outlook/connect
POST   /connectors/slack/connect
GET    /notifications/rules
POST   /notifications/rules
PATCH  /notifications/rules/{id}
DELETE /notifications/rules/{id}
POST   /schedule/reoptimize
POST   /schedule/apply-diff
```

---

# 10. Implementation Guardrails for Agents

## 10.1 Do not implement these shortcuts

```text
Do not store tasks only in frontend state.
Do not hardcode provider logic in Calendar UI.
Do not let connectors create confirmed tasks directly.
Do not let model output bypass JSON schema validation.
Do not create calendar events without user confirmation.
Do not put OAuth token in SQLite or logs.
Do not sync live SQLite DB across devices.
Do not assume English-only UI.
Do not assume task == calendar event.
Do not implement source webhooks as required before v1.0.
```

## 10.2 Use fixtures aggressively

For every connector and pipeline stage, create fixtures:

```text
fixtures/source-events/manual_task_zh.json
fixtures/source-events/manual_event_en.json
fixtures/canonical-inputs/gmail_task_zh.json
fixtures/work-item-drafts/task_with_deadline.json
fixtures/work-item-drafts/event_with_start_end.json
fixtures/calendars/busy_blocks_week.json
fixtures/scheduler/options_simple.json
```

## 10.3 Every agent-generated object must be traceable

For MVP and beyond:

```text
WorkItemDraft.evidence[] required
WorkItemDraft.traceability required
ConfirmedWorkItem.provenance required
ScheduleBlock.reason_codes required
ConstraintRule.provenance required
LogEvent.stage required
```

## 10.4 UI should be conservative by default

Default behaviors:

```text
Generate draft automatically: yes
Create task/event automatically: no
Confirm hard constraints automatically: no
Schedule automatically: no
Publish externally automatically: no
Activate Preference Chat rule before confirm: no
Activate Preference Chat rule after confirm: yes
```

---

# 11. Suggested First 10 Agent Tasks

If a coding agent needs a starting queue, use this order:

1. `MVP-E0-T001` Create monorepo.
2. `MVP-E1-T001` FastAPI skeleton.
3. `MVP-E1-T002` SQLite DB and migration.
4. `MVP-E0-T002` Shared schemas.
5. `MVP-E2-T001` CanonicalInput API.
6. `MVP-E2-T002` WorkItemDraft API.
7. `MVP-E2-T003` ConfirmedWorkItem API.
8. `MVP-E3-T001` ModelRouter mock provider.
9. `MVP-E3-T002` Manual input analyze to draft.
10. `MVP-E4-T001` Web App shell.

After that, parallelize:

```text
frontend-agent → Calendar/Inbox/Drawers
scheduler-agent → Greedy scheduler
core-agent → Settings/Logs
ai-agent → Preference Chat mock
frontend-agent/docs-agent → i18n/tooltips/manual
```

---

# 12. Open Implementation Parameters

这些不是产品方向决策，只是实施过程中可以调整的参数。

| 参数 | 默认建议 | 何时可调整 |
|---|---|---|
| Frontend calendar library | FullCalendar | 如果 task lane 自定义困难，可换 Schedule-X 或自研 grid |
| Backend ORM | SQLModel | 如果 migration 或 typing 不顺，可用 SQLAlchemy 2.0 |
| Scheduler MVP | Greedy | v0.1/v1.0 可加入 OR-Tools |
| Model default | mock + Ollama optional | 开发机有模型后可启用真实模型 |
| Tauri timing | v0.1 required | MVP 可先 browser dev server |
| SQLCipher timing | v1.0 required | v0.1 可作为 optional experimental |
| Gmail polling strategy | recent N + dedupe | 后续升级 historyId incremental |
| Mobile client | v0.2 responsive web | native mobile future |

---

# 13. Definition of MVP Done in Plain Language

MVP 完成时，应该可以现场演示以下脚本：

1. 打开 TaskOS。
2. 进入 Calendar。
3. 点击 Capture，粘贴一条中文任务消息。
4. 系统生成 draft，Inbox badge 增加。
5. 打开 Inbox，看到 AI 生成的 task 草稿。
6. 修改 deadline 或 duration。
7. 点击 Confirm as Task。
8. 回到 Calendar，在 deadline 当天的 task lane 看到该 task。
9. 点击 task 打开 drawer。
10. 点击 Schedule。
11. 看到三个候选时间。
12. 选择一个。
13. Calendar 中出现 scheduled task block。
14. 打开 Logs，看到从 capture 到 schedule 的每个 pipeline event。
15. 打开 Settings，关闭 auto_generate_drafts。
16. 再粘贴一条消息，确认不会自动生成 draft。
17. 切换 UI language 到 English，主导航和按钮变成英文。
18. 打开 Manual Book API，能读取 index。

如果这个 demo 顺利，MVP 就达到了目的。

---

# 14. Changelog Template for Future Roadmap Updates

后续每次调整 roadmap，按此格式追加：

```text
## YYYY-MM-DD Roadmap Update

Changed:
- ...

Added:
- ...

Removed:
- ...

Decision owner:
- user / agent / implementation finding

Impact:
- MVP / v0.1 / v0.2 / v1.0 / future
```
