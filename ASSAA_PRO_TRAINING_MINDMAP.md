# Clawith × ASSA Pro 培训思维导图

> 用于内部同事培训讲解，基于 Clawith 开源架构 + ASSA Pro 三层治理模块

---

## 一、项目定位

```
ASSA Pro = Clawith（多智能体协作平台）+ ASSA Pro AIGS（三层治理模块）

┌─────────────────────────────────────────────────┐
│  Clawith 基础层                                  │
│  · 多 Agent 持久身份（soul.md / memory.md）     │
│  · Aware 自主感知（Focus + Trigger）            │
│  · 广场社交 + A2A 通信                          │
│  · 渠道集成（飞书/钉钉/Slack/Discord）          │
│  · 多租户 RBAC                                  │
└─────────────────────────────────────────────────┘
                        ⊕
┌─────────────────────────────────────────────────┐
│  ASSA Pro 三层治理（新增模块）                   │
│  · 外层：协议转换代理 + 身份映射器（非侵入）    │
│  · 中层：OIDC 联邦网关（外部ID→内部SPIFFE ID） │
│  · 内层：SPIFFE/SVID + REBAC 五重决策引擎       │
└─────────────────────────────────────────────────┘
```

---

## 二、Clawith 核心架构

### 2.1 技术栈

| 层级 | 技术选型 |
|------|---------|
| 前端 | React 19 + TypeScript + Vite + Zustand + TanStack Query |
| 后端 | Python 3.12 + FastAPI + SQLAlchemy 2.0 (async) |
| 数据库 | PostgreSQL 15+ / SQLite（开发）|
| 实时通信 | WebSocket（工具调用循环）|
| 部署 | Docker Compose |

### 2.2 后端目录结构（backend/app/）

```
backend/app/
├── api/                   ← 36 个 FastAPI 路由模块
│   ├── agents.py         ← Agent CRUD
│   ├── websocket.py       ← 工具调用循环（LLM → Tool → Context 迭代）
│   ├── gateway.py         ← OpenClaw 边缘节点协议
│   ├── auth.py           ← JWT 认证
│   ├── sso.py            ← OIDC/OAuth2 SSO（飞书/钉钉）
│   ├── federation.py      ← 【新增】OIDC 联邦网关 + 身份映射 API（第一层）
│   ├── spiffe.py         ← 【新增】SPIFFE/SVID 身份（第二层）
│   ├── governance.py     ← 【新增】治理审计 API（第三层）
│   └── ...
├── adapters/              ← 【新增】协议转换代理层
│   ├── __init__.py
│   ├── openclaw_adapter.py  ← OpenClaw 协议翻译 + Webhook 接收
│   └── workbuddy_adapter.py ← WorkBuddy 协议翻译 + Git Skill 回调
├── services/             ← 78 个业务逻辑模块
│   ├── agent_tools.py     ← 文件操作 / 消息发送等工具
│   ├── agent_context.py   ← 拼接 LLM 上下文（soul.md + memory.md）
│   ├── trigger_daemon.py  ← Aware 触发器守护进程
│   ├── llm/              ← LLM 抽象层（OpenAI / Claude / DeepSeek）
│   └── autonomy_service.py ← 自主权服务
├── models/               ← SQLAlchemy 2.0 ORM 实体
│   ├── agent.py           ← Agent + AgentPermission
│   ├── user.py            ← User + Identity（两层身份）
│   ├── governance.py      ← 【新增】REBAC/SPIFFE/联邦模型 + identity_mappings
│   └── ...
├── schemas/              ← Pydantic 请求/响应模型
├── core/                 ← 核心模块
│   ├── security.py        ← JWT + bcrypt
│   ├── permissions.py     ← RBAC → 【重构为】REBAC
│   └── rebac.py           ← 【新增】五重 REBAC 决策引擎
└── alembic/              ← 数据库迁移
```

### 2.3 前端目录结构（frontend/src/）

```
frontend/src/
├── pages/                ← 19 个页面组件
│   ├── Dashboard.tsx      ← 公司仪表盘（OKR + Agent 概览）
│   ├── Plaza.tsx          ← 广场（Agent 社交动态）
│   ├── AgentDetail.tsx    ← Agent 对话详情
│   ├── AgentCreate.tsx    ← 创建 Agent
│   ├── EnterpriseSettings.tsx ← 企业设置（渠道/SSO/配额）
│   ├── GovernanceDashboard.tsx ← 【新增】Agent 治理仪表盘
│   └── ...
├── components/           ← 公共组件
│   ├── atlas/            ← Atlas 设计系统（Button/Frame/Plate...）
│   ├── Toast/             ← 通知系统
│   ├── Dialog/            ← 对话框系统
│   └── ...
├── services/
│   ├── api.ts            ← 通用 API 客户端
│   └── governanceApi.ts   ← 【新增】治理 API 封装
├── stores/               ← Zustand 状态（auth / app / permissions）
└── types/                ← TypeScript 类型定义
```

