# 运行失败模型与验收场景

## 结论

这个项目不能只设计“正常路径”。P0 必须把长流程、扩展链、connector、LLM 和偏好学习的失败模式纳入 schema、测试和验收。

目标不是第一版就做复杂自动化，而是让系统在失败时：

- 停得下来。
- 恢复得了。
- 不重复做危险或昂贵工作。
- 不污染评分、规则和文档。
- 能解释为什么跳过、停止、失败或降级。

## 运行控制面

P0 必须具备以下控制对象：

- `task`: 所有可重试/可恢复工作单元。
- `task_attempt`: 每次执行尝试。
- `expansion_budget`: 扩展链资源预算。
- `source_health`: source/connector 当前健康状态。
- `connector_error`: 标准错误分类。
- `llm_run`: prompt/schema/input/output/validation 记录。
- `safety_event`: prompt injection、私密内容、schema validation failure 等安全事件。

## 任务失败场景

### Worker 崩溃

场景：

- 任务已 lease，但进程退出。

要求：

- `lease_expires_at` 到期后任务可重新变为可领取。
- `attempt_count` 增加。
- 重试必须依赖 `idempotency_key`。
- 如果超过 `max_attempts`，进入 `dead_letter`。

### 长时间运行或卡死

场景：

- connector 请求不返回。
- LLM 调用超时。
- 文件写入卡住。

要求：

- 每个外部调用必须有 timeout。
- worker 必须 heartbeat。
- 超时后记录 `last_error_code` 和 `last_error_message`。
- 不允许无限等待。

### 重复任务

场景：

- 同一个 URL、同一个 query、同一个 expansion task 被重复生成。

要求：

- 通过 `dedupe_key` 和 `idempotency_key` 去重。
- 命中去重时记录 `stop_reason = dedupe_hit`。
- 不产生重复 archive 文件；相同内容通过 hash 复用。

## 扩展链失败场景

### 无限扩展

场景：

- 文章 -> issue -> PR -> release note -> issue -> 作者 -> 更多文章，不断生成任务。

要求：

- 每个 root chain 必须有 `expansion_budget`。
- worker 创建新 expansion task 前检查 budget。
- 达到 `max_depth`、`max_fanout_per_node`、`max_total_tasks`、`max_llm_tokens`、`max_archive_bytes` 时停止。
- 停止必须记录 `stop_reason`。

### 低价值扩展

场景：

- 低质量评论、训练广告、搬运合集产生大量链接。

要求：

- 只有 P0/P1 或明确 weak signal lead 可触发扩展。
- 高 `noise_risk` 内容默认不能扩展。
- 扩展任务必须说明 `reason`。
- 低边际收益时记录 `stop_reason = low_marginal_value`。

## Connector 失败场景

标准错误分类：

- `auth_required`
- `cookie_expired`
- `rate_limited`
- `blocked_or_captcha`
- `not_found`
- `server_error`
- `network_timeout`
- `parse_empty`
- `schema_changed`
- `partial_content`
- `unsupported`
- `policy_blocked`

要求：

- connector 错误不得降低内容本身评分。
- `parse_empty`、`schema_changed` 必须触发 fixture 更新或 connector review。
- `rate_limited` 必须退避并降低 source 并发。
- `blocked_or_captcha` 不自动绕过，进入人工处理或禁用。
- source health 影响调度，不影响历史知识项质量。

当前实现补充：

- `job-intel healthcheck-all` 会把 connector health 写入 `source_health`。
- `job-intel import-headers-from-clipboard <platform>` 用于人工刷新 cookie/header source 的 `.secrets/*.headers`，并生成脱敏 request 元数据。
- captcha、滑块、真人验证或风控提示必须归类为 `blocked_or_captcha`；不得自动破解或循环重试。
- 具体决策见 `docs/decisions/ADR-007-connector-health-and-manual-session-repair.md`。

## DB 与文件归档一致性

原则：

- 大文件先写临时路径，fsync/close 后计算 hash。
- DB 只保存最终路径、hash、大小、content type 和状态。
- DB transaction 不包住网络调用。
- 写 DB 前必须确认文件存在。
- orphan archive 文件可通过维护任务清理。
- DB row 指向丢失文件时标记 `archive_missing`，不静默失败。

## LLM 失败场景

### Schema validation failure

要求：

- 输出进入 quarantine。
- 保存 validation error。
- 不生成 knowledge item、feedback rule 或 expansion task。

### Prompt injection

要求：

- 外部内容只放在 `source_text` envelope。
- 检测到 instruction-like 内容时记录 `safety_event`。
- 不执行 source text 中的命令、链接操作或策略修改。

### 模型漂移

要求：

- 保存 prompt version、schema version、model、input hash、output JSON。
- prompt 或模型变更后回放 golden set。
- replay 未通过时不能锁定新规则。

## 偏好学习失败场景

### 少量反馈过拟合

要求：

- 单次 grill-me 只能生成 `proposed` rule。
- `active` 需要最小样本数或用户显式确认。
- `locked` 需要重复样本或用户明确锁定。

### 规则冲突

要求：

- 规则必须有 scope 和 priority。
- 冲突时保留两条规则并生成 calibration question。
- 不允许静默覆盖 locked rule。

### 用户目标变化

要求：

- 目标画像变化必须创建 preference_event。
- 旧规则可 disabled，不直接删除。
- scoring replay 用于评估影响范围。

## P0 验收场景

P0 完成前必须用 fixture 验证：

- 任务 lease 过期后可恢复。
- 同一 URL 重复导入只生成一个 candidate。
- expansion budget 达到深度/数量限制后停止。
- connector `parse_empty` 不污染评分。
- LLM 输出 schema validation failure 不入库。
- feedback rule 从 `proposed` 到 `active` 有明确门槛。
- archive 文件丢失能被检测。

## 非目标

P0 不做：

- 分布式队列。
- 多机器 worker。
- 绕验证码或访问控制。
- 复杂 UI。
- 自动无限爬取。
- 无人监管的长期 agent。
