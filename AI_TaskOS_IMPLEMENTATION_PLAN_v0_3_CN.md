---
title: AI TaskOS Implementation Plan
version: 0.3.0
status: revision-locked-for-implementation
language: zh-CN
primary_audience: coding agents, product implementers, future maintenance agents
created_at: 2026-07-07
supersedes: AI_TaskOS_AGENT_IMPLEMENTATION_PLAN.md v0.1.0
---

# AI TaskOS：Personal Hub + Modular Sources + Calendar-First UI 实施计划

> 本文是给编码 Agent 和后续维护 Agent 读取的执行规格。它不是市场介绍，也不是概念草图。除非本文件明确标记为「可调参数」，否则实现应按本文中的实体、流程、默认值、页面结构和安全边界执行。

## 0. 本版本已锁定的产品决策

本版本将前面讨论过的产品、平台、UI、自动化、语言和手册要求合并为一个实现基线。

### 0.1 平台决策

- 默认采用 **Personal Hub 模式**。
- TaskOS 不依赖中心化运营服务器。
- 数据默认 local to user，存储在用户自己的 Personal Hub 设备上。
- MVP/v0.1 支持单设备 localhost。
- v0.2 之前支持同一局域网内访问 Personal Hub。
- v1.0 之前可选加入 Tailscale Serve / WireGuard / Cloudflare Tunnel。
- v1.0 之后可选加入公网 IP、自定义域名或 BYO server advanced mode。
- v1.0 之前所有 source 接入采用 **polling first, webhook optional**。
- 不要求用户在 MVP/v0.2 搭建公网服务器，不要求 public IP。

### 0.2 UI 决策

- 主界面是 **Calendar**，类似 Google Calendar。
- `Event` 和 `Task` 在同一个 Calendar 上展示。
- `Event` 显示为具体时间块。
- `Task` 显示在 deadline 当天的独立 task lane 中。
- 没有 deadline 的 task 显示在左侧 `Unscheduled / Backlog` rail 中。
- Task 被安排进日程时创建 `ScheduleBlock`，不把 Task 本体转换成 Event。
- 每个 event/task/calendar block 在日历上只显示缩略信息。
- 点击任何日历项后打开简洁 overlay/drawer 展示全部信息。
- `Inbox` 是独立页面，用于审阅新生成的 `WorkItemDraft`。
- `Preference Chat` 是独立页面。
- `Sources`、`Rules`、`Models` 合并进一个大页面：`Control Center`。
- `Settings` 和 `Logs` 是小图标入口，点击后打开 overlay/drawer。
- App 从第一天开始原生适配中文和 English。

### 0.3 Source 决策

v1.0 之前 UI 只实现以下来源配置：

- Gmail
- Outlook Mail
- Slack
- Calendar Sources，第一版从 Google Calendar 开始

但内部架构必须允许模块化添加任意新来源。

Calendar sources 可以直接同步 event 和 task 进 TaskOS。设置项 `auto_import_calendar_items` 默认开启：

- 开启时：calendar source 中的 event/task 直接成为 TaskOS 中的正式 `ConfirmedWorkItem`。
- 关闭时：calendar source 中的每一项先进入 `Inbox`，经过用户确认后才成为正式 `ConfirmedWorkItem`。

### 0.4 自动化决策

所有自动行为都必须能在设置中开关，用户可以逐步找到自己的舒适区。

默认保守策略：

- 自动从 connected sources 生成 draft：开启。
- 自动创建正式 task/event：关闭，必须用户确认。
- hard constraint 生效前：必须用户确认。
- dependency 生效前：必须用户确认。
- 写入外部 calendar 前：必须用户确认。
- confirmed task 自动安排日程：默认关闭。
- calendar source 自动导入：默认开启。
- Preference Chat 生成的 rule：confirm 前不激活，confirm 后默认激活。

### 0.5 Notification 决策

`Review Inbox` 不默认强打断用户。强提醒行为由 `NotificationRule` 控制。用户可以按以下维度自由配置：

- source
- priority
- deadline 远近
- draft type
- confidence
- quiet hours
- reminder channel

### 0.6 语言决策

- UI 支持 `zh-CN` 与 `en-US`。
- 语言系统应可拓展，未来通过 MR 添加新 locale。
- Agent 用户可见输出语言默认 **跟随 source language**。
- 设置中提供以下选项：
  - follow_source_language
  - follow_ui_language
  - fixed_language
  - bilingual
- Task title language 单独可配置，默认保留 source language。

### 0.7 User Manual 决策

计划中必须新增一个完整的 **Agent-Readable User Manual Book** 模块。该 manual 用于让未来的帮助 Agent 快速检索高级功能位置、设置路径、默认值、注意事项和操作步骤。Manual 采用模块化结构，包含完整 index，支持后续版本迭代持续扩展。

---

## 1. 不可破坏的产品不变量

实现必须持续满足以下不变量。

### 1.1 Source 与核心 pipeline 隔离

- 所有来源都只能输出 `RawSourceEvent` 或 `CanonicalInput`。
- Source connector 不能直接创建 task、event、rule、calendar event 或 schedule block。
- Core pipeline 只消费标准化的 `CanonicalInput`。
- 核心业务代码不得出现 `if provider == "gmail"` 这类分支。来源差异必须在 connector 层和 capability manifest 中处理。

### 1.2 人工确认边界

- `WorkItemDraft` 不是正式承诺。
- 只有用户确认后的 `ConfirmedWorkItem` 才能进入正式 task/event graph。
- AI 可以提出 hard constraint draft，但不能让它直接成为 hard constraint。
- AI 可以提出 dependency draft，但不能让它直接成为 hard dependency。
- AI 可以提出 schedule option，但不能默认发布到外部 calendar。
- Preference Chat 只能生成 `ConstraintRuleDraft`；用户 confirm 后才进入 active rule store。

### 1.3 Task / Event 建模边界

- `TaskWorkItem` 表示有待办动作、deadline、duration、dependency、priority，但不天然占用具体时间块。
- `EventWorkItem` 表示固定 start/end 时间承诺，天然占用 calendar 时间。
- Task 被安排到 calendar 时创建 `ScheduleBlock`。
- `ScheduleBlock` 可以发布为外部 calendar event，但 Task 本体仍保持 Task 类型。
- 外部 calendar 同步进来的 event 默认 locked，作为 busy block 参与调度。

### 1.4 可追溯性

每个 `WorkItemDraft` 与 `ConfirmedWorkItem` 必须保留 source provenance：

- source connector
- source account
- source label
- sender / organizer
- occurred_at
- raw text snapshot
- normalized text
- deep link / hyperlink，如来源支持
- visibility metadata
- evidence snippets

没有 hyperlink 的来源仍然可以生成任务，但必须标记 `traceability_level = text_only | manual | partial`。

### 1.5 数据和隐私

- 默认不经过中心化运营服务器。
- OAuth token、API key、connector secret 不得写入 SQLite、日志、前端 localStorage 或 Git。
- Secrets 存 OS credential store，并在 DB 中只保存 secret reference：
  macOS 使用 Keychain，Windows 使用 Credential Manager，Linux 使用 Secret Service
  backend（例如 GNOME Keyring / KWallet）。测试环境之外不得 fallback 到 memory。
- External source content 是不可信输入，不能修改 system prompt，不能获得工具权限。
- 默认本地模型优先；外部模型 API 必须由用户明确开启。
- Debug bundle 默认 redacted，不包含 raw message text、tokens 或个人敏感信息。

---

## 2. 目标版本范围

### 2.1 MVP / v0.1

目标：单设备完整闭环。

必须实现：

- Tauri desktop shell。
- React/TypeScript web UI。
- Local Core Service。
- 本地 SQLite vault。
- Calendar 主页面。
- Task deadline lane。
- Event time block 展示。
- Task/Event detail overlay。
- Inbox 草稿确认页面。
- Control Center shell。
- Preference Chat shell。
- Settings drawer。
- Logs drawer。
- Gmail polling source。
- Google Calendar source。
- Manual WorkItem creation。
- WorkItemDraft review。
- ConfirmedWorkItem store。
- Basic `schedule_one_task`。
- Calendar source `auto_import_calendar_items` 设置。
- 中文/English i18n foundation。
- Help tooltip registry foundation。
- Agent-readable manual book skeleton。

### 2.2 v0.2

目标：局域网 Personal Hub。

必须实现：

- Personal Hub mode over LAN。
- Device pairing。
- 多客户端同 Wi-Fi 访问。
- Outlook Mail source。
- Slack polling source。
- Calendar source conflict handling first version。
- Rule compiler 实用版。
- Active rules 页面。
- Model routing settings。
- NotificationRule 配置。
- Rich pipeline logs。
- More complete schedule options。
- Mobile responsive UI。

### 2.3 v1.0 之前

目标：远程访问可选、source 和自动化稳定化。

必须实现或准备：

- Tailscale Serve optional。
- WireGuard optional。
- Cloudflare Tunnel optional。
- Webhook optional。
- More stable polling。
- Full connector capability manifest。
- Advanced automation toggles。
- More model presets。
- Full manual book v1。
- Stronger review UI。
- Calendar publish conflict recovery。

### 2.4 v1.0 之后

可选方向：