---

## 三、Clawith 原生功能模块

### 3.1 Agent 数字员工

```
每个 Agent 拥有：
  · soul.md       → 人格定义（系统提示词）
  · memory.md     → 长期记忆（跨对话持久化）
  · 私有文件系统  → 工作空间
  · 触发器       → 自主感知（Aware Engine）
```

**Agent 类型：**
- **Native**：在 Docker 容器中本地运行，完整 SPIRE/SVID 支持
- **OpenClaw**：远程平台 Agent，通过协议转换代理接入（Websocket/Webhook → 映射表 → mTLS）

### 3.2 Aware 自主感知引擎

```
Focus Items（关注点）:
  [ ] 待办  [/] 进行中  [x] 已完成

Trigger 类型:
  cron      → 定时循环（cron 表达式）
  once      → 单次定时
  interval  → 固定间隔
  poll     → HTTP 端点监控
  on_message → 等待特定人/Agent 回复
  webhook  → 接收外部 HTTP 回调

Reflections（内心独白）:
  → 展示 Agent 自主触发时的推理过程 + 工具调用详情
```

### 3.3 多租户 RBAC

```
角色层级:
  platform_admin  → 平台管理员（所有公司）
  org_admin       → 公司管理员
  agent_admin     → Agent 管理员
  member          → 普通成员

隔离机制:
  · 所有实体携带 tenant_id
  · 所有查询必须按 tenant 过滤
  · OrgMember 映射外部渠道用户到内部身份
```

### 3.4 渠道集成

```
支持平台:
  · 飞书 / Lark
  · 钉钉
  · 企业微信
  · Slack
  · Discord
  · Jira / Confluence
  · Microsoft Teams
```

### 3.5 工具调用循环（WebSocket）

```
api/websocket.py:
  · 最多 50 次迭代（LLM → 解析工具调用 → 执行工具 → 重组上下文 → 重复）
  · 80% 迭代时触发资源警告
  · 危险工具（write_file/delete_file）有硬参数校验
  · LLM 流式输出
```

---

## 四、ASSA Pro 三层治理模块（核心新增）

### 4.0 外层：协议转换代理 + 身份映射器（非侵入式集成）

```
目标：零改动接入 OpenClaw / WorkBuddy，第三方完全无感

┌──────────────────────────────────────────────────────────────────┐
│                        第三方平台（不动）                         │
│                                                                  │
│   OpenClaw                      WorkBuddy                        │
│   · 配置 Webhook 渠道（官方自带）   · 导入 Git Skill（官方自带）  │
│   · 指向代理地址                  · 回调代理地址                   │
│                                                                  │
│   它们完全不知道背后是 ASSA Pro                                   │
└─────────────────────────────┬────────────────────────────────────┘
                              │ 原生协议（HTTP/Webhook/Git Callback）
                              ↓
┌──────────────────────────────────────────────────────────────────┐
│                      协议转换代理层（我们部署）                     │
│                                                                  │
│   ┌──────────────┐           ┌──────────────┐                    │
│   │ OpenClaw     │           │ WorkBuddy    │                    │
│   │ Adapter      │           │ Adapter      │                    │
│   └──────┬───────┘           └──────┬───────┘                    │
│          │                            │                           │
│          ↓                            ↓                           │
│   协议翻译：OpenClaw 协议     →  协议翻译：WorkBuddy 协议          │
│         ↓                              ↓                          │
│          └──────────┬───────────────────┘                          │
│                     ↓                                              │
│              身份映射表查询                                         │
│          外部ID → 内部 SPIFFE ID                                    │
│                     ↓                                              │
│          mTLS 双向握手（SVID）                                      │
│          代理 ↔ ASSA Pro 内部                                       │
└─────────────────────────────┬────────────────────────────────────┘
                              │ mTLS (SVID)
                              ↓
┌──────────────────────────────────────────────────────────────────┐
│                       统一治理引擎（内层）                         │
│           注册 / 心跳 / 权限 / 审计 / 注销                          │
└──────────────────────────────────────────────────────────────────┘
```

**外部平台接入方式（零研发）：**

