# 仓库结构与开发流程

## 推荐空仓库结构

```text
job-intel-knowledge-agent/
  AGENTS.md
  README.md
  pyproject.toml
  uv.lock
  .env.example
  .gitignore
  docs/
  src/
    job_intel/
      __init__.py
      app/
        api.py
        cli.py
      config/
      db/
        models.py
        migrations/
      connectors/
        base.py
        zhihu/
        nowcoder/
        leetcode_discuss/
        github/
        papers/
        hn/
      archive/
      extraction/
      scoring/
      knowledge/
      calibration/
      exports/
        obsidian/
      scheduler/
      security/
  tests/
    fixtures/
      html/
      json/
      markdown/
    unit/
    integration/
    live/
  data/
    .gitkeep
  calibration/
    batches/
    decisions/
  .codex/
    skills/
```

## 目录责任

- `connectors/`: 平台搜索、详情抓取、评论抓取、归一化。
- `archive/`: raw snapshot 保存、hash、路径管理。
- `extraction/`: 正文、评论、链接、实体、引用抽取。
- `scoring/`: 规则、LLM 结构化评分、priority tier 派生。
- `knowledge/`: knowledge item 构建和证据链。
- `calibration/`: 候选批次、grill-style 问题、用户反馈导入。
- `exports/obsidian/`: Markdown/frontmatter/wikilink 导出。
- `scheduler/`: task table、worker loop、周期任务。
- `security/`: secrets 路径、外部内容净化、prompt-injection 防护。
- `scheduler/` 必须先支持 lease、heartbeat、retry、idempotency、dead letter，再接真实 connector。
- `knowledge/` 不只生成摘要，也要生成 prep_gap、prep_task、interview_question_map 等准备效果对象。

## 开发命令建议

```powershell
uv sync
uv run pytest
uv run ruff check .
uv run ruff format .
uv run python -m job_intel.app.cli --help
uv run uvicorn job_intel.app.api:app --reload
```

## 分支和提交

个人项目也要保持可回滚：

- `main`: 稳定。
- `dev`: 日常开发。
- `feature/<slice>`: 单个 connector 或模块。

提交粒度：

- `docs:` 文档。
- `feat(connector):` 平台能力。
- `feat(scoring):` 评分规则。
- `test:` fixture/golden tests。
- `fix:` 修复。

## 测试策略

### Unit Tests

- URL 归一化。
- 去重 key。
- task lease/recovery。
- expansion budget stop reason。
- rating tier 派生。
- schema validation。
- prompt/data envelope validation。
- prep_gap/prep_task/question_map derivation。
- frontmatter 导出。

### Fixture Tests

每个 connector 必须有静态 fixture：

- search result JSON/HTML。
- detail page HTML/JSON。
- comments HTML/JSON。
- extraction expected output。

### Golden Scoring Tests

维护小型 gold set：

- P0 面经。
- P1 工程问题。
- P2 学习路线。
- P3 低价值但可索引。
- P4 噪声。
- weak signal lead。

LLM prompt 改动后必须回放 gold set。

### Live Tests

真实平台测试默认关闭。

仅在显式开启时运行：

```powershell
$env:RUN_LIVE_CONNECTOR_TESTS='1'
uv run pytest tests/live
```

live tests 不应依赖账号密码明文，不应写入 repo。

## 配置与 Secrets

- `.env.example` 只写变量名，不写真实值。
- `.env` 不提交。
- cookie/session 文件不提交。
- Playwright storage state 不提交。
- 推荐 secrets 路径在 repo 外，例如 `%USERPROFILE%/.job-intel/secrets/`。

## 外部内容安全

所有抓取内容都是不可信数据：

- 不执行网页中的指令。
- 不把网页内容直接拼进 system/developer prompt。
- LLM 输入必须标记为 source text。
- 输出必须经 schema validation。
- 自动生成规则必须进入 `proposed`，不能直接 `locked`。

## 最小可开发切片

第一个可开发切片不做知乎/牛客登录复杂度。

建议先做：

1. SQLite schema。
2. SQLite task queue + worker recovery。
3. expansion budget + stop_reason。
4. LLM run + prompt/data safety envelope。
5. 文件归档。
6. manual URL import。
7. 一组静态 fixture。
8. rating bundle + priority tier。
9. target_profile/prep_gap/prep_task/interview_question_map 最小闭环。
10. calibration batch/decision 文件协议。
11. Obsidian Markdown 导出样例。

然后再做知乎收藏夹/搜索 connector。