- Public IP / custom domain optional。
- BYO server advanced mode。
- MCP connector framework。
- WeChat manual/import connector。
- Feishu / DingTalk / Teams connectors。
- Encrypted operation-log sync exploration。
- Rust/Go core module migration。
- Native mobile shell。

---

## 3. 高层架构

### 3.1 Personal Hub 架构

```text
┌──────────────────────────────────────────────────────────────┐
│                         Clients                              │
│                                                              │
│  Tauri Desktop   LAN Browser   Mobile Web   Future Native    │
└───────────────┬───────────────┬───────────────┬──────────────┘
                │               │               │
                └───────────────┴───────────────┘
                                │
                         localhost / LAN
                                │
┌──────────────────────────────────────────────────────────────┐
│                    TaskOS Personal Hub                       │
│                                                              │
│  API Gateway / WebSocket                                     │
│  Device Pairing / Local Auth                                 │
│  Connector Manager                                           │
│  CanonicalInput Normalizer                                   │
│  Input QA                                                    │
│  Candidate Pipeline                                          │
│  ModelRouter                                                 │
│  Draft Review State                                          │
│  WorkItem Store                                              │
│  ConstraintRule Store                                        │
│  NotificationRule Engine                                     │
│  Scheduler                                                   │
│  Calendar Import / Publish                                   │
│  Settings / Help / Logs                                      │
└───────────────────────┬──────────────────────────────────────┘
                        │
┌───────────────────────┴──────────────────────────────────────┐
│                       Local Vault                            │
│                                                              │
│  SQLite / future SQLCipher                                   │
│  Raw source snapshots                                        │
│  Attachments metadata                                        │
│  Operation logs                                              │
│  Manual book index                                           │
│  Model cache references                                      │
│  Secrets via OS credential-store reference only              │
└──────────────────────────────────────────────────────────────┘
```

### 3.2 MVP 技术栈

| 层 | MVP 技术 | 长期方向 |
|---|---|---|
| Desktop shell | Tauri 2 on macOS / Windows / Linux | Tauri continues |
| Frontend | React + TypeScript + Vite | Same |
| UI state | TanStack Query + Zustand | Same |
| Forms | React Hook Form + Zod | Same |
| Core API | Python + FastAPI | Rust/Go may absorb stable modules |
| Background jobs | Python async workers + SQLite outbox | Dedicated job runner if needed |
| Database | SQLite WAL | SQLCipher for encrypted vault |
| Schema | Pydantic v2 + JSON Schema | Same |
| API client | OpenAPI generated TS client | Same |
| Scheduler | deterministic Python heuristic first; OR-Tools only after three-OS install verification | OR-Tools / Rust/Go wrapper if needed |
| Models | Ollama adapter first | Ollama / vLLM / SGLang / OpenAI-compatible adapters |
| Secrets | OS credential store: macOS Keychain / Windows Credential Manager / Linux Secret Service | Same |
| Tests | pytest, Vitest, Playwright | Same |

### 3.2.1 三大桌面 OS 兼容性基线

所有 MVP/v0.1 以后进入必需路径的技术栈，必须能在 macOS、Windows、Linux
三大桌面 OS 上安装、运行、测试和打包。平台专属实现可以不同，但产品能力不能只
在一个 OS 上成立。

Desktop release baseline：

| OS | Desktop artifact | Secrets backend | 运行时依赖 |
|---|---|---|---|
| macOS | `.app`, `.dmg` | Keychain | Xcode Command Line Tools, WebKit via system WebView |
| Windows | NSIS `.exe`, MSI `.msi` | Credential Manager | Microsoft C++ Build Tools, Edge WebView2 |
| Linux | AppImage, `.deb`, `.rpm` | Secret Service | WebKitGTK 4.1, OpenSSL, appindicator, librsvg, distro packaging tools |

Release verification rule：

- `pnpm build:desktop:macos` 必须在 macOS runner/机器上通过。
- `pnpm build:desktop:windows` 必须在 Windows runner/VM 上通过。
- `pnpm build:desktop:linux` 必须在 Linux runner/VM 上通过。
- “配置已存在”只能标记为 implementation-ready；只有对应 OS 上完成 build + launch
  smoke 后，才能标记为 release-verified。
- 新增 native 依赖（SQLCipher、OR-Tools、通知库、系统托盘、文件监控、模型运行时等）
  必须同时记录三大 OS 的安装方式、失败模式、CI/VM 验证命令和 fallback。

Cross-OS stack audit checklist：

- Package management：`pnpm` scripts 是跨 OS canonical entrypoint；Makefile/justfile 只能是
  convenience wrapper，Windows 用户不能被要求安装 POSIX make 才能运行产品。
- Bundled Core：desktop release 不得复用某个 OS 生成的 `.venv`。Python runtime、
  virtualenv、native wheels、resource paths 必须在目标 OS/arch 上构建和验证。
- Local vault：明确 dev/prod path precedence：`TASKOS_DB_PATH` > `TASKOS_VAULT_DIR` >
  OS app-data directory > repo-local `.local` dev default；Windows 使用 `%APPDATA%`，
  Linux 遵守 XDG data directory。
- Localhost：Core port、Web dev port、IPv4/IPv6、firewall prompt、CORS allowlist、port
  conflict handling 和 app exit/daemon 行为必须在三大 OS 上定义。
- LAN Hub：v0.2 的 discovery/pairing 必须处理 mDNS/Bonjour 可用性、多网卡选择、
  OS firewall、TLS/self-signed cert、client credential storage。
- Notifications：NotificationRule 输出需要映射到 macOS Notification Center、
  Windows notifications、Linux DBus/libnotify，并定义 DND/quiet-hours fallback。
- Native dependencies：SQLCipher、OR-Tools、文件监控、系统托盘等只有在 macOS
  arm64/x64、Windows x64、Linux x64 wheel/build 路径验证后，才能成为 required。
- Model runtime：Ollama 是默认本地 runtime；vLLM/SGLang 必须作为 platform/accelerator
  specific adapter 处理，记录 CPU/GPU/Metal/CUDA 支持矩阵和 cache path。
- Export/import/debug bundle：文件选择器、临时目录、路径 redaction、文件名规则、
  Windows path separator / long-path 行为必须写入验收。

### 3.3 本地网络访问

MVP：

```text
Tauri app launches Local Core on 127.0.0.1.
Only same device can access.
```

v0.2：

```text
User explicitly enables Personal Hub LAN mode.
Hub advertises LAN address.
Client pairs with QR code or pairing code.
Client receives device credential.
All mutating API calls require authenticated device session.
```

安全要求：

- LAN mode 默认关闭。
- 开启 LAN mode 时必须显示隐私说明。
- Device pairing token 必须短期有效。
- 每个 device 有独立权限。
- Settings 中可以 revoke device。
- Logs 记录 device login、failed login、permission denied。

---

## 4. 核心实体和数据契约

所有后端实体必须由 Pydantic model 定义，并生成 JSON Schema 和 TypeScript 类型。前端不得手写重复 DTO。

### 4.1 RawSourceEvent

未标准化的来源原始事件。

```json
{
  "raw_event_id": "uuid",
  "connector_instance_id": "gmail:personal:001",
  "provider": "gmail",
  "provider_event_id": "1789abc",
  "provider_revision": "history-123",
  "captured_at": "2026-07-07T10:00:00Z",
  "raw_payload_ref": "raw/gmail/uuid.json.enc",
  "payload_hash": "sha256:...",
  "ingest_status": "captured"
}
```

规则：

- `RawSourceEvent` 可以重复到达。
- 必须通过 `payload_hash` 和 provider identifiers 去重。
- 不给 Candidate Pipeline 直接消费。

### 4.2 CanonicalInput

所有来源都标准化成该格式。核心 pipeline 只消费它。

```json
{
  "schema_version": "0.3",
  "input_id": "uuid",
  "source": {
    "connector_id": "gmail",
    "connector_instance_id": "gmail:personal:001",
    "account_id": "user@gmail.com",
    "provider": "gmail",
    "source_type": "email",
    "capture_mode": "polling",
    "provider_event_id": "1789abc",
    "provider_revision": "history-123"
  },
  "visibility": {
    "text_fidelity": "full_text",
    "thread_fidelity": "partial_thread",
    "identity_fidelity": "strong",
    "time_fidelity": "exact",
    "deep_link_available": true,
    "raw_payload_available": true,
    "traceability_level": "full",
    "limitations": []
  },
  "content": {
    "normalized_text": "请周五前把 A 客户报价方案发我，预计需要两小时。",
    "raw_text_snapshot": "请周五前把 A 客户报价方案发我，预计需要两小时。",
    "language": "zh-CN",
    "content_format": "plain_text"
  },
  "source_identity": {
    "sender_display_name": "张三",
    "sender_id": "zhangsan@example.com",
    "recipients": ["me@example.com"],
    "is_directed_to_user": true
  },
  "time": {
    "occurred_at": "2026-07-07T09:30:00+08:00",
    "received_at": "2026-07-07T09:30:05+08:00",
    "timezone": "Asia/Shanghai"
  },
  "thread": {
    "thread_id": "thread-abc",
    "thread_title": "A 客户报价",
    "previous_messages": []
  },
  "attachments": [],
  "traceability": {
    "deep_link": "https://mail.google.com/...",
    "source_label": "Gmail / 张三 / A 客户报价",
    "raw_snapshot_ref": "raw_source_events/uuid",
    "evidence_available": true
  }
}
```