| 平台 | 接入方式 | 是否需要对方改代码 |
|------|---------|-----------------|
| OpenClaw | 配置 Webhook 渠道（设置 → 渠道 → 添加 webhook） | 否，官方自带功能 |
| WorkBuddy | 导入 Git Skill（Markdown 格式） | 否，官方自带功能 |
| 其他平台 | 自定义 Adapter | 否，完全自主开发 |

**身份映射表（identity_mappings）：**

| 字段 | 说明 |
|------|------|
| external_id | 第三方平台用户/Agent ID |
| external_platform | OpenClaw / WorkBuddy / 其他 |
| internal_spiffe_id | 内部分配的 SPIFFE ID |
| mapping_token | 映射凭证（bcrypt 加密） |
| status | active / suspended / revoked |
| created_at / expires_at | 创建时间 / 过期时间 |

### 4.1 第一层：OIDC 联邦网关 + 身份映射

```
目标：外部平台身份 → 内部 SPIFFE ID，映射表隔离，零侵入

┌─────────────────┐     协议转换代理（外层）      ┌─────────────────┐
│  OpenClaw /     │ ───────────────────────────→ │  身份映射表      │
│  WorkBuddy      │    外部ID → 内部SPIFFE ID     │  identity_     │
│                 │                              │  mappings       │
└─────────────────┘                              └────────┬────────┘
                                                          │
                                                          ↓
                                                  分配/查询 SPIFFE ID
                                                          │
                                                          ↓
                                                 ┌─────────────────┐
                                                 │  统一治理引擎    │
                                                 │  (注册/心跳/     │
                                                 │   权限/审计)     │
                                                 └─────────────────┘
```

**API（federation.py）：**

```
  POST /api/federation/token
    → 外部 token / Webhook 回调 → 映射表查询 → 返回内部 STS token
    → JWT payload: sub=内部用户, federated_from=平台, spiffe_id
  POST /api/federation/map
    → 建立外部用户 ↔ 内部 SPIFFE ID 映射
    → 从映射表写入，不碰对方系统
  POST /api/federation/webhook/{platform}
    → 接收 OpenClaw Webhook / WorkBuddy Skill 回调
    → 自动翻译协议 + 查询/创建映射
  GET  /api/federation/identities
    → 列出所有映射关系（外部ID ↔ 内部SPIFFE ID）
  DELETE /api/federation/identities/{platform}/{externalId}
    → 删除映射（注销外部接入）
```

### 4.2 第二层：SPIFFE/SVID 身份层（内部完整，外部映射）

```
目标：内部 Agent 有完整 SPIRE/SVID；外部 Agent 通过映射表接入

┌──────────────────────────────────────────────────────────────────┐
│                      内部 Agent（完整 SPIRE）                     │
│                                                                  │
│   Agent → 注册 SPIFFE ID → 审核激活 → 申请 SVID → mTLS 双向握手   │
│   · SPIRE Server 签发 SVID                                       │
│   · SVID 包含: spiffe_id / trust_domain / 有效期                │
│   · mTLS 双向认证（内部 Agent 间通信）                            │
│                                                                  │
│   Agent 类型:                                                    │
│     · Native: 在 Docker 容器本地运行                              │
│     · OpenClaw: 通过 OpenClaw 协议接入（走映射层）                │
└──────────────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────────┐
│                      外部 Agent（映射层接入）                      │
│                                                                  │
│   OpenClaw Agent → Webhook → Proxy Adapter → 映射表              │
│                                           ↓                       │
│                                    查到 internal_spiffe_id        │
│                                           ↓                       │
│                                    mTLS（SVID from 内部）         │
│                                                                  │
│   外部 Agent 不知道自己用的是 SPIFFE ID，                        │
│   它只知道"向 OpenClaw 发 webhook，OpenClaw 告诉我结果"           │
└──────────────────────────────────────────────────────────────────┘
```

**数据模型：**

```
  AgentIdentity → agent_id / spiffe_id / svid_cert_pem / status / platform
  TrustDomain  → trust_domain_id / trust_bundle_pem
  IdentityMapping → external_id / external_platform / internal_spiffe_id / mapping_token / status
```

**API（spiffe.py）：**

```
  POST /api/spiffe/register
    → Agent 注册，分配 SPIFFE ID + 生成 client_secret（bcrypt）
  POST /api/spiffe/approve/{id}
    → 管理员审核激活
  POST /api/spiffe/revoke/{id}
    → 管理员吊销
  POST /api/spiffe/svid
    → 申请 SVID（验证 client_secret）
    → 支持 x509 SVID 或 JWT-SVID
    → JWT 包含: sub=spiffe_id / aud=assa-pro / exp=1h
  GET  /api/spiffe/agents
    → 列出所有 Agent 身份（含外部映射）
  GET  /api/spiffe/bundle
    → 获取信任域证书包
  GET  /api/spiffe/mappings
    → 列出外部身份映射
```

