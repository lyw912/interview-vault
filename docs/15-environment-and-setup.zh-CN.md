# 环境与开发前准备

## 必需工具

- Windows PowerShell。
- Git。
- `uv`。
- Python 3.12+，优先由 `uv` 自动管理。

本机检查结果：

- `uv` 已可用。
- Docker 已可用。
- `python --version` 未直接返回可用版本；项目会通过 `uv sync` 准备 `.venv`。

## 不需要 Docker 数据库

v1 使用 SQLite，数据库文件默认是：

```text
data/job_intel.db
```

因此开发前不需要启动 PostgreSQL/MySQL/Redis。Docker 暂时只作为后续隔离外部 worker、浏览器环境或工具服务的备用能力。

## 安装依赖

```powershell
uv sync
```

常用开发命令：

```powershell
uv run job-intel --help
uv run uvicorn job_intel.app.api:app --reload
uv run pytest
uv run ruff check .
uv run ruff format .
```

如果 Windows 本机的系统临时目录权限导致 pytest `tmp_path` 报 `PermissionError`，使用仓库内临时目录运行：

```powershell
uv run pytest --basetemp=.pytest-tmp
```

`.pytest-tmp/` 是本地临时输出，不提交。

Playwright 是可选 fallback：

```powershell
uv sync --extra playwright
uv run playwright install chromium
```

只有在真实平台需要登录修复、JS 渲染或问题诊断时才安装浏览器。

## Secrets

复制 `.env.example` 为 `.env` 后再填真实值。不要提交 `.env`。

本地开发推荐把 cookies/session/API key 放到仓库根目录的 `.secrets/`：

```text
.secrets/
```

`.env` 和 `.secrets/` 都必须被 `.gitignore` 忽略；它们可以放在项目目录里方便本机运行，但不得进入版本库。

最小 `.env`：

```dotenv
JOB_INTEL_ENV=local
JOB_INTEL_DATA_DIR=./data
JOB_INTEL_DATABASE_URL=sqlite:///./data/job_intel.db
JOB_INTEL_SECRETS_DIR=./.secrets
JOB_INTEL_GITHUB_TOKEN=
JOB_INTEL_CNBLOGS_TOKEN=
RUN_LIVE_CONNECTOR_TESTS=0
```

仓库中不得提交：

- cookies。
- passwords。
- API keys。
- Playwright storage state。
- 私密页面完整 raw HTML。

### Zhihu Cookie/Header 配置

离线导入不需要 cookie。只有运行 Zhihu live healthcheck 或后续 live connector 时才需要外部配置。

支持两种本地 ignored 文件：

```text
.secrets\zhihu.cookie
.secrets\zhihu.headers
```

`zhihu.cookie` 只放浏览器 Network 面板中复制出的完整 `Cookie` header 值。

`zhihu.headers` 使用普通 header 行格式：

```text
User-Agent: Mozilla/5.0 ...
Cookie: z_c0=...
Referer: https://www.zhihu.com/...
x-zse-96: ...
```

推荐从浏览器 DevTools 的 Network 面板中选择一次真实搜索/详情 API 请求，复制必要请求头到 `zhihu.headers`。保留 `Cookie`、`User-Agent`、`Referer`、`Origin`、`x-*` 等该请求实际携带的认证/校验头；不要放账号密码或 Playwright storage state。

推荐使用剪贴板导入，避免把 cookie 粘贴到聊天或命令行历史：

```powershell
uv run job-intel import-headers-from-clipboard zhihu
```

该命令从系统剪贴板读取 DevTools 复制出的 request headers，只写入 `.secrets\zhihu.headers` 和脱敏的 `.secrets\zhihu.request.json`。

也可以用环境变量临时提供：

```powershell
$env:JOB_INTEL_SECRETS_DIR="./.secrets"
$env:JOB_INTEL_ZHIHU_COOKIE="z_c0=..."
$env:JOB_INTEL_ZHIHU_USER_AGENT="Mozilla/5.0 ..."
uv run job-intel healthcheck-zhihu
```