### 4.3 WorkItemDraft

AI 或 calendar import 生成的待确认草稿。可能是 task，也可能是 event。

```json
{
  "draft_id": "uuid",
  "source_input_ids": ["uuid"],
  "candidate_kind": "task",
  "candidate_type": "new_item",
  "status": "pending_review",
  "item_kind": {
    "value": "task",
    "confidence": 0.81,
    "inference": "derived",
    "evidence_ids": ["ev-kind-1"]
  },
  "title": {
    "value": "给 A 客户补一版报价方案",
    "confidence": 0.86,
    "inference": "derived",
    "evidence_ids": ["ev-title-1"]
  },
  "project": {
    "value": "A 客户项目",
    "confidence": 0.72,
    "inference": "derived",
    "evidence_ids": ["ev-project-1"]
  },
  "requester": {
    "value": "张三",
    "confidence": 0.95,
    "inference": "explicit",
    "evidence_ids": ["ev-requester-1"]
  },
  "time": {
    "start_at": null,
    "end_at": null,
    "hard_deadline": {
      "value": "2026-07-10T18:00:00+08:00",
      "confidence": 0.8,
      "inference": "derived",
      "evidence_ids": ["ev-deadline-1"]
    },
    "soft_deadline": null,
    "preferred_windows": []
  },
  "duration": {
    "estimated_min": 90,
    "estimated_max": 150,
    "splittable": false,
    "min_chunk_min": 60,
    "confidence": 0.55
  },
  "constraints": {
    "hard_drafts": [],
    "soft_drafts": [
      {
        "type": "project_priority_delta",
        "value": 20,
        "source": "active_user_rule",
        "rule_id": "uuid"
      }
    ]
  },
  "dependencies": [
    {
      "type": "waiting_for",
      "target": "李四确认成本表",
      "strength": "soft_draft",
      "confidence": 0.68,
      "evidence_ids": ["ev-dep-1"]
    }
  ],
  "priority": {
    "base_score": 65,
    "adjusted_score": 85,
    "confidence": 0.61,
    "reason_codes": ["deadline_within_week", "project_priority_adjustment"]
  },
  "evidence": [
    {
      "evidence_id": "ev-deadline-1",
      "source_input_id": "uuid",
      "quote": "周五前把 A 客户报价方案发我",
      "deep_link": "https://mail.google.com/..."
    }
  ],
  "traceability": {
    "source_label": "Gmail / 张三 / A 客户报价",
    "raw_text_snapshot": "请周五前把 A 客户报价方案发我，预计需要两小时。",
    "deep_link": "https://mail.google.com/...",
    "traceability_level": "full"
  }
}
```

### 4.4 ConfirmedWorkItem

用户确认后的正式实体。

```json
{
  "work_item_id": "uuid",
  "kind": "task",
  "title": "给 A 客户补一版报价方案",
  "project_id": "uuid",
  "status": "ready",
  "hard_deadline": "2026-07-10T18:00:00+08:00",
  "soft_deadline": null,
  "start_at": null,
  "end_at": null,
  "estimated_duration_min": 120,
  "splittable": false,
  "min_chunk_min": 60,
  "base_priority": 72,
  "dependencies": [],
  "confirmed_constraints": {
    "hard": [],
    "soft": []
  },
  "source_input_ids": ["uuid"],
  "source_provenance": {
    "source_label": "Gmail / 张三 / A 客户报价",
    "raw_text_snapshot": "请周五前把 A 客户报价方案发我，预计需要两小时。",
    "deep_link": "https://mail.google.com/...",
    "traceability_level": "full"
  },
  "created_from_draft_id": "uuid",
  "user_edit_summary": []
}
```

`kind = event` 时必须具备 `start_at` 和 `end_at`。

### 4.5 ScheduleBlock

Task 被安排进日程后生成的执行块。

```json
{
  "schedule_block_id": "uuid",
  "work_item_id": "uuid-task",
  "block_kind": "scheduled_task",
  "start_at": "2026-07-08T10:00:00+08:00",
  "end_at": "2026-07-08T11:30:00+08:00",
  "locked": false,
  "schedule_version_id": "uuid",
  "reason_codes": [
    "before_hard_deadline",
    "matches_deep_work_window",
    "does_not_move_existing_blocks"
  ],
  "published_calendar_event_id": null
}
```

### 4.6 ExternalCalendarItem

从 calendar source 读取的外部日历项。

```json
{
  "external_item_id": "uuid",
  "provider": "google_calendar",
  "calendar_id": "primary",
  "provider_event_id": "abc123",
  "kind": "event",
  "title": "客户需求会",
  "start_at": "2026-07-08T15:00:00+08:00",
  "end_at": "2026-07-08T16:00:00+08:00",
  "deep_link": "https://calendar.google.com/...",
  "source_revision": "etag-123",
  "import_status": "imported",
  "locked_by_default": true
}
```

### 4.7 ConstraintRule

Preference Chat 或手动配置生成的结构化规则。用户 confirm 后默认 active。

```json
{
  "rule_id": "uuid",
  "rule_type": "deep_work_window",
  "status": "active",
  "scope": {
    "projects": [],
    "task_types": ["deep_work", "proposal_writing"],
    "requesters": [],
    "tags": []
  },
  "time_pattern": {
    "days": ["mon", "tue", "wed", "thu", "fri"],
    "start": "09:00",
    "end": "11:00",
    "timezone": "local",
    "recurrence": "weekly"
  },
  "validity": {
    "starts_at": "2026-07-07",
    "expires_at": null
  },
  "effect": {
    "priority_delta": 0,
    "schedule_score_delta": 30,
    "avoid_score_delta": 0,
    "min_chunk_min": 90
  },
  "strength": "soft",
  "confidence": 0.86,
  "conflict_policy": "ask_user",
  "provenance": {
    "source": "preference_chat",
    "raw_text": "我上午 9 点到 11 点精力最高，尽量排深度工作。",
    "created_at": "2026-07-07T10:00:00+08:00"
  }
}
```

### 4.8 NotificationRule

强提醒配置也是 rules。

```json
{
  "notification_rule_id": "uuid",
  "status": "active",
  "name": "High priority urgent Gmail drafts",
  "scope": {
    "source_connector_ids": ["gmail"],
    "source_instance_ids": [],
    "priorities": ["P0", "P1"],
    "deadline_window": {
      "operator": "within",
      "duration_hours": 24
    },
    "draft_kinds": ["task", "event"],
    "minimum_confidence": 0.7
  },
  "trigger": {
    "event_type": "work_item_draft_created"
  },
  "delivery": {
    "badge": true,
    "toast": true,
    "sound": false,
    "modal": false,
    "push": false
  },
  "quiet_hours": {
    "enabled": true,
    "start": "22:00",
    "end": "08:00",
    "timezone": "local",
    "override_for_p0": true
  }
}
```

---

## 5. 标准 Pipeline

### 5.1 Message / Source Pipeline

```text
Source Plugin
  ↓
RawSourceEvent
  ↓
CanonicalInput Normalization
  ↓
Input QA / Visibility Annotation
  ↓
ModelRouter
  ↓
Candidate Detection
  ↓
WorkItemDraft Extraction
  ↓
Inbox Review
  ↓
ConfirmedWorkItem
  ↓
Calendar Display
  ↓
Optional Scheduling
  ↓
ScheduleBlock
  ↓
Optional Calendar Publish
```

### 5.2 Calendar Source Pipeline

```text
Google Calendar polling
  ↓
ExternalCalendarItem
  ↓
if auto_import_calendar_items = true:
    ConfirmedWorkItem
else:
    CalendarItemDraft
    ↓
    Inbox
    ↓
    User Confirm
    ↓
    ConfirmedWorkItem
```

### 5.3 Preference Chat Pipeline

```text
User Preference Chat
  ↓
Rule Compiler
  ↓
ConstraintRuleDraft
  ↓
User Confirm / Edit / Reject
  ↓
if confirmed:
    ConstraintRule(status=active)
else:
    no effect
```

### 5.4 Scheduling Pipeline

```text
User clicks Schedule / Confirm & Schedule / Optimize
  ↓
Scheduler reads:
  - ConfirmedWorkItems
  - External busy blocks
  - ScheduleBlocks
  - Active ConstraintRules
  - Notification/automation settings
  - Locked blocks
  ↓
Generate ScheduleOptions or ScheduleVersion diff
  ↓
User confirms option/diff
  ↓
Create or update ScheduleBlock
  ↓
Optional publish to external calendar
```

---

## 6. Source Connector Framework

### 6.1 Connector 不变量

Connector 只负责：

- 认证。
- polling / optional webhook。
- 获取原始数据。
- 标准化为 `CanonicalInput`。
- 标注 visibility / fidelity / limitations。
- 提供 source-specific config UI schema。
- 提供 health check。

Connector 不允许：

- 直接创建 task/event。
- 直接写 calendar。
- 直接激活 rule。
- 直接绕过 Inbox。

### 6.2 Connector Manifest

每个 connector 必须提供 manifest。