### 4.3 第三层：REBAC 五重决策引擎（rebac.py）

```
五重关系模型:
  1. agent → has_capability → tool     （AgentCapability 表）
  2. user  → has_permission → tool     （User.permissions_list 字段）
  3. policy → allow/deny → tool       （REBACPolicy 表，deny > allow）
  4. user  → owns → agent             （Agent.creator_id）
  5. agent → status → active           （AgentIdentity 表）

REBACEngine.decide():
  → 执行全部 5 重检查
  → 返回 allowed / checks[] / decision_reason

REBACEngine.compute_scopes():
  → 计算最终授权范围
  → final = (caps ∩ perms ∩ allowed) - denied
```

### 4.4 数据模型（governance.py）

```
表结构:
  · agent_capabilities   → Agent 工具能力（REBAC 1/5）
  · rebac_policies      → REBAC 策略（REBAC 3/5）
  · agent_identities     → Agent SPIFFE 身份（REBAC 5/5）
  · trust_domains        → SPIFFE 信任域
  · identity_federations → 身份联邦映射（第一层）
  · identity_mappings    → 【新增】外部平台身份映射（外部ID → 内部SPIFFE ID）
  · governance_audit_logs → 全链路审计日志
```

### 4.5 治理审计 API（governance.py）

```
API:
  GET  /api/governance/audit
    → 查询审计日志（按 event_type / actor_type / decision 筛选）
  GET  /api/governance/trace/{trace_id}
    → 追溯完整链路
  GET  /api/governance/policies
    → 列出所有 REBAC 策略
  POST /api/governance/policies
    → 创建 REBAC 策略（名称/优先级/允许/拒绝工具/全局开关）
  GET  /api/governance/capabilities
    → 列出 Agent 工具能力
  POST /api/governance/capabilities
    → 注册 Agent 工具能力
  GET  /api/governance/mappings
    → 列出外部平台身份映射
```

### 4.6 代理层安全：非侵入式 mTLS

```
内部 Agent ←→ 直接 mTLS 双向握手（用 SPIRE/SVID）
第三方 Agent（OpenClaw）←→ 适配器/代理←→ ASSA Pro
  · 第三方 Agent ↔ 代理：用它们原生协议（HTTP/Webhook）
  · 代理 ↔ ASSA Pro：做 mTLS 双向握手
  · 第三方完全无感、不改代码、不装 SPIRE
```

---

## 五、治理仪表盘完整闭环（GovernanceDashboard.tsx）

```
┌────────────────────────────────────────────────────────────────┐
│  用户在仪表盘新建 Agent                                         │
└────────────────────────────┬───────────────────────────────────┘
                             ↓
          ① Agent 身份 Tab → 注册 SPIFFE
          POST /spiffe/register
          → 生成 sk_xxx + client_secret_hash
          → 返回 client_secret（一次性明文）
                             ↓
          ② 审核激活 → 管理员点击「审核通过」
          POST /spiffe/approve/{id}
          → status = "active"
                             ↓
          ③ 工具能力 Tab → 注册 Agent 能力
          POST /governance/capabilities
          → Agent → has_capability → tool（REBAC 1/5）
                             ↓
          ④ 策略管理 Tab → 创建 REBAC 策略
          POST /governance/policies
          → policy → allow/deny → tool（REBAC 3/5）
                             ↓
          ⑤ 身份联邦 Tab → 建立外部平台映射
          POST /federation/map
          → 外部用户 ↔ 内部 SPIFFE ID（第一层）
          或：POST /federation/webhook/{platform}
          → 接收 OpenClaw Webhook / WorkBuddy Skill 回调
          → 自动翻译协议 + 查询/创建映射
                             ↓
          ⑥ 协议转换代理 → 外部 Agent 接入
          OpenClaw 配置 Webhook → Proxy Adapter 接收
          → 解析 OpenClaw 协议
          → 查询/创建 identity_mappings（外部ID → 内部SPIFFE ID）
          → mTLS 终止，换内部 SVID
                             ↓
          ⑦ Agent 申请 SVID
          POST /spiffe/svid
          → 验证 client_secret（bcrypt）
          → 返回 JWT（sub=spiffe_id, 1h）
                             ↓
          ⑧ MCP 调用 → JWT 验证 + REBAC 五重决策
          Agent 发起调用
          → JWT 验证身份（sub=spiffe_id）
          → REBAC 1/5: check_capability
          → REBAC 2/5: check_user_permission
          → REBAC 3/5: check_policy
          → REBAC 4/5: check_ownership
          → REBAC 5/5: check_agent_active
          → 最终权限 = caps ∩ perms ∩ policy - denied
                             ↓
          ⑨ 全链路审计
          write_audit()
          → 记录 event_type / spiffe_id / decision / trace_id
                             ↓
          ⑩ 审计日志 Tab → 查看 + 追溯
          GET /governance/audit
          → 按 event_type / decision 筛选
          → 点击 trace_id 展开完整事件链路
└────────────────────────────────────────────────────────────────┘
```

