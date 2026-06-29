# P0-Pn 完整实现计划

## 原则

按风险和可验证闭环排优先级，不按自然周排计划。

核心顺序：

1. 先证明运行控制面：task queue、恢复、预算、去重、安全、回放。
2. 再证明数据模型、评分、偏好学习、归档和准备效果闭环。
3. 再接入真实平台 connector。
4. 再扩展评论、证据链、论文代码和 Obsidian。
5. 最后做 UI、向量检索、自动化 digest 和更多平台。

## P0: 本地闭环骨架

目标：不碰真实登录平台，先证明系统核心闭环和运行控制面成立。

P0 必须按 `docs/19-slice-execution-workflow.zh-CN.md` 中的推荐 slice 顺序推进，不要一次性实现整个 P0。

范围：

- 初始化 Python/uv 项目。
- 建 SQLite schema。
- 建文件归档目录。
- 实现 SQLite task queue 最小模型：
  - lease。
  - heartbeat。
  - retry/backoff。
  - idempotency key。
  - max attempts。
  - dead letter。
- 实现 expansion budget 最小模型：
  - max depth。
  - max fanout。
  - max total tasks。
  - LLM/token/network/archive 计数。
  - stop_reason。
- 实现 source/connector failure taxonomy。
- 实现 LLM run 记录和 prompt/schema/input/output/validation 记录。
- 实现 manual URL import。
- 加 10-20 条手工 fixture。
- 实现 Discovery Result -> Candidate。
- 实现 rating bundle 和 priority_tier 派生。
- 实现 target_profile、prep_gap、prep_task、interview_question_map 的最小 schema。
- 能解释一个 item 对哪个准备目标有用。
- 实现 calibration batch 导出。
- 用 Codex skill 生成 decision file。
- 实现 decision file 导入。
- 生成 `feedback_rule` 和 `preference_event`。
- 在控制面验证后，导出一个 Obsidian Markdown 样例。

退出标准：

- task lease 过期后可恢复。
- 同一 URL 重复导入只生成一个 candidate。
- expansion budget 达到深度/数量限制后停止并记录原因。
- LLM schema validation failure 不入库。
- 能解释一个候选为什么是 P0/P1/P2/P3/P4。
- 能解释一个候选对应的 target_profile、prep_gap 或 prep_task。
- 能把用户一次 grill-me 修正落成规则。
- 能回放 fixture 并得到稳定结果。
- 能导出带 frontmatter 的 Markdown。

不要做：

- 不做真实知乎/牛客登录。
- 不做复杂 UI。
- 不做向量库。
- 不做全量评论。
- 不做 Playwright。
- 不做自动学习计划。
- 不做复杂复习 UI。

## P1: 知乎偏好冷启动

目标：利用用户已有知乎收藏/搜索，建立中文偏好初始样本。

范围：

- 先产出知乎 source report 和 fixture contract。
- 知乎手动导入路径。
- 如果可行，支持 cookie/http 获取收藏夹或搜索结果。
- 抽取标题、作者、摘要、正文、链接、评论元信息。
- 识别面经、学习路线、工程师判断、弱信号。
- 将高价值内容映射到 prep_gap、prep_task 或 interview_question_map。
- 生成第一批用户偏好规则。

退出标准：

- 能稳定导入一批知乎候选。
- 能区分高价值长文、泛泛观点、营销/搬运。
- 能产生可用的 P0/P1/P4 样例。
- 能产生可用的准备任务或问题图样例。
- cookie expired、rate limited、blocked/captcha、parse_empty、schema_changed 都有明确状态，不污染评分。

不要做：

- 不绕验证码。
- 不大规模抓取。
- 不强行全量评论。

## P2: 牛客面经 connector

目标：接入最核心中文面经来源。

范围：

- 牛客搜索/列表页/详情页调研。
- cookie/http 优先。
- 面经标题、公司、岗位、轮次、题目、评论元信息抽取。
- 面试题和追问链路结构化。
- 公司/岗位/轮次索引。
- 生成 interview_question_map 和 prep_task。

退出标准：

- 能从牛客候选生成“面试到底问什么”知识项。
- 能识别一手面经、二手搬运、低质量水帖。
- 能把评论补充作为 `comment_supplement`。
- 能发现高频追问链和目标岗位准备缺口。

## P3: LeetCode Discuss connector

目标：补充英文/国际面试经验和公司标签题。

范围：

- LeetCode Discuss 搜索/GraphQL/页面调研。
- 公司、岗位、题型、时间、标签抽取。
- 和牛客面经做中英文问题聚类。
- 识别算法题、系统设计、行为面、经验复盘。

退出标准：

- 能检索目标公司/岗位相关 discussion。
- 能抽取题目和经验复盘。
- 能与中文面经形成互补。

## P4: GitHub 工程问题 connector

目标：接入 AI Agent 和后端真实工程痛点。

范围：

- GitHub Issues/Search/Discussions。
- LangChain/LangGraph/LlamaIndex/CrewAI/AutoGPT/OpenAI 相关 repos。
- Go/backend infra repos。
- issue 状态、维护者回复、workaround、PR/release note 链接。
- framework pain point 知识项。

退出标准：

- 能把 issue/discussion 转成“真实痛点和最佳实践”。
- 能识别 maintainer comment、workaround、版本限制。
- 能触发 repo/issue/PR expansion task。

## P5: 论文/代码证据链

目标：从高价值 AI Agent/后端主题扩展到论文和代码。

范围：

- arXiv。
- Semantic Scholar。
- Papers with Code。
- GitHub repo search。
- paper -> code -> issue -> best practice 证据链。

退出标准：

- 能根据一篇内容发现相关论文。
- 能找对应代码仓库。
- 能把论文/代码/issue 作为 evidence chain。

## P6: HN 与后续正式扩充池

目标：扩展工程观点和海外技术讨论。

范围：

- HN Algolia。
- V2EX。
- OpenAI Community。
- LangChain Forum。
- Hugging Face Forum。
- 1Point3Acres。
- Reddit/Blind 仅在目标变化时启用。

退出标准：

- 每个新 source 先产出 source report。
- 通过 fixture 测试后再进入正式调度。
- 能明确它服务哪些问题域。

## P7: 消费端和自动化

目标：让知识库真正可用，而不是只能看数据库。

范围：

- 本地 Web/CLI 检索。
- 精读队列。
- prep task queue。
- review card queue。
- interview question map view。
- project deep-dive asset view。
- digest。
- Obsidian projection。
- Dataview index notes。
- stale note 更新。
- 可选 Local REST API/MCP。
- 后续向量检索和 rerank。

退出标准：

- 用户能从 UI/CLI/Obsidian 找到 P0/P1 内容。
- 能按公司、岗位、技术、问题域查看知识项。
- 能看到规则为什么影响排序。
- 能看到 JD coverage、gap closure、question map coverage、review backlog。

## 横切任务

每个阶段都要做：

- fixture tests。
- connector healthcheck。
- schema migration。
- prompt/schema versioning。
- source content safety。
- secrets 不入库。
- replayable scoring。
- error logging。
- task/resource budget tests。
- prompt/data safety tests。
- preparation outcome metrics。