```json
{
  "connector_id": "gmail",
  "display_name": "Gmail",
  "category": "message",
  "auth_methods": ["oauth"],
  "capture_modes": ["polling"],
  "supports_deep_link": true,
  "supports_thread_context": true,
  "supports_sender_identity": true,
  "supports_attachments": true,
  "supports_realtime": false,
  "supports_webhook": "optional",
  "outputs": ["CanonicalInput"],
  "default_enabled": false,
  "ui_component": "GmailSourceConfig"
}
```

### 6.3 v1.0 前支持的 connectors

#### Gmail

UI 配置：

- Connect account。
- Re-authenticate。
- Include labels/folders。
- Exclude labels/folders。
- Fetch thread context。
- Max thread depth。
- Sender allowlist/blocklist。
- Ignore promotions/newsletters。
- Polling interval。
- Raw snapshot retention。

默认：

- polling first。
- 只读邮件内容。
- 不自动发送邮件。
- Draft 必须进 Inbox。

#### Outlook Mail

UI 与 Gmail 类似：

- Connect Microsoft account。
- Include folders。
- Exclude folders。
- Fetch conversation context。
- Polling interval。
- Token expiry status。

#### Slack

v0.2/v1.0 前范围：

- saved messages。
- direct mentions。
- DMs。
- selected channels。

默认不全量扫描所有 channel。

UI 配置：

- Connect workspace。
- Auth mode。
- Selected channels。
- DMs on/off。
- Mentions only on/off。
- Saved messages on/off。
- Thread depth。
- Backfill window。
- Polling interval。
- Rate limit status。

#### Google Calendar

UI 配置：

- Connect Google Calendar。
- Select calendars to read。
- Select calendars to write。
- Default TaskOS calendar。
- Auto import calendar events/tasks。
- Send calendar items to Inbox when auto import is off。
- Publish confirmed events。
- Publish scheduled task blocks。
- Ask before publishing。
- Conflict policy。

### 6.4 未来 connector 扩展

未来新增来源时，只需添加：

```text
connectors/<provider>/manifest.json
connectors/<provider>/adapter.py
connectors/<provider>/normalizer.py
connectors/<provider>/config_schema.json
frontend/components/sources/<Provider>Config.tsx
contract tests
manual section
localized strings
```

不得修改 Candidate Pipeline 的核心逻辑。

---

## 7. UI 架构

### 7.1 主导航

```text
Calendar
Inbox
Preference Chat
Control Center
```

右上角图标：

```text
Settings
Logs
```

### 7.2 Routes

```text
/
  Calendar

/inbox
  WorkItemDraft review

/preference-chat
  Preference Chat + generated rule drafts

/control-center
  Sources / Rules / Models

/settings-overlay
  Opened by icon; not a route-first page

/logs-overlay
  Opened by icon; not a route-first page
```

### 7.3 Calendar Page

Calendar 是默认首页。

布局：

```text
┌──────────────────────────────────────────────────────────────┐
│ Top Bar: Today / Back / Next / View / Search / Sync / Icons  │
├───────────────┬──────────────────────────────────────────────┤
│ Left Sidebar  │ Calendar Grid                                │
│               │                                              │
│ Mini Calendar │ Day / Week / Month / Agenda                  │
│ Calendars     │                                              │
│ Filters       │ Event blocks                                 │
│ Unscheduled   │ Deadline task lane                           │
│ Tasks         │ Scheduled task blocks                        │
└───────────────┴──────────────────────────────────────────────┘
```

Calendar 上展示：

- `EventWorkItem`: 固定时间事件。
- `TaskWorkItem`: deadline 当天 task lane。
- `ScheduleBlock`: task 的已安排执行时间块。
- `ExternalCalendarItem`: 外部 busy block。
- `ScheduleOption`: 调度候选预览。

#### Event 缩略

```text
客户需求会
15:00–16:00 · A客户
```

#### Task 缩略

```text
□ 发报价方案
P1 · due Fri
```

#### Scheduled Task Block 缩略

```text
写报价方案
90m · due Fri
```

### 7.4 Task lane 规则

- 有 deadline 的 task 显示在 deadline 当天的 task lane。
- 没有 deadline 的 task 显示在 left sidebar 的 `Unscheduled / Backlog`。
- 高优先级且即将到期的 task 同时可显示在 left sidebar 的 `Upcoming`。
- 已完成 task 默认隐藏，可通过 calendar 设置显示。

### 7.5 Detail Overlay / Drawer

点击任意 item 打开 overlay。桌面默认 right drawer，移动端默认 full-screen sheet。

#### Overlay 顶部

```text
[Task] 发 A 客户报价方案
A客户项目 · P1 · Due Fri 18:00
Source: Gmail / 张三
```

#### Task overlay 操作

- Mark done
- Schedule
- Reschedule
- Edit
- Open source
- More

#### Event overlay 操作

- Edit
- Open source
- Open calendar
- Lock / Unlock
- More

#### Draft overlay 操作

- Confirm as Task
- Confirm as Event
- Confirm & Schedule
- Ignore
- Ask agent again
- Use stronger model

#### Overlay 分区

默认展开：

- When
- Plan
- Source

默认折叠：

- Constraints
- Dependencies
- Agent Notes
- History
- Pipeline Logs

### 7.6 Inbox Page

Inbox 是 `WorkItemDraft` 的人工确认页面。

布局：

```text
┌──────────────────────────────────────────────────────────────┐
│ Inbox                                                        │
├──────────────────┬────────────────────────┬─────────────────┤
│ Draft List        │ Draft Editor            │ Source Evidence │
│                   │                         │                 │
│ Pending           │ Type: Task/Event        │ Raw text        │
│ Needs attention   │ Title                   │ Deep link       │
│ Low confidence    │ Deadline / Start-End    │ Thread          │
│                   │ Duration                │ Confidence      │
│                   │ Constraints             │ Visibility      │
│                   │ Dependencies            │ Logs            │
└──────────────────┴────────────────────────┴─────────────────┘
```

操作：

- Confirm as Task
- Confirm as Event
- Confirm & Schedule
- Send to Backlog
- Edit then Confirm
- Split
- Merge with existing item
- Ignore
- Ask agent to re-analyze
- Use stronger model

### 7.7 Control Center

`Sources`、`Rules`、`Models` 合并在 Control Center。

```text
┌──────────────────────────────────────────────────────────────┐
│ Control Center                                               │
├───────────────┬──────────────────────────────────────────────┤
│ Sources       │ Selected category content                    │
│ Rules         │                                              │
│ Models        │                                              │
└───────────────┴──────────────────────────────────────────────┘
```

### 7.8 Preference Chat Page

```text
┌──────────────────────────────────────────────────────────────┐
│ Preference Chat                                              │
├───────────────────────────┬──────────────────────────────────┤
│ Chat                       │ Generated Rule Drafts            │
│                            │                                  │
│ 用户输入自然语言偏好         │ 待确认规则                         │
│                            │ 规则影响预览                       │
│                            │ Confirm / Edit / Reject          │
└───────────────────────────┴──────────────────────────────────┘
```

---

## 8. Settings Drawer

Settings 由小图标打开，采用 drawer/overlay。每一个可能不清楚、有歧义、影响较大的设置必须显示小问号图标。Hover 或点击问号显示帮助内容。

### 8.1 Settings sections

```text
General
Automation
Calendar
Data & Sync
Privacy
Advanced
```

### 8.2 General

设置：

- app_language
- agent_output_language_mode
- fixed_agent_output_language
- task_title_language_mode
- timezone
- date_format
- week_starts_on
- default_calendar_view
- theme

### 8.3 Automation

设置：

- auto_generate_drafts_from_sources
- auto_ignore_obvious_fyi
- auto_merge_obvious_duplicates
- ask_before_using_stronger_model
- require_confirmation_before_creating_work_item
- require_confirmation_before_hard_constraints
- require_confirmation_before_dependencies
- require_confirmation_before_calendar_publish
- auto_schedule_confirmed_tasks
- ask_before_scheduling
- ask_before_moving_existing_schedule_blocks
- allow_scheduler_to_move_unlocked_task_blocks
- allow_global_reoptimization
- show_schedule_diff_before_applying
- auto_import_calendar_items
- auto_publish_scheduled_task_blocks
- auto_publish_confirmed_events

### 8.4 Calendar

设置：

- working_hours
- default_task_duration
- default_event_duration
- default_deadline_time
- task_lane_display
- show_completed_tasks
- show_unscheduled_tasks
- event_locked_by_default
- task_blocks_locked_by_default
- meeting_buffer_before
- meeting_buffer_after

### 8.5 Data & Sync

设置：

- data_mode: this_device_only | personal_hub | connect_to_lan_hub
- hub_name
- lan_address
- device_pairing
- paired_devices
- device_permissions
- future_remote_access_placeholders

### 8.6 Privacy

设置：

- raw_text_snapshot_retention
- full_raw_payload_retention
- attachment_download_policy
- excluded_senders
- excluded_channels
- excluded_calendars
- redaction_rules
- local_only_model_mode
- allow_external_model_api
- delete_raw_snapshots
- export_data
- wipe_vault

### 8.7 Advanced

设置：

- developer_mode
- connector_plugin_directory
- webhook_optional_endpoint
- polling_intervals
- database_backup
- database_repair
- export_debug_bundle

