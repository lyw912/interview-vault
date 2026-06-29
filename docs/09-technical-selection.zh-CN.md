# 技术选型与开发契约

## 结论

v1 使用本地优先 Python 单体架构，但模块边界按未来 worker/connector 拆分。

推荐技术栈：

- Python 3.12+。
- `uv` 管理 Python、虚拟环境、依赖和命令。
- SQLite 作为主数据库。
- SQLite FTS5 做第一版全文检索。
- 文件系统归档 raw snapshot、PDF、图片、Markdown。
- FastAPI 作为本地 HTTP API/UI 后端。
- Typer 作为 CLI 入口。
- SQLModel 或 SQLAlchemy 2.x 管理关系模型。
- Pydantic / pydantic-settings 管理 DTO、结构化输出和配置。
- APScheduler 或 SQLite task table + worker loop 做本地调度；v1 优先 SQLite task table。
- httpx 做 HTTP connector。
- trafilatura 做通用正文/元数据抽取。
- Playwright 只作为登录修复、JS 渲染和疑难页面兜底。
- OpenAI API 或兼容 LLM API 用于结构化分类、评分、摘要、calibration question 生成。

## 为什么不是 Go/Java

这个项目的第一阶段难点是：

- 平台采集。
- 正文抽取。
- LLM 结构化判断。
- 文档归档。
- 本地知识库。
- 偏好学习。

Python 在这些生态上更成熟。Go 可以后续用于高性能 connector 或长期服务化，但不应该作为 v1 主语言。

## 存储选择

### SQLite

SQLite 是 v1 source of truth：

- 本地部署简单。
- 支持事务。
- 支持 FTS5。
- 适合个人工具的数据规模。
- 方便备份和迁移。

### 文件归档

不要把大 HTML、PDF、图片、Markdown 全塞进数据库。

推荐：

```text
data/
  archive/
    raw/
    html/
    json/
    markdown/
    pdf/
    images/
  exports/
    obsidian/
```

数据库只保存路径、hash、元数据和状态。

## 检索选择

v1：

- SQLite FTS5。
- metadata filter。
- source_role/evidence_type/question_domain/priority_tier 过滤。

v2：

- 向量检索。
- rerank。
- hybrid search。

不要第一天就上独立向量库。先证明抽取、评分、来源和偏好学习正确。

## LLM 结构化输出

评分、标签、摘要、扩展任务、calibration question 都必须走结构化 schema。

推荐输出对象：

- `RatingBundle`
- `KnowledgeItemDraft`
- `WeakSignalLead`
- `ExpansionTaskDraft`
- `CalibrationQuestion`
- `FeedbackRuleProposal`

要求：

- 所有字段 required。
- enum 明确。
- 保存原 prompt、model、schema version、输入 hash、输出 JSON、验证错误。
- LLM 输出只能提议，最终入库由规则和校验器决定。
- 外部内容只能作为带标签的 `source_text` 数据进入 prompt，不得作为 instruction。
- schema validation failure 必须 quarantine，不得入库。

详见 `docs/decisions/ADR-006-prompt-data-safety-boundary.md`。

## 任务调度

v1 不上 Celery/Redis。

使用 SQLite task table：

- `pending`
- `leased`
- `running`
- `succeeded`
- `failed`
- `cancelled`
- `dead_letter`

worker 进程循环读取任务，支持 lease、heartbeat、retry、backoff+jitter、rate limit、source-level concurrency、idempotency key、max attempts 和 dead letter。

要求：

- 任务领取必须是原子 lease。
- worker 运行时必须更新 heartbeat。
- lease 过期的任务可恢复。
- 网络调用和 LLM 调用不能包在长 DB transaction 中。
- SQLite 使用 WAL mode 和 busy timeout。
- 每个可重试 task handler 必须幂等。

APScheduler 只用于周期性创建任务，例如每日搜索、每周 digest。

详见 `docs/decisions/ADR-004-sqlite-task-queue-and-worker-recovery.md`。

## 运行预算与扩展控制

所有 expansion task 必须绑定 `expansion_budget`。

预算至少覆盖：

- 深度。
- 单节点 fanout。
- 总任务数。
- source 级任务数。
- wall-clock time。
- LLM calls/tokens。
- network requests。
- archive bytes。

达到预算、去重、低边际收益、source disabled、rate limited 或人工取消时，必须记录 `stop_reason`。

详见 `docs/decisions/ADR-005-expansion-budget-and-resource-guardrails.md`。

## Connector 契约

每个 connector 至少实现：

```python
class Connector:
    source_id: str

    def search(self, query: SearchQuery) -> list[DiscoveryResult]: ...
    def fetch_detail(self, ref: SourceRef) -> FetchedSnapshot: ...
    def fetch_comments(self, ref: SourceRef, policy: CommentPolicy) -> CommentSnapshot: ...
    def normalize(self, raw: Any) -> NormalizedSourceItem: ...
    def healthcheck(self) -> ConnectorHealth: ...
```

允许某些方法返回 `NotSupported`，但必须显式声明能力。

## 本地 UI

第一版不需要复杂前端。

优先级：

1. CLI 能跑通导入、搜索、抓取、评分、导出。
2. 本地 FastAPI 提供 JSON API。
3. 简单 Web UI 用于候选队列、精读队列、规则调整。
4. Obsidian projection 后置。

## 已核对的依据

- uv 官方文档支持项目级依赖、虚拟环境和命令管理。
- SQLite 官方文档确认 FTS5 是全文检索虚拟表模块。
- trafilatura 官方文档覆盖网页正文、元数据和评论抽取。
- Playwright 官方文档支持保存/复用 cookies、localStorage、IndexedDB 等认证状态。
- OpenAI Structured Outputs 支持 JSON Schema 约束输出，适合评分和结构化抽取。
- OpenAI Function Calling 支持模型调用应用工具，适合后续 agent tools。
- Obsidian properties/frontmatter、Dataview、Local REST API/MCP 支持后期 Markdown projection 和 agent 读写。