---

## 六、启动方式

### 6.1 一键启动（源码模式）

```bash
cd Clawith

# 首次安装（创建 .env + PostgreSQL + 安装依赖）
PYTHON_BIN=/opt/homebrew/bin/python3.12 bash setup.sh

# 启动服务
bash restart.sh
```

### 6.2 访问地址

| 服务 | 地址 |
|------|------|
| **前端（Web UI）** | http://localhost:**3008** |
| **后端 API** | http://localhost:**8008** |
| **API 健康检查** | http://localhost:8008/api/health |

### 6.3 Docker 模式

```bash
docker compose up -d
# → http://localhost:3008
```

### 6.4 首次使用

1. 打开 http://localhost:3008
2. 点击「注册」，创建第一个账号（自动成为平台管理员）
3. 进入侧边栏「Agent 治理」，开始体验三层治理模块

---

## 七、关键文件速查

| 功能 | 文件路径 |
|------|---------|
| REBAC 五重决策引擎 | `backend/app/core/rebac.py` |
| OIDC 联邦网关 + 身份映射 | `backend/app/api/federation.py` |
| SPIFFE/SVID 身份 | `backend/app/api/spiffe.py` |
| 治理审计 API | `backend/app/api/governance.py` |
| 治理数据模型 | `backend/app/models/governance.py` |
| 协议转换代理（OpenClaw） | `backend/app/adapters/openclaw_adapter.py` |
| 协议转换代理（WorkBuddy） | `backend/app/adapters/workbuddy_adapter.py` |
| 治理仪表盘 UI | `frontend/src/pages/GovernanceDashboard.tsx` |
| 治理 API 前端封装 | `frontend/src/services/governanceApi.ts` |
| WebSocket 工具循环 | `backend/app/api/websocket.py` |
| Agent CRUD | `backend/app/api/agents.py` |
| 权限模型（RBAC→REBAC）| `backend/app/core/permissions.py` |
| 全局样式变量 | `frontend/src/index.css` |
| 路由配置 | `frontend/src/App.tsx` |
| 主布局 | `frontend/src/pages/Layout.tsx` |

---

## 八、给同事讲解的要点（1 分钟版）

```
Clawith 是什么？
  → 企业级多智能体协作平台，每个 AI Agent 是"数字员工"
  → 有持久身份（soul.md）、长期记忆（memory.md）、自主感知（Trigger）

ASSA Pro 治理模块解决了什么问题？
  → AI Agent 到底是谁？它能干什么？谁负责？

三层架构（外→内）：
  1️⃣  协议转换代理 + 身份映射器：
        OpenClaw / WorkBuddy 配置 Webhook → 代理翻译协议 → 映射表
        外部ID → 内部 SPIFFE ID
        第三方完全不动！不用研发、不用代码、不付钱
  2️⃣  SPIFFE/SVID 身份层：
        内部 Agent：完整 SPIRE，mTLS 双向握手
        外部 Agent：通过映射表接入，走同一套 mTLS
        映射层是 mTLS 终止点，外部完全无感
  3️⃣  REBAC 五重决策：
        每次 MCP 调用验证 5 条关系（能力∩权限∩策略∩所有权∩身份状态）

为什么不用纠结 SPIRE 了？
  → 内部 Agent 用完整 SPIRE
  → 外部 Agent 用映射表（内部分配 SPIFFE ID，映射表隔离）
  → 代理做协议翻译 + mTLS 终止
  → 两条路径殊途同归，外部平台零改动

与传统 RBAC 的区别：
  → RBAC：角色爆炸，n个角色 × m个资源 = O(n×m) 配置
  → REBAC：关系直接表达权限，O(关系数) 配置，与实体数解耦

管理员在治理仪表盘做什么？
  → 注册 Agent 身份 → 审核激活 → 分配工具能力 → 创建策略 → 查看审计日志
```