优先级：`JOB_INTEL_ZHIHU_COOKIE` > `zhihu.headers` > `zhihu.cookie`。

不要提交这些文件。

### Nowcoder Cookie/Header 配置

离线 fixture replay 不需要 cookie。只有运行 Nowcoder live healthcheck 或后续 live connector 时才需要外部配置。

支持两种本地 ignored 文件：

```text
.secrets\nowcoder.cookie
.secrets\nowcoder.headers
```

`nowcoder.cookie` 只放浏览器 Network 面板中复制出的完整 `Cookie` header 值。

`nowcoder.headers` 使用普通 header 行格式：

```text
User-Agent: Mozilla/5.0 ...
Cookie: NOWCODERUID=...
Referer: https://www.nowcoder.com/...
x-requested-with: XMLHttpRequest
```

推荐从浏览器 DevTools 的 Network 面板中选择一次真实搜索/帖子详情请求，复制必要请求头到 `nowcoder.headers`。保留该请求实际携带的 `Cookie`、`User-Agent`、`Referer`、`Origin`、`x-*` 等头；不要放账号密码或浏览器 profile。

推荐使用剪贴板导入：

```powershell
uv run job-intel import-headers-from-clipboard nowcoder
```

该命令只写入 `.secrets\nowcoder.headers` 和脱敏的 `.secrets\nowcoder.request.json`，不会打印 cookie。

当前 live healthcheck 使用牛客 PC 搜索接口：

```text
POST https://gw-c.nowcoder.com/api/sparta/pc/search
```

如果需要登录修复，也可以使用 CLI 辅助导出：

```powershell
uv run job-intel browser-login-export nowcoder
```

该命令会打开牛客登录页，等待 `profile/user-info-v2` 确认真实登录后，再跳转到搜索页并捕获 `/api/sparta/pc/search` 请求头。不要把导出的 `.secrets\nowcoder.headers` 提交到仓库。

也可以用环境变量临时提供：

```powershell
$env:JOB_INTEL_SECRETS_DIR="./.secrets"
$env:JOB_INTEL_NOWCODER_COOKIE="NOWCODERUID=..."
$env:JOB_INTEL_NOWCODER_USER_AGENT="Mozilla/5.0 ..."
uv run job-intel healthcheck-nowcoder
```

优先级：`JOB_INTEL_NOWCODER_COOKIE` > `nowcoder.headers` > `nowcoder.cookie`。

不要提交这些文件。

### LeetCode Cookie/Header 配置

LeetCode Discuss fixture replay 不需要 cookie。只有运行 live healthcheck 或后续 live connector 时才需要外部配置。

支持两种本地 ignored 文件：

```text
.secrets\leetcode.cookie
.secrets\leetcode.headers
```

`leetcode.cookie` 只放浏览器 Network 面板中复制出的完整 `Cookie` header 值。

`leetcode.headers` 使用普通 header 行格式：

```text
User-Agent: Mozilla/5.0 ...
Cookie: LEETCODE_SESSION=...; csrftoken=...
Referer: https://leetcode.cn/discuss/interview-experience
x-csrftoken: ...
```

推荐从浏览器 DevTools 的 Network 面板中选择一次 LeetCode China GraphQL discuss 请求，复制必要请求头到 `leetcode.headers`。通常 cookie 之外还需要 CSRF 相关头；以浏览器真实请求为准。

推荐优先使用常用浏览器登录后复制请求头，再导入：

```powershell
uv run job-intel import-headers-from-clipboard leetcode
```

该命令要求 request headers 中包含 `LEETCODE_SESSION`，并会从 `x-csrftoken` 或 `csrftoken` cookie 中写入 CSRF 头。它只写 `.secrets\leetcode.headers` 和脱敏的 `.secrets\leetcode.request.json`。

当前 live healthcheck 使用 LeetCode China 讨论区 GraphQL：

```text
POST https://leetcode.cn/graphql/
operationName: discussPostItems
```

如果常用浏览器导入不可用，也可以使用 CLI 辅助导出：

