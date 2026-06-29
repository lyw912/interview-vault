# 开发就绪审计

## 当前结论

现在这个文件夹已经可以复制到空仓库，作为开发起点。

但它是“开发设计包”，不是可运行 scaffold。复制后仍需要创建 `pyproject.toml`、源码目录、测试目录和第一批 fixture。

## 已覆盖

- 产品定位。
- 锁定问题域。
- 目标岗位画像。
- 数据源优先级。
- 数据源分层和排除策略。
- 评论抓取策略。
- 弱信号线索策略。
- 内容生命周期。
- 核心 schema 草案。
- 评分和偏好模型。
- 本地优先架构。
- Obsidian projection 预留。
- Codex skills。
- Codex calibration 文件协议。
- Roadmap。

## 原先缺口

以下缺口已补：

- 技术选型与开发契约。
- 空仓库目录结构。
- 开发流程和测试策略。
- Codex 如何真正接入偏好学习。
- calibration batch/decision 文件协议。
- secrets 和外部内容安全边界。
- SQLite task queue 与 worker recovery ADR。
- expansion budget 与 resource guardrails ADR。
- prompt/data safety boundary ADR。
- 运行失败模型。
- 大厂准备效果指标与分期设计。

## 仍不该现在做的事

- 不要急着实现所有 connector。
- 不要先做复杂 UI。
- 不要先做向量库。
- 不要先做图数据库。
- 不要先做全自动登录态浏览器爬虫。

## 建议 P0 开发目标

P0 只做一个可验证闭环：

1. 初始化 Python/uv 项目。
2. 建 SQLite schema。
3. 实现 SQLite task queue 的 lease、heartbeat、retry、idempotency、dead letter。
4. 实现 expansion budget 和 stop_reason。
5. 实现 LLM run/prompt schema validation/quarantine。
6. 实现 manual URL import。
7. 加 10-20 条手工 fixture。
8. 实现 candidate/rating/priority tier。
9. 实现 target_profile、prep_gap、prep_task、interview_question_map 最小闭环。
10. 导出 calibration batch。
11. 用 Codex skill 生成 decision file。
12. 导入 decision file 生成 feedback_rule。
13. 在控制面验证后导出一个 Obsidian Markdown 样例。

这个闭环证明：

- 内容能入库。
- 长流程能停止、恢复、去重和解释失败。
- 评分能结构化。
- 准备目标能映射到 gap/task/question map。
- 用户偏好能落盘。
- Codex 问答能变成规则。
- 后续 connector 接入不会推翻架构。

## 下一次 grill-me 问题

如果继续 grill-me，下一题应该是：

**Question: P0 vertical slice 是否先避开真实知乎/牛客登录，先证明 task/resource/safety/replay 控制面，再用 manual URL + fixture + calibration loop 证明知识闭环？**

推荐答案：是。

原因：真实平台 connector 的不确定性高，P0 先证明任务恢复、预算停止、安全边界、评分、准备效果、偏好学习和导出闭环，能降低后续返工。
