# 数据源分层策略

## A. 主动 Connector 第一阶段

按当前顺序实现：

1. 知乎收藏夹/搜索
2. 牛客
3. LeetCode Discuss
4. GitHub Issues/Discussions/Search
5. arXiv + Semantic Scholar + Papers with Code
6. HN Algolia

这些源直接服务核心问题域：面经、准备复盘、工程实践、AI Agent 真实问题、论文代码证据链。

## B. 后续正式扩充池

这些是正式平台，但不进入第一阶段：

- 一亩三分地：海外/北美面经、求职复盘。
- OpenAI Community：AI 应用、API、Agent 工程问题。
- LangChain Forum：LangChain/LangGraph/Agentic workflow 讨论。
- Hugging Face Forum：模型、部署、推理、生态问题。
- LlamaIndex/CrewAI/AutoGPT GitHub Issues/Discussions。
- V2EX：中文工程师经验、求职、技术讨论，需强过滤。
- 公司招聘官网 JD。
- 公司技术博客、工程博客、事故复盘。
- InfoQ、掘金、SegmentFault、博客园、开源中国。
- Stack Overflow/Stack Exchange：技术痛点，不作为面经源。
- Reddit：r/ExperiencedDevs、r/golang、r/LocalLLaMA、r/cscareerquestions。
- Blind：仅在海外/硅谷职场和面试信息优先级上升时启用。

## C. 默认排除/手动引用源

这些不做主动 connector，避免污染：

- 塔子哥/CodeFun2000。
- 代码随想录。
- labuladong。
- Hello 算法。
- CodeTop。
- JavaGuide。
- CS-Notes。
- 八股 PDF。
- 培训号/搬运站/题库聚合站。

例外：

- 用户明确准备笔试/机试时，可临时启用塔子哥、CodeTop、代码随想录。
- 生成学习路线时，可以引用代码随想录、JavaGuide、CS-Notes 等作为“学习资料参考”，但不作为真实情报源。