```powershell
uv run job-intel browser-login-export leetcode
```

该命令会打开 LeetCode China 登录页，等待 `globalData.userStatus.isSignedIn = true` 后，再跳转讨论区并捕获 `/graphql/` 请求头。`gr_user_id` 等分析 cookie 不代表已登录；如果超时未确认登录，命令不会导出 headers。

如果遇到滑块、验证码或“真人验证”，不要反复自动重试。停止当前流程，稍后用常用浏览器完成登录，再使用 `import-headers-from-clipboard` 导入真实请求头。项目不会绕过验证码或访问控制。

也可以用环境变量临时提供：

```powershell
$env:JOB_INTEL_SECRETS_DIR="./.secrets"
$env:JOB_INTEL_LEETCODE_COOKIE="LEETCODE_SESSION=..."
$env:JOB_INTEL_LEETCODE_USER_AGENT="Mozilla/5.0 ..."
uv run job-intel healthcheck-leetcode-discuss
```

优先级：`JOB_INTEL_LEETCODE_COOKIE` > `leetcode.headers` > `leetcode.cookie`。

不要提交这些文件。

### 全平台健康检查与风控处理

单个平台可以继续使用：

```powershell
uv run job-intel healthcheck-zhihu
uv run job-intel healthcheck-nowcoder
uv run job-intel healthcheck-leetcode-discuss
uv run job-intel healthcheck-github
```

需要统一检查并写入 SQLite `source_health` 时使用：

```powershell
uv run job-intel healthcheck-all
```

该命令会对已实现 connector 执行显式 live healthcheck，并把状态归类为：

- `healthy`: 当前可用。
- `auth_required`: cookie/header/token 需要人工刷新。
- `rate_limited`: 已触发限流，记录 `next_allowed_at` 后退避。
- `blocked`: 触发 captcha、滑块、真人验证或风控，停止自动重试并进入人工处理。
- `disabled`: 当前 source/endpoint 不再支持自动采集，需要替代 source 或人工决策。
- `degraded`: 网络、schema、parse 等需要诊断或 connector review。

显式 healthcheck 不会绕过验证码或访问控制。自动调度/worker 后续应读取 `source_health`，避免在 `blocked`、`auth_required` 或 `rate_limited` 窗口内继续请求同一 source。

### GitHub Token 配置

GitHub fixture replay 不需要 token。只有运行 live healthcheck 或后续 live connector 时才需要外部配置。

支持本地 ignored 文件：

```text
.secrets\github.token
```

也可以用环境变量临时提供：

```powershell
$env:JOB_INTEL_SECRETS_DIR="./.secrets"
$env:JOB_INTEL_GITHUB_TOKEN="github_pat_..."
uv run job-intel healthcheck-github
```

优先级：`JOB_INTEL_GITHUB_TOKEN` > `github.token`。

不要提交 token 文件。

### Cnblogs Token 配置

博客园 fixture replay 不需要 token。只有运行 live healthcheck 或后续 live connector 时才可能需要 OpenAPI token。

支持本地 ignored 文件：

```text
.secrets\cnblogs.token
```

也可以用环境变量临时提供：

```powershell
$env:JOB_INTEL_SECRETS_DIR="./.secrets"
$env:JOB_INTEL_CNBLOGS_TOKEN="..."
uv run job-intel healthcheck-cnblogs
```

优先级：`JOB_INTEL_CNBLOGS_TOKEN` > `cnblogs.token`。

不要提交 token 文件。

## Live Tests

真实平台测试默认关闭：

```powershell
$env:RUN_LIVE_CONNECTOR_TESTS='1'
uv run pytest tests/live
```

live tests 必须显式开启，且不能依赖明文账号密码。

## P0 前置状态

完成本准备后，P0 可以直接从以下内容开始：

- `src/job_intel/` 代码骨架。
- `tests/` 测试骨架。
- `data/archive/` 本地归档路径。
- `calibration/batches/` 和 `calibration/decisions/` 文件协议目录。
- root `docs/` 的产品、架构、schema、source、scoring、workflow 文档。
