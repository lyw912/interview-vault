# 大厂准备效果指标与分期设计

## 结论

这个工具不能承诺“自动扫清所有障碍”。它应该做的是把准备过程从凭感觉刷资料，变成证据驱动、可回放、可校准、可复习的系统。

因此需要现在就设计效果指标和数据结构；复杂教练、UI 和自动学习计划可以后置。

## 为什么现在就设计

如果不在 P0/P1 设计效果指标，系统很容易退化成资料仓库：

- 抓了很多内容，但不知道哪些改变了准备策略。
- 生成很多摘要，但不能复习。
- 收集很多面经，但无法归纳追问链。
- 看到很多 JD，但不能形成行动任务。
- 偏好规则越来越多，但不知道是否真的提高命中率。

所以 P0 就要记录“这个材料对准备有什么用”，但不需要马上做完整学习平台。

## 有效形态

系统应帮助用户：

- 发现高价值信息，而不是无限囤资料。
- 识别目标岗位常问什么，而不是泛泛总结。
- 把 JD 映射成准备任务。
- 沉淀可复习的题图、追问链、项目深挖素材。
- 持续校准哪些资料对用户有用。

## 核心对象

### target_profile

描述当前准备目标：

```yaml
target_profile:
  id: string
  name: string
  target_roles: [string]
  target_companies: [string]
  target_domains: [string]
  priority_question_domains: [string]
  excluded_domains: [string]
  active: boolean
  created_at: datetime
```

### prep_gap

从 JD、面经、工程问题或用户自评中识别的准备缺口：

```yaml
prep_gap:
  id: string
  target_profile_id: string
  gap_type: knowledge | coding | system_design | project_deep_dive | behavior | domain | tooling
  title: string
  evidence_refs: [string]
  severity: low | medium | high | critical
  confidence: low | medium | high
  status: open | planned | practicing | reviewed | closed | deferred
```

### prep_task

可行动的准备任务：

```yaml
prep_task:
  id: string
  gap_id: string?
  source_item_id: string?
  task_type: read | summarize | implement | practice_question | mock_interview | project_story | review | verify
  title: string
  expected_output: string
  priority_tier: P0 | P1 | P2 | P3
  due_hint: string?
  status: pending | doing | done | skipped
  created_at: datetime
```

### interview_question_map

结构化面试问题图：

```yaml
interview_question_map:
  id: string
  company: string?
  role: string?
  topic: string
  root_question: string
  followups: [string]
  depth_level: memorization | application | source_code | production | research
  evidence_refs: [string]
  related_prep_tasks: [string]
```

### project_deep_dive_asset

项目深挖素材：

```yaml
project_deep_dive_asset:
  id: string
  topic: string
  claim: string
  example_story: string
  tradeoffs: [string]
  failure_modes: [string]
  evidence_refs: [string]
  review_state: draft | reviewed | practiced
```

### review_card

复习卡片，不替代 Anki，但提供可导出的结构：

```yaml
review_card:
  id: string
  source_item_id: string?
  prompt: string
  answer: string
  evidence_refs: [string]
  difficulty: easy | medium | hard
  next_review_at: datetime?
  review_count: integer
  last_result: forgot | hard | good | easy
```

## 效果指标

### 信息质量指标

- P0/P1 命中率：用户确认有价值的 P0/P1 占比。
- P4 噪声率：进入候选但被判噪声的比例。
- source yield：每个 source 产出高价值 item 的比例。
- evidence coverage：知识项是否有足够 evidence refs。

### 面试准备指标

- question map coverage：目标岗位/公司下已有多少可追问问题链。
- JD coverage：JD 要求中多少已映射到 prep_gap/prep_task。
- gap closure：critical/high prep_gap 关闭比例。
- project story coverage：关键项目是否有可讲 claim、tradeoff、failure mode。

### 复习与掌握指标

- review card count by topic。
- overdue review count。
- repeated wrong topics。
- mock/practice output 是否被用户标记为 reviewed。

### 校准指标

- 用户修正率：自动评分被用户改动的比例。
- rule acceptance rate：proposed rule 被接受比例。
- replay stability：prompt/rule 变更前后 golden set 差异。
- drift alert：同类 item 评分分布异常变化。

## 分期实现

### P0: 只做指标底座

必须做：

- `target_profile` 最小模型。
- `prep_gap`、`prep_task`、`interview_question_map` 的 schema 草案。
- fixture 中手工标注 expected prep outputs。
- rating 后能解释“这个 item 对哪个准备目标有用”。
- 至少导出一个 question map 或 prep task 样例。

不做：

- 自动学习计划。
- 复杂复习算法。
- 完整 Web UI。
- 自动 mock interview。

### P1-P3: 面经与 JD 映射

随着知乎、牛客、LeetCode Discuss 接入：

- 从面经抽取 question map。
- 从 JD 抽取 prep_gap。
- 将高频追问链聚类。
- 生成用户可执行 prep_task。

### P4-P6: 工程深挖素材

随着 GitHub、论文、HN 等 source 接入：

- 生成 project_deep_dive_asset。
- 将 framework pain point 转化成项目深挖/系统设计素材。
- 对 AI Agent、Go 后端、风控、性能、基础设施生成真实问题库。

### P7: 消费端和教练化

后置实现：

- 本地 dashboard。
- review queue。
- spaced review。
- mock question session。
- weekly preparation report。
- Obsidian/Anki projection。

## 设计原则

- 不以抓取数量作为成功指标。
- 不把摘要数量当成学习效果。
- 不生成没有 evidence refs 的学习建议。
- 不把用户一次反馈永久锁定为规则。
- 不用聊天历史保存偏好或准备状态。
- 每个 prep_task 都应能追溯到 JD、面经、工程证据或用户目标。

## 验收问题

每个阶段结束要能回答：

- 这个系统帮我少读了哪些低价值材料？
- 它发现了哪些我原本不知道的高频追问？
- 它把哪些 JD 要求变成了准备任务？
- 它沉淀了哪些可复习卡片或项目深挖素材？
- 哪些推荐被我纠正，规则如何变化？
- 哪些准备缺口仍然 open？