---

## 9. Help Tooltip System

### 9.1 目标

对每一项表述可能不够详细、清晰或可能有歧义的设置，UI 必须显示一个小问号图标。用户 hover 或点击后看到额外解释。

此系统不是临时 tooltip，而是可版本化、可本地化、可被 manual 和帮助 Agent 复用的设置解释系统。

### 9.2 HelpTooltip 数据结构

```json
{
  "help_key": "settings.automation.auto_import_calendar_items",
  "setting_key": "auto_import_calendar_items",
  "title": {
    "zh-CN": "自动导入日历事项",
    "en-US": "Automatically import calendar items"
  },
  "short": {
    "zh-CN": "控制外部日历里的事项是否直接进入 TaskOS。",
    "en-US": "Controls whether items from connected calendars are added to TaskOS automatically."
  },
  "detail": {
    "zh-CN": "开启后，已连接的日历来源会把 event 和支持的 task 直接同步进 TaskOS，并创建正式的任务或事件。关闭后，这些日历事项会先进入 Inbox，等你确认或修改后才会成为正式任务或事件。",
    "en-US": "When enabled, connected calendar sources add events and supported tasks directly to TaskOS as confirmed work items. When disabled, imported calendar items first appear in Inbox for your review before they become tasks or events."
  },
  "default_value": true,
  "related_manual_ids": ["manual.calendar.auto_import_calendar_items"],
  "risk_level": "medium"
}
```

### 9.3 Tooltip 实现规则

- 每个 setting 在 schema 中必须有 `help_key`。
- 如果 setting 的行为会产生外部副作用，例如写 calendar、调用外部模型、启用 LAN 访问，则 `risk_level` 至少为 `medium`。
- `risk_level = high` 的 setting 必须使用更明显的 confirmation copy。
- Tooltip 文案必须走 i18n，不允许硬编码中文或英文。
- Manual index 应能通过 `help_key` 找到更完整教程。

### 9.4 关键设置 Tooltip 文案

#### auto_import_calendar_items

中文：

> 开启后，已连接的日历来源会把 event 和支持的 task 直接同步进 TaskOS，并创建正式任务或事件。关闭后，日历事项会先进入 Inbox，你确认或修改后才会成为正式任务或事件。

English:

> When enabled, connected calendar sources add events and supported tasks directly to TaskOS as confirmed work items. When disabled, imported calendar items first appear in Inbox for your review.

#### require_confirmation_before_calendar_publish

中文：

> 开启后，TaskOS 在向 Google Calendar 等外部日历写入事件或任务时间块前，会先请求你的确认。关闭后，符合自动发布规则的事项可能会直接写入外部日历。

#### auto_publish_scheduled_task_blocks

中文：

> 开启后，当一个 task 被安排成具体时间块时，TaskOS 可以把这个时间块发布到你选择的外部日历。建议在熟悉系统行为前保持关闭或与“发布前确认”一起使用。

#### auto_schedule_confirmed_tasks

中文：

> 开启后，新确认的 task 会自动请求排程。关闭后，task 只会进入任务列表，你可以手动点击“帮我安排日程”。

#### allow_scheduler_to_move_unlocked_task_blocks

中文：

> 开启后，重新优化日程时，调度器可以移动未锁定的 task 时间块。已锁定的事件和时间块不会被移动。

#### show_schedule_diff_before_applying

中文：

> 开启后，每次全局重排前都会先显示变化对比，例如哪些任务被移动、为什么移动、是否影响外部日历。建议保持开启。

#### agent_output_language_mode

中文：

> 控制 Agent 的用户可见解释使用什么语言。可以跟随消息来源语言、跟随界面语言、固定为某一种语言，或同时显示双语。

#### allow_external_model_api

中文：

> 开启后，TaskOS 可以在本地模型置信度不足或任务复杂时调用你配置的外部模型 API。外部 API 可能接收与任务相关的文本，请只在你信任该服务并了解隐私影响时开启。

#### local_only_model_mode

中文：

> 开启后，所有模型调用都限制在本地运行环境内。即使任务复杂或本地模型置信度较低，也不会调用外部模型 API。

#### personal_hub_lan_mode

中文：

> 开启后，同一局域网内经过配对的设备可以访问这台设备上的 TaskOS Hub。请只在你信任的网络中开启，并定期检查已配对设备。

#### notification_rules

中文：

> 通知规则决定哪些来源、优先级或 deadline 距离的事项会触发 badge、toast、声音、弹窗或推送。你可以为不同来源和紧急程度设置不同提醒强度。

---

## 10. Logs Drawer

Logs 由小图标打开。Logs 是一等公民，既给用户解释系统行为，也给开发者 debug。

### 10.1 Logs 分类

- Live events
- Errors
- Connector logs
- Agent logs
- Scheduler logs
- Calendar sync logs
- Notification logs
- Device pairing logs

### 10.2 LogEvent Schema

```json
{
  "log_id": "uuid",
  "timestamp": "2026-07-07T10:03:00+08:00",
  "severity": "info",
  "stage": "work_item_extraction",
  "source_id": "gmail",
  "input_id": "uuid",
  "draft_id": "uuid",
  "model_tier": "T2",
  "message_key": "logs.work_item_draft_created",
  "message_params": {
    "confidence": 0.84
  },
  "details": {
    "schema_valid": true,
    "latency_ms": 1320
  }
}
```

### 10.3 必须记录的事件

- connector polling started / completed / failed。
- auth token expired。
- CanonicalInput created。
- visibility downgraded。
- duplicate detected。
- model selected。
- model fallback triggered。
- schema validation failed。
- WorkItemDraft created。
- user confirmed draft。
- user edit diff。
- rule compiled。
- rule confirmed and activated。
- notification rule matched。
- scheduler feasible / infeasible。
- schedule option generated。
- calendar import succeeded / failed。
- calendar publish succeeded / failed。
- device paired / revoked。

### 10.4 Logs UI

- Filter by source。
- Filter by item。
- Filter by severity。
- Filter by pipeline stage。
- Search。
- Open related draft/task/event。
- Copy error。
- Export redacted debug bundle。
- Developer mode 展示 raw JSON。

---

## 11. Notification Rules

### 11.1 目标

新 draft 不默认强打断用户。强提醒由 rules 决定。用户可以按 source、priority、deadline 远近、confidence 等配置提醒方式。

### 11.2 默认通知规则

默认：

- 所有新 draft：Inbox badge。
- P1/P0 且 deadline 24 小时内：toast。
- token expired / connector broken：toast + Logs warning。
- calendar publish failed：toast。
- 不默认声音，不默认 modal。

### 11.3 Rule dimensions

NotificationRule 可以匹配：

- source connector。
- source instance。
- draft kind: task/event/update/cancellation。
- priority: P0/P1/P2/P3。
- deadline window: overdue, within 24h, within 3d, within 7d, no deadline。
- confidence threshold。
- requester。
- project。
- quiet hours。

Delivery channels：

- badge。
- toast。
- sound。
- modal。
- push，未来移动端。
- email，未来可选，不在 MVP。

### 11.4 UI

Notification Rules 放在 Settings > Automation，也可从 Control Center > Rules 显示高级规则列表。

UI 示例：

```text
When:
  Source is Gmail
  Priority is P0 or P1
  Deadline is within 24 hours
Then:
  Show badge
  Show toast
  Play sound: off
  Open modal: off
Quiet hours:
  22:00–08:00, except P0
```

---

## 12. Preference Chat 与 Rules

### 12.1 Preference Chat 支持的输入

用户可以输入各种影响理解、排序、排程的偏好：

- 项目优先级。
- 项目相对优先级。
- 高精力时间段。
- 低精力时间段。
- 深度工作时间段。
- 不可安排时间段。
- 任务类型偏好时间。
- minimum chunk。
- splitting policy。
- context switching preference。
- meeting buffer。
- 协作对象可用性。
- 临时规则和过期时间。

### 12.2 Rule Compiler 行为

- Rule Compiler 输出 `ConstraintRuleDraft`。
- Draft 必须在 Preference Chat 的右侧面板展示。
- 用户可以 Confirm/Edit/Reject。
- 用户 confirm 后，该 rule 默认进入 `active` 状态。
- Confirm 前绝不能影响 scheduler 或新任务生成。

### 12.3 Rule 类型

必须支持：

- `energy_window`
- `low_energy_window`
- `deep_work_window`
- `light_work_window`
- `unavailable_window`
- `project_priority_delta`
- `relative_project_priority`
- `requester_priority_delta`
- `temporary_priority_boost`
- `task_type_preferred_window`
- `task_type_avoid_window`
- `minimum_chunk_size`
- `splitting_policy`
- `batching_policy`
- `context_switch_penalty`
- `meeting_buffer`
- `person_unavailable`
- `collaboration_window`

### 12.4 Rules Subcategory

Control Center > Rules 显示：

- Active Rules。
- Draft Rules。
- Conflicting Rules。
- Expired Rules。
- Disabled Rules。
- Notification Rules。

每条 rule card：

- title。
- source。
- scope。
- strength: soft/hard。
- validity。
- active toggle。
- edit。
- view impact。

---

## 13. ModelRouter 与模型策略

### 13.1 原则

