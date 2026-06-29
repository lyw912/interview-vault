# Slice 执行工作流

## 目标

让后续开发可以按 slice 循环推进：

1. 选择下一个 slice。
2. 实现最小可验证代码。
3. 自审和测试。
4. 更新文档。
5. 提交 commit。
6. 判断是否进入下一个 slice。

这个流程支持用户说“按计划继续做”，但不会无限自动推进或越权改范围。

## Slice 定义

一个 slice 是可以在一次开发循环内完成、验证、提交的最小闭环。

合格 slice 必须满足：

- 只服务一个明确目标。
- 有明确输入、输出和退出标准。
- 修改范围可控，通常集中在 1-3 个模块。
- 有对应测试或 fixture/golden expectation。
- 能独立提交。

不合格 slice：

- “实现 P0 全部”。
- “把所有 connector 做完”。
- “重构整个架构”。
- “自动跑到下一个大阶段”。

## Slice 来源优先级

选择下一个 slice 时按以下顺序：

1. 当前 active plan 中未完成且无阻塞的下一项。
2. `docs/13-priority-implementation-plan.zh-CN.md` 中当前阶段的下一项。
3. `docs/17-operational-failure-model.zh-CN.md` 中未满足的 P0 验收场景。
4. `docs/18-preparation-outcome-metrics.zh-CN.md` 中当前阶段的最小对象。
5. 用户明确指定的新任务。

不得跳过 P0 控制面去做真实平台 connector。

## 标准循环

### 1. 选择

输出本轮 slice：

- slice 名称。
- 目标。
- 涉及文件/模块。
- 退出标准。
- 不做什么。

如果任务复杂，创建 `.planning/<date>-<slug>/`。

### 2. 设计

读最小必要文档：

- `AGENTS.md`
- `docs/README.md`
- 当前 slice 相关 ADR/doc/schema。

如果涉及 source/connector，使用 `$job-intel-source-researcher`。

如果涉及 scoring/preference/priority，使用 `$job-intel-grill-calibrator`。

### 3. 测试先行或测试同改

根据风险选择：

- schema/规则/纯函数：优先写 unit tests。
- connector/extractor：先写 fixture 和 expected output。
- scoring/prompt：先写 golden expectation。
- CLI/API：补 smoke/integration test。

### 4. 实现

只改本 slice 需要的文件。

不得顺手做无关重构。

不得删除用户未要求删除的文件或历史记录。

### 5. 自审

代码完成后做自审：

- 是否满足退出标准。
- 是否违反 ADR 或 locked docs。
- 是否新增 prompt/data 污染风险。
- 是否破坏 source of truth。
- 是否需要文档/ADR 更新。

### 6. 验证

默认运行：

```powershell
uv run ruff check .
uv run mypy src
uv run pytest
```

按 slice 追加：

- CLI/API 改动：`uv run job-intel --help` 或具体 CLI/API smoke test。
- connector 改动：fixture tests；live tests 仅在显式允许时运行。
- docs-only 改动：至少运行 `uv run ruff check .`，并用 `rg` 检查引用一致性。
- prompt/scoring 改动：golden replay。

### 7. 文档更新

必须更新：

- 影响长期决策：新增/更新 ADR。
- 影响 schema：更新 `docs/schemas/01-core-schema.md`。
- 影响流程：更新对应 docs。
- 只影响当前实现细节：更新 README 或模块 docstring 即可。

不得把临时调研结论直接写进 locked docs。

### 8. 提交

提交前检查：

```powershell
git status --short
```

commit 应只包含本 slice 相关文件。

commit message 格式：

- `docs: ...`
- `feat(scheduler): ...`
- `feat(scoring): ...`
- `feat(connector): ...`
- `test: ...`
- `fix: ...`
- `chore: ...`

如果工作树包含无关用户改动，不要提交无关文件。

### 9. 进入下一 slice

只有满足以下条件才自动进入下一 slice：

- 当前 slice 退出标准全部满足。
- 必要测试通过，或失败原因已明确且用户接受。
- 文档/ADR 已更新。
- commit 已完成，或用户明确说本次不提交。
- 下一 slice 属于同一阶段、无新外部凭据/联网/live test/大范围重构需求。

否则停下来报告。

## 必须停下来问用户的情况

- 需要真实账号、cookie、API key、私密页面或付费服务。
- 需要 live connector test。
- 需要绕过验证码、访问控制或平台限制。
- 需要新增大依赖、启动长期服务或运行可能高成本任务。
- 需要改变 locked decision、source priority、目标岗位画像或 P0/Pn 顺序。
- 测试连续失败 3 次且无法定位。
- 下一步会跨阶段，例如从 P0 进入 P1 真实平台 connector。
- 工作树出现与当前 slice 冲突的用户改动。

## 每个 Slice 的完成报告

完成后输出：

- 完成了什么。
- 修改了哪些关键文件。
- 运行了哪些验证。
- 是否提交 commit，commit hash 是什么。
- 下一建议 slice。
- 是否有阻塞或需要用户准备的内容。

## P0 推荐 Slice 顺序

1. `schema-foundation`: SQLModel/Alembic 基础、枚举、时间/hash 工具。
2. `task-queue-recovery`: task/task_attempt、lease、heartbeat、retry、dead letter。
3. `archive-writer`: content hash、临时文件、DB/file 一致性、orphan 检测。
4. `expansion-budget`: budget accounting、stop_reason、dedupe。
5. `llm-run-safety`: source_text envelope、schema validation、quarantine。
6. `manual-import`: manual URL/source text import -> discovery_result/candidate。
7. `rating-priority`: RatingBundle schema、priority tier 派生、golden tests。
8. `prep-outcome-minimal`: target_profile、prep_gap、prep_task、interview_question_map。
9. `calibration-files`: batch export、decision import、feedback_rule/preference_event。
10. `obsidian-sample-export`: 在前面控制面通过后导出样例。

每个 slice 都必须能单独测试和提交。
