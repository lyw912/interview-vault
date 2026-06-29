# 知识库消费端与 Obsidian 预留设计

## 原则

SQLite + 文件归档是 source of truth。

Obsidian/Markdown 是 projection，不是唯一存储。

## 为什么不能只看数据库

用户最终需要的是：

- 检索。
- 精读队列。
- 周报。
- 问题域索引。
- 公司/岗位/技术栈索引。
- 证据链跳转。
- 复习和准备路线。
- Agent 查询和总结。

## Obsidian 可行性

Obsidian 可以作为后期消费端：

- Markdown 文件天然适合长期保存。
- frontmatter 可保存结构化字段。
- `[[wikilinks]]` 可表达关系。
- Dataview 可基于 frontmatter 动态查询。
- Local REST API / MCP 可让 agent 读写 vault。
- Obsidian 图谱可作为轻量知识图谱视图。

## 导出策略

每个 Knowledge Item 可导出为 Markdown：

- frontmatter:
  - id
  - source_url
  - source
  - source_role
  - evidence_type
  - question_domains
  - target_domains
  - priority_tier
  - confidence
  - created_at
  - updated_at
  - source_hash
- 正文:
  - 摘要
  - 关键证据
  - 原文链接
  - 相关知识项
  - expansion tasks
  - 阅读状态

## 维护策略

不要手工维护 Obsidian。

系统维护：

- 新增 note。
- 更新 note frontmatter。
- 更新 index notes。
- 标记过时内容。
- 维护 wikilinks。
- 生成 Dataview 查询页。
- 保留 source_id，避免重复生成。

## 暂不引入图数据库

v1 不需要 Neo4j。

先用：

- SQLite relation tables。
- Markdown wikilinks。
- tags/frontmatter。
- Obsidian graph。
- Dataview queries。

以后如果关系查询复杂，再考虑图数据库。