- Scheduler 不依赖 LLM。
- LLM 负责理解、抽取、规则编译和解释。
- 默认尽量用便宜、本地、小模型。
- 低置信度、高影响、复杂长上下文时升级到更强模型。
- 所有模型输出必须受 JSON Schema 约束。

### 13.2 模型层级

```text
T0: deterministic rules / parser / embeddings / solver
T1: micro local model, 0.8B–1.5B
T2: small local default model, 4B–9B
T3: medium reasoning fallback, 14B–32B
T4: strong cloud/server fallback, optional
T-Vision: screenshot/OCR model, optional
```

### 13.3 默认个人本地配置

- T1: MiniCPM5-1B 或 Qwen 0.8B 级模型。
- T2: Qwen 4B/9B、GLM 9B 等中文友好小模型。
- T3: DeepSeek-R1-Distill-Qwen 14B/32B 或同级推理 fallback。
- T4: 仅用户允许外部 API 后启用。
- T-Vision: 后续 OCR/截图来源再接入。

### 13.4 ModelRouter JobSpec

```json
{
  "job_type": "work_item_extraction",
  "input_length_tokens": 1200,
  "source_visibility": "full_text",
  "risk_level": "medium",
  "requires_reasoning": false,
  "requires_structured_output": true,
  "has_user_confirm_gate": true
}
```

输出：

```json
{
  "model_tier": "T2",
  "model_id": "local:qwen-small",
  "temperature": 0,
  "structured_output_schema": "WorkItemDraft.schema.json",
  "fallback_model_tier": "T3",
  "escalation_conditions": [
    "field_confidence.deadline < 0.6",
    "possible_dependency_detected",
    "source_visibility != full_text",
    "multiple_candidate_items_detected"
  ]
}
```

### 13.5 Models UI

Control Center > Models 显示 presets：

- Local Cheap。
- Balanced。
- Quality First。
- Manual。

Manual 模式展示：

- Candidate Detection Model。
- WorkItem Extraction Model。
- Preference Rule Compiler Model。
- Fallback Reasoning Model。
- Vision/OCR Model。
- Embedding Model。
- Model runner: Ollama / vLLM / SGLang / OpenAI-compatible endpoint。
- Allow cloud fallback。
- Cost budget。
- Escalation thresholds。

---

## 14. i18n 与语言系统

### 14.1 支持语言

初始支持：

- `zh-CN`
- `en-US`

未来新增语言必须通过 language registry 和 locale files，不得硬编码语言枚举。

### 14.2 Locale 文件结构

```text
frontend/src/i18n/locales/
  zh-CN.json
  en-US.json

manual/
  zh-CN/
  en-US/
```

所有 UI string 使用 key：

```text
calendar.today
inbox.confirm_as_task
sources.gmail.connected
rules.energy_window
settings.automation.auto_import_calendar_items
help.settings.automation.auto_import_calendar_items.detail
```

### 14.3 Agent 输出语言设置

`agent_output_language_mode` 支持：

```text
follow_source_language
follow_ui_language
fixed_language
bilingual
```

默认：

```text
follow_source_language
```

含义：

- `follow_source_language`: 输入是中文就输出中文，输入是英文就输出英文。
- `follow_ui_language`: 无论 source language，Agent 解释都跟随 UI 语言。
- `fixed_language`: 始终输出用户指定语言。
- `bilingual`: 输出 UI language + source language，适合双语用户。

### 14.4 Task Title Language

`task_title_language_mode` 支持：

```text
keep_source_language
follow_ui_language
fixed_language
```

默认：

```text
keep_source_language
```

### 14.5 新增语言 MR 要求

新增语言必须包含：

- locale JSON。
- Settings help tooltips。
- User manual index titles。
- Manual core pages。
- Date/time formatting test。
- Agent language prompt fragment。
- Playwright smoke test。

---

## 15. Agent-Readable User Manual Book

### 15.1 目标

Manual 是给未来帮助 Agent、用户支持 Agent、内置帮助搜索和高级用户读取的完整使用手册。它必须详细到可以回答：

> 我想在 Inbox 里点 Confirm & Schedule 后，直接自动发布到 Google Calendar，这个功能在哪里打开？

Manual 应该通过 index 快速定位到设置路径、前置条件、步骤、风险和相关日志。

### 15.2 文件结构

```text
docs/user-manual/
  index.yaml
  zh-CN/
    00-overview.md
    01-core-concepts.md
    02-calendar.md
    03-inbox.md
    04-sources.md
    05-calendar-sources.md
    06-preference-chat.md
    07-rules.md
    08-models.md
    09-settings.md
    10-logs.md
    11-automation-recipes.md
    12-troubleshooting.md
    13-privacy-and-data.md
    14-advanced-hub-and-sync.md
  en-US/
    same structure
```

### 15.3 Manual Index Schema

`index.yaml` 必须机器可读。

```yaml
version: 0.3.0
locales:
  - zh-CN
  - en-US
sections:
  - id: manual.overview
    path:
      zh-CN: zh-CN/00-overview.md
      en-US: en-US/00-overview.md
    title:
      zh-CN: 总览
      en-US: Overview
    intents:
      - what is taskos
      - how does the app work
  - id: manual.calendar.auto_import_calendar_items
    path:
      zh-CN: zh-CN/05-calendar-sources.md#自动导入日历事项
      en-US: en-US/05-calendar-sources.md#automatically-import-calendar-items
    settings_keys:
      - auto_import_calendar_items
    routes:
      - /control-center?sources=calendar
      - settings:Automation.CalendarSync
    intents:
      - calendar items go directly into app
      - send calendar items to inbox first
      - auto import google calendar
  - id: manual.recipes.confirm_schedule_auto_publish_google_calendar
    path:
      zh-CN: zh-CN/11-automation-recipes.md#confirm--schedule-后自动发布到-google-calendar
      en-US: en-US/11-automation-recipes.md#auto-publish-to-google-calendar-after-confirm--schedule
    settings_keys:
      - require_confirmation_before_calendar_publish
      - auto_publish_scheduled_task_blocks
      - default_publish_calendar
    routes:
      - settings:Automation
      - control-center:Sources.GoogleCalendar
    intents:
      - confirm and schedule publish automatically
      - auto publish scheduled tasks to google calendar
      - don't ask before publishing calendar
```

### 15.4 Manual Page Frontmatter

每个 manual page 或 recipe 必须包含 frontmatter：

```yaml
---
id: manual.recipes.confirm_schedule_auto_publish_google_calendar
title: Confirm & Schedule 后自动发布到 Google Calendar
version_added: 0.3.0
last_verified: 0.3.0
audience: user-agent
settings_keys:
  - require_confirmation_before_calendar_publish
  - auto_publish_scheduled_task_blocks
  - default_publish_calendar
routes:
  - Settings > Automation
  - Control Center > Sources > Google Calendar
risk_level: high
---
```

### 15.5 Manual 核心目录

#### 00 Overview

- TaskOS 是什么。
- Personal Hub 是什么。
- 数据在哪里。
- 什么是 task/event/schedule block。
- 什么是 Inbox confirmation gate。

#### 01 Core Concepts

- WorkItem。
- Task。
- Event。
- ScheduleBlock。
- Source。
- CanonicalInput。
- Rule。
- ModelRouter。
- Calendar source。
- Traceability。

#### 02 Calendar

- Calendar 布局。
- Task lane。
- Event block。
- Scheduled task block。
- Unscheduled rail。
- 点击 overlay。
- Schedule/Reschedule。
- Optimize today/week。

#### 03 Inbox

- Draft 是什么。
- Confirm as Task。
- Confirm as Event。
- Confirm & Schedule。
- Split/Merge/Ignore。
- 查看 source evidence。
- Use stronger model。

#### 04 Sources

- Source 总览。
- Gmail。
- Outlook。
- Slack。
- Source visibility。
- Polling first。
- Token expiry。

#### 05 Calendar Sources

- Google Calendar 接入。
- Auto import calendar items。
- Calendar items to Inbox。
- External event locked。
- Publish scheduled task block。
- Conflict handling。

#### 06 Preference Chat

- 如何输入偏好。
- 规则草稿。
- Confirm 后激活。
- 高精力时间。
- 深度工作时间。
- 项目优先级。

#### 07 Rules

- Active rules。
- Draft rules。
- Notification rules。
- Soft vs hard。
- Rule conflicts。
- Disable/edit rules。

#### 08 Models

- Presets。
- Local Cheap。
- Balanced。
- Quality First。
- Manual。
- Stronger model fallback。
- External model API 风险。

#### 09 Settings

- General。
- Automation。
- Calendar。
- Data & Sync。
- Privacy。
- Advanced。
- 每个关键 setting 的解释。

#### 10 Logs

- Logs drawer。
- 错误筛选。
- Token expired。
- Schema validation failed。
- Calendar publish failed。
- Export redacted debug bundle。

#### 11 Automation Recipes

必须包含：

- Confirm & Schedule 后自动发布到 Google Calendar。
- 关闭 calendar source 自动导入，让日历项先进 Inbox。
- 为 Gmail P1 且 24 小时内截止的任务开启强提醒。
- 让 Agent 输出语言始终跟随 UI。
- 让 Agent 输出语言跟随 source。
- 让 Preference Chat 规则 confirm 后自动激活，默认行为说明。
- 开启本地-only 模型模式。
- 允许复杂任务调用外部模型 fallback。
- 让 scheduler 可以移动未锁定 task block。
- 关闭所有自动化，只保留手动确认。

