# 弱信号线索策略

## 场景

有些帖子质量不高，或者作者没写清楚，但暴露了一个高价值方向。

例子：

- 只提到“Agent eval 问得很深”，但没有展开。
- 只说某团队很关注 Go runtime，但没有题目。
- 只说某公司风控面试偏实时特征，但没有细节。
- 只提到某个新框架在生产中踩坑，但没有解决方案。

## 处理方式

这类内容不能作为知识结论，但可以作为线索。

新增对象：`weak_signal_lead`

字段：

- `lead_title`
- `source_item_id`
- `mentioned_topic`
- `why_potentially_valuable`
- `missing_information`
- `evidence_quality = low | medium`
- `expansion_value = high | critical`
- `confidence = low`
- `next_search_tasks`

## 行为

系统应生成二次搜索任务，而不是生成强结论：

- 搜索同公司/同团队/同岗位。
- 搜索同技术关键词。
- 搜索英文讨论。
- 搜索 GitHub issue。
- 搜索论文/代码。
- 搜索作者其他文章。
- 搜索评论区补充。

## 禁止

- 不把弱信号当作事实。
- 不直接进入“面试必考”结论。
- 不生成没有证据的学习建议。