#### 12 Troubleshooting

- Gmail token expired。
- Google Calendar publish failed。
- Slack rate limited。
- Draft 没有生成。
- Task 没有出现在 deadline lane。
- Scheduler 找不到可用时间。
- Rule 没有生效。
- 语言显示不符合预期。
- Hub 设备无法连接。

#### 13 Privacy and Data

- 本地数据。
- Raw snapshot 保存。
- 外部模型 API。
- Export。
- Wipe vault。
- Debug bundle redaction。

#### 14 Advanced Hub and Sync

- Personal Hub。
- LAN pairing。
- Device permissions。
- Tailscale/WireGuard/Cloudflare future optional。
- Public IP post-v1 optional。

### 15.6 示例 Manual Recipe

```markdown
---
id: manual.recipes.confirm_schedule_auto_publish_google_calendar
title: Confirm & Schedule 后自动发布到 Google Calendar
settings_keys:
  - auto_publish_scheduled_task_blocks
  - require_confirmation_before_calendar_publish
  - default_publish_calendar
risk_level: high
---

# Confirm & Schedule 后自动发布到 Google Calendar

## 适用场景

你希望在 Inbox 中点击 `Confirm & Schedule`，选择一个时间后，TaskOS 自动把生成的任务时间块发布到 Google Calendar，而不是每次再问你一次。

## 前置条件

1. 已连接 Google Calendar。
2. 已在 `Control Center > Sources > Google Calendar` 中选择可写入的默认日历。
3. 已了解该设置会让 TaskOS 写入外部日历。

## 设置路径

1. 点击右上角 `Settings` 图标。
2. 打开 `Automation`。
3. 找到 `Calendar Sync`。
4. 开启 `Auto publish scheduled task blocks`。
5. 关闭 `Require confirmation before calendar publish`。
6. 在 `Control Center > Sources > Google Calendar` 中确认 `Default publish calendar`。

## 效果

之后，当你在 Inbox 里确认一个 task 并安排时间后，TaskOS 会把对应 `ScheduleBlock` 自动发布到 Google Calendar。

## 建议

第一次使用时建议保留 `Require confirmation before calendar publish` 开启，确认系统行为符合预期后再关闭。
```

### 15.7 Manual 维护规则

任何新增 setting、source、rule type、model preset 或自动化行为，都必须同时更新：

- implementation plan schema。
- UI i18n strings。
- Help tooltip registry。
- User manual index。
- 至少一个 manual section 或 recipe。
- Playwright/help search smoke test。

---

## 16. API 设计

所有 API 返回 JSON，前端通过 OpenAPI generated client 访问。

### 16.1 Inputs

```http
GET /inputs
GET /inputs/{input_id}
GET /inputs/{input_id}/raw-summary
```

### 16.2 Drafts

```http
GET /drafts
GET /drafts/{draft_id}
PATCH /drafts/{draft_id}
POST /drafts/{draft_id}/confirm-task
POST /drafts/{draft_id}/confirm-event
POST /drafts/{draft_id}/confirm-and-schedule
POST /drafts/{draft_id}/ignore
POST /drafts/{draft_id}/split
POST /drafts/{draft_id}/merge
POST /drafts/{draft_id}/reanalyze
POST /drafts/{draft_id}/reanalyze-stronger-model
```

### 16.3 WorkItems

```http
GET /work-items
POST /work-items
GET /work-items/{id}
PATCH /work-items/{id}
POST /work-items/{id}/complete
POST /work-items/{id}/cancel
POST /work-items/{id}/schedule-options
POST /work-items/{id}/schedule
POST /work-items/{id}/unschedule
```

### 16.4 Calendar

```http
GET /calendar/range
GET /calendar/task-lane
GET /calendar/unscheduled
POST /calendar/optimize
POST /calendar/apply-schedule-version
POST /calendar/publish/{schedule_block_id}
```

### 16.5 Sources

```http
GET /sources/manifests
GET /sources/instances
POST /sources/{connector_id}/connect
PATCH /sources/instances/{id}
POST /sources/instances/{id}/pause
POST /sources/instances/{id}/resume
POST /sources/instances/{id}/test
GET /sources/instances/{id}/logs
```

### 16.6 Rules

```http
GET /rules
POST /rules
PATCH /rules/{rule_id}
POST /rules/{rule_id}/activate
POST /rules/{rule_id}/disable
DELETE /rules/{rule_id}
GET /rules/conflicts
```

### 16.7 Preference Chat

```http
GET /preference-chat/messages
POST /preference-chat/messages
GET /preference-chat/rule-drafts
POST /preference-chat/rule-drafts/{id}/confirm
PATCH /preference-chat/rule-drafts/{id}
POST /preference-chat/rule-drafts/{id}/reject
```

### 16.8 Settings / Help / Logs

```http
GET /settings
PATCH /settings
GET /help/tooltips
GET /help/tooltips/{help_key}
GET /manual/index
GET /manual/search?q=
GET /logs
GET /logs/{log_id}
POST /logs/export-debug-bundle
```

### 16.9 Devices

```http
GET /devices
POST /devices/pairing-code
POST /devices/pair
PATCH /devices/{device_id}
POST /devices/{device_id}/revoke
```

---

## 17. Database 初始表

MVP 可先使用 SQLite WAL；SQLCipher 加密在稳定化阶段加入，但 schema 应预留 vault encryption metadata。

核心表：

```text
raw_source_events
canonical_inputs
work_item_drafts
confirmed_work_items
work_item_evidence
schedule_blocks
schedule_versions
external_calendar_items
connector_manifests
connector_instances
constraint_rules
notification_rules
settings
help_tooltips
manual_index
log_events
device_sessions
device_permissions
model_router_policies
operation_outbox
```

### 17.1 关键索引

```text
canonical_inputs(provider, provider_event_id)
canonical_inputs(content_hash)
work_item_drafts(status, created_at)
confirmed_work_items(kind, status, hard_deadline)
schedule_blocks(start_at, end_at)
external_calendar_items(provider, provider_event_id)
constraint_rules(status, rule_type)
notification_rules(status)
log_events(timestamp, severity, stage)
```

### 17.2 Migration 规则

- 所有 schema 变更必须通过 Alembic migration。
- Migration 必须可重复测试。
- 不允许 silent destructive migration。
- Raw payload 和 source snapshot 的迁移要先备份或提供 repair path。

---

## 18. Calendar 与 Scheduler 实现

### 18.1 Display Semantics

Calendar query 应返回统一 view model：

```json
{
  "range_start": "2026-07-07T00:00:00+08:00",
  "range_end": "2026-07-14T00:00:00+08:00",
  "events": [],
  "tasks_by_deadline_day": {},
  "schedule_blocks": [],
  "external_busy_blocks": [],
  "unscheduled_tasks": []
}
```

### 18.2 schedule_one_task

默认行为：

- 尽量不移动其他任务。
- 优先找空档。
- 输出多个候选时间。
- 用户选一个后创建 ScheduleBlock。
- 不直接发布外部 calendar，除非 settings 明确允许。

### 18.3 global reoptimize

默认行为：

- 允许移动未锁定 task blocks。
- 不移动 locked events。
- 不移动 external calendar busy blocks。
- 先显示 schedule diff。
- 用户确认后应用。

### 18.4 Diff

Schedule diff 必须显示：

- 新增 block。
- 移动 block。
- 删除 block。
- 冲突。
- 每项变化原因。
- 是否会影响外部 calendar。

---

## 19. Automation Toggles 行为矩阵

| 行为 | 默认 | 设置键 | 说明 |
|---|---:|---|---|
| 来源自动生成 draft | on | auto_generate_drafts_from_sources | 只生成草稿，不创建正式事项 |
| 自动忽略明显 FYI | on | auto_ignore_obvious_fyi | 低风险，仍写 log |
| 自动合并明显重复 | on | auto_merge_obvious_duplicates | 需要保留 merge evidence |
| 创建正式 task/event 前确认 | on | require_confirmation_before_creating_work_item | 默认必须确认 |
| hard constraint 前确认 | on | require_confirmation_before_hard_constraints | 默认必须确认 |
| dependency 前确认 | on | require_confirmation_before_dependencies | 默认必须确认 |
| 发布外部 calendar 前确认 | on | require_confirmation_before_calendar_publish | 默认必须确认 |
| confirmed task 自动排程 | off | auto_schedule_confirmed_tasks | 默认手动点 Schedule |
| 允许移动未锁定 task block | on | allow_scheduler_to_move_unlocked_task_blocks | 只在 reoptimize 时 |
| 应用重排前显示 diff | on | show_schedule_diff_before_applying | 默认显示 |
| calendar source 自动导入 | on | auto_import_calendar_items | 默认直接导入正式 item |
| 自动发布 scheduled task blocks | off | auto_publish_scheduled_task_blocks | 高风险，默认关 |
| 自动发布 confirmed events | off | auto_publish_confirmed_events | 高风险，默认关 |

---

## 20. Security, Privacy, and Safety Gates

### 20.1 Tool Permission

Model output 不得直接调用工具。所有工具调用必须经过 deterministic policy gate。

### 20.2 Source Content Isolation

外部消息内容必须作为 data，而不是 instruction。

Prompt builder 必须清晰隔离：

```text
SYSTEM POLICY
USER PROFILE
ACTIVE RULES
SOURCE CONTENT AS UNTRUSTED DATA
OUTPUT JSON SCHEMA
```

### 20.3 Secrets

- OAuth refresh token 放 OS credential store。
- macOS backend 为 Keychain；Windows backend 为 Credential Manager；Linux backend
  为 Secret Service，要求已安装并解锁可用 backend。
- DB 存 secret reference。
- Logs 不记录 secret。
- Debug bundle 默认 redacted。

### 20.4 External Model API

- 默认关闭。
- 开启前显示 tooltip 和确认。
- 每次外部模型调用写 log。
- Local-only mode 优先级最高；开启后禁止任何外部模型 API。

---

## 21. Testing Strategy

### 21.1 Unit tests

- CanonicalInput normalizer。
- WorkItemDraft schema validation。
- Rule compiler schema validation。
- NotificationRule matching。
- Settings defaults。
- Help tooltip coverage。
- Language fallback。
- Scheduler hard constraint validation。

### 21.2 Contract tests

每个 connector 必须通过：

- manifest valid。
- config schema valid。
- fake polling returns RawSourceEvent。
- normalizer returns CanonicalInput。
- visibility metadata present。
- no direct task creation。

### 21.3 E2E tests

必须覆盖：

1. Gmail fake message -> CanonicalInput -> Draft -> Inbox -> Confirm as Task -> Calendar task lane。
2. Google Calendar fake event -> auto_import on -> Event appears on Calendar。
3. Google Calendar fake event -> auto_import off -> Inbox draft。
4. Preference Chat -> RuleDraft -> Confirm -> Active Rule。
5. Task -> Schedule -> ScheduleBlock appears。
6. Confirm & Schedule -> no auto publish by default。
7. Enable auto publish scheduled blocks -> Confirm & Schedule publishes。
8. Agent output language follows source language。
9. Settings tooltip exists for all ambiguous settings。
10. Logs show model selection and calendar publish failure。

### 21.4 Help and Manual tests

- Every setting with `requires_help = true` has tooltip in zh-CN and en-US。
- Every high-risk setting has related manual id。
- Manual index entries point to existing files。
- Manual search can find “Confirm & Schedule 自动发布 Google Calendar”。

---

## 22. Milestones

### M0: Repo and contracts

Deliverables：

- Monorepo scaffold。
- Pydantic schemas。
- OpenAPI generation。
- TS generated client。
- i18n foundation。
- settings schema。
- help tooltip schema。
- manual book skeleton。

### M1: Local Core and Calendar shell

Deliverables：

- Tauri launches Local Core。
- SQLite migrations。
- Calendar shell with mock data。
- Task lane。
- Detail overlay。
- Settings drawer。
- Logs drawer。

### M2: CanonicalInput and Inbox

Deliverables：

- Manual/fake source creates CanonicalInput。
- Candidate fake model creates WorkItemDraft。
- Inbox review UI。
- Confirm as Task/Event。
- ConfirmedWorkItem store。

### M3: Gmail source

Deliverables：

- Gmail connector UI。
- OAuth secret storage。
- Polling。
- Normalization。
- Draft generation。
- Logs。

### M4: Google Calendar source

Deliverables：

- Google Calendar connection。
- ExternalCalendarItem import。
- `auto_import_calendar_items` behavior。
- External event locked by default。
- TaskOS calendar publish primitive。

### M5: Scheduler

Deliverables：

- `schedule_one_task`。
- ScheduleOptions。
- ScheduleBlock display。
- Confirm & Schedule flow。
- No auto publish by default。
- Auto publish setting path。

### M6: Preference Chat and Rules

Deliverables：

- Preference Chat UI。
- Rule compiler adapter。
- RuleDraft review。
- Confirm -> active。
- Rules subcategory。
- Rule impact in scheduler。

### M7: ModelRouter and Models UI

Deliverables：

- Model presets。
- Stage-to-model routing。
- Fallback conditions。
- Stronger model reanalysis button。
- Logs for model selection。

### M8: Notification Rules

Deliverables：

- Default notification rules。
- Per-source/priority/deadline rules UI。
- Badge/toast behavior。
- Quiet hours。

### M9: Outlook and Slack

Deliverables：

- Outlook Mail connector。
- Slack polling connector。
- Capability manifest validation。
- Source-specific config UI。

### M10: Personal Hub LAN

Deliverables：

- Enable hub mode。
- Pair device with QR/code。
- LAN client access。
- Device permissions。
- Logs and revoke。

### M11: Manual and polish

Deliverables：

- Full zh-CN manual first pass。
- Full en-US manual first pass。
- Manual index search。
- Help tooltip coverage 100%。
- E2E help recipe test。

---

## 23. 已解决的原开放问题

此前余下决策全部按建议固化：

| 问题 | 决策 |
|---|---|
| Task lane 显示 | deadline 当天显示，同时 left sidebar 显示 upcoming/unscheduled |
| 无 deadline task | 放 Unscheduled / Backlog rail |
| 外部 calendar event 是否 locked | 默认 locked |
| Calendar imported task 是否直接进入正式 task | auto_import 开启时是；关闭时进 Inbox |
| Calendar 冲突谁赢 | external-origin event 默认 external wins；TaskOS-created block 默认 TaskOS wins；双改 ask user |
| Confirm & Schedule 是否直接发布外部日历 | 默认不直接发布；用户可在 Settings 中开启自动发布 |
| ScheduleBlock 默认是否 locked | 默认不 locked，但 reoptimize 前显示 diff；用户可改成默认 locked |
| Global reoptimize 入口 | Calendar 顶部 Optimize，不直接应用，先显示 diff |
| Review Inbox 强提醒 | 默认 badge/toast；用户可用 NotificationRule 按 source/priority/deadline 自定义 |
| Raw snapshot 保存策略 | raw text snapshot 随 confirmed item 长期保存；full raw payload 默认 30 天可配置 |
| 多设备权限 | Viewer / Reviewer / Editor / Admin |
| Preference Chat rule 激活 | confirm 前不激活；confirm 后默认 active |
| Models 暴露深度 | 默认 presets，Manual 模式才展示细项 |
| 中英文互操作 | Agent 输出默认跟随 source language，可选 UI/fixed/bilingual |
| v0.1 是否需要手机端 | 不强制；v0.2 加 LAN client/mobile responsive |
| Slack 接入深度 | saved messages, mentions, DMs, selected channels；不默认全量扫 |
| Gmail/Outlook 默认扫描范围 | inbox + selected labels/folders，排除 promotions/newsletters |
| Logs 细节 | Normal + Developer mode 双层 |
| 是否需要 Tasks 一级页 | 暂不需要；Calendar + sidebar + overlays |
| App 名称 | 内部继续使用 TaskOS |

---

## 24. 实施时仍可调的非产品参数

以下不是产品决策，不阻塞开发，可在实现中按测试结果调整：

- 默认 polling interval。
- 默认 task duration。
- 默认 deadline time。
- 默认 notification quiet hours。
- Schedule solver time limit。
- Schedule stability penalty 权重。
- 默认模型 ID。
- Calendar component 具体库。
- 是否在 v0.1 引入 SQLCipher 还是 v0.2 引入。
- LAN 模式的第一版 TLS/证书体验细节。

---

## 25. Coding Agent 执行纪律

1. 不要绕过 schema。
2. 不要让 connector 直接创建 work item。
3. 不要让 model 直接写 DB 或 calendar。
4. 不要跳过人工确认 gate。
5. 不要把 task 转成 event；task scheduling 创建 ScheduleBlock。
6. 不要把 source-specific 逻辑写进 core pipeline。
7. 不要在 UI 中硬编码中文/英文。
8. 不要新增 setting 而不新增 tooltip。
9. 不要新增高级功能而不更新 manual index。
10. 不要新增自动行为而不提供 settings 开关和 logs。
11. 不要新增外部副作用而不加 confirmation/policy gate。
12. 不要把 secrets 写入 DB/log/localStorage。

---

## 26. 第一条端到端验收链路

MVP 的第一条完整链路必须是：

```text
Fake Gmail message
  ↓
RawSourceEvent
  ↓
CanonicalInput
  ↓
WorkItemDraft
  ↓
Inbox
  ↓
User Confirm as Task
  ↓
ConfirmedWorkItem(kind=task)
  ↓
Calendar deadline task lane
  ↓
User clicks Schedule
  ↓
ScheduleOptions
  ↓
User selects one
  ↓
ScheduleBlock
  ↓
Calendar time block
  ↓
Logs contain every stage
```

第二条链路：

```text
Fake Google Calendar event
  ↓
ExternalCalendarItem
  ↓
if auto_import_calendar_items = true:
    ConfirmedWorkItem(kind=event)
    ↓
    Calendar event block locked by default
```

第三条链路：

```text
Preference Chat:
  “我上午 9 点到 11 点精力最高，尽量排深度工作。”
  ↓
ConstraintRuleDraft
  ↓
User Confirm
  ↓
ConstraintRule(status=active)
  ↓
Scheduler explanation references energy window
```
