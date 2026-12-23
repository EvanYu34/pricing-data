# pricing-data — 给编程代理 (Claude Code / Codex / Gemini · Antigravity) 的工作指南

> 这份是各编程代理共用的说明 (Codex / Antigravity 直接读 AGENTS.md; Claude Code 经 CLAUDE.md 里的 `@AGENTS.md` 读它)。
> 要改说明就改这份, CLAUDE.md 只留 `@AGENTS.md` 一行。

## 一句话

每天自动抓取 Claude / Gemini / OpenAI 模型定价 + 能力，合并写入 `pricing.json`，供下游客户端通过 `raw.githubusercontent.com` HTTP 拉取。

## 技术栈

- Python 3.11+
- 抓取：`requests` + `beautifulsoup4` + `lxml`；动态页用 `playwright` (chromium)
- 主数据源：[litellm 模型目录](https://github.com/BerriAI/litellm)（便宜、覆盖广）
- 抓取作为兜底（覆盖率不够时 fallback 到 `scrapers/capabilities_fallback.py` 硬编码值）
- 部署：纯数据 repo，无服务器；GitHub Actions 日更 → 客户端 HTTP 拉取

## 常用命令

```bash
# 一次性环境准备
pip install -r requirements.txt
pip install -r requirements-dev.txt          # 仅本地开发需要（pytest）
python -m playwright install chromium        # 仅本地使用 Playwright 时

# 跑全部 provider（默认）
python main.py

# 跑单个 provider
python main.py --provider claude
python main.py --provider gemini
python main.py --provider openai

# 本地启用 Playwright（CI 自动开）
USE_PLAYWRIGHT=1 python main.py

# 跑测试
pytest -q                                     # 6 个测试文件
pytest --cov=. --cov-report=term-missing      # 带覆盖率

# 模拟 drift_check（不会真写 pricing.json）
DRY_RUN=true python main.py

# 审计失败时强制提交（应急）
FORCE_COMMIT=true python main.py
```

## 关键文件

- `main.py` — 编排：litellm fetch → scrapers → field-level merge → audit → 门控写入
- `scrapers/litellm_source.py` — litellm 目录拉取与规范化
- `scrapers/{claude,gemini,openai}_scraper.py` — 各家定价页面抓取（兜底用）；Claude 先读官方文档的 Markdown 版（`….md`：型号 + 价格 + 上下文），新型号发布当天就有，读不到才抓网页
- `scrapers/capabilities_fallback.py` — 硬编码能力/上下文窗口/endpoint 数据
- `scripts/audit_pricing.py` — 审计：覆盖率、上游 fetch 状态、价格交叉验证（>5% 分歧报警）
- `utils/json_merger.py` — 字段级合并，保留旧字段不被空值覆盖
- `pricing.json` — 输出产物，**这是用户实际消费的文件**
- `.github/workflows/update_pricing.yml` — 每天 UTC 20:23 (日本时间 5:23, GitHub 常会晚几小时) 自动跑 (用户 2026-12-23 定的, 以前每周一)。不调用任何 AI、不用 API key；每次都会改时间戳，所以每天有一条提交
- `.github/workflows/drift_check.yml` — 每日 UTC 03:00 DRY_RUN 巡检，失败时去重开 issue

## 已知约束 / 坑

- **`pricing.json` 是对外契约**：webapp/客户端会读取它的字段名。改 schema 前必须确认下游消费者（目前已知：`personal-stack-shared/wrapper_client` 可能读取定价）。
  - `wrapper_client` 用它给各工具的 AI 选择器排模型目录 (pricing-data 拉得到时整份替换内置目录); 没选过模型时各工具用的 Gemini 默认 `ai_selector.DEFAULT_GEMINI_MODEL` (2026-11 写死 `gemini-3.8-flash`) 是按这份目录挑的第一个 flash 档 —— 这里删掉 / 改名那个模型, 要同步改 shared 的常量。
- **Gemini 抓取器会扫出残缺 id** (`gemini-25-pro` 丢点、`gemini-3-8-flash` 点变横杠、`gemini-3` 只有系列名、`gemini-3-models` 分类标题、`contributor`):
  `utils/noise_filter.py` 的 `_GEMINI_MALFORMED_RE` 在 merge 时连老条目一起滤掉 (2026-11-12 用户同意删这些条目)。真 id 主版本一位数 + 可选「.小版本」。
- **下线日期跟 litellm** (2026-11-12): litellm 条目的 `deprecation_date` 在 merge 之后标成 `is_deprecated: true` (`main._apply_litellm_deprecations`,
  提前 `DEPRECATION_LEAD_DAYS` = 14 天, 只标 True, 老条目也标)。**只认优先级最高的来源写的日期** (`_PROVIDER_ALLOWLIST` 里排前面的, 即官方 API):
  Vertex / Bedrock / Azure 上同一个模型常常更早下线, 不能拿来标官方 API 的。下游 wrapper_client 不列 `is_deprecated` 的模型。
- **`requirements-dev.txt` 在 CI 不装**：CI 靠 `audit_pricing.py` 兜底，不跑 pytest。本地开发才装 pytest。
- **audit 失败默认回滚**：`main.py` 写完 `pricing.json` 后跑 audit，若失败且非 `FORCE_COMMIT`，自动还原。`drift_check` 用 `DRY_RUN=true` 走相同审计但永远不写。
- **`.commit_message` 和 `AUDIT_REPORT.md` 是运行时产物**：都在 `.gitignore`，本地跑会出现在工作目录但不会被提交。CI 用它们生成提交信息和 job summary。
- **GitHub Actions runner 装了 `gh`**：drift_check workflow 用 `gh` 去重开 issue。本地没有 `gh` 不影响 main.py。

## 部署 / 发布

- 没有服务器部署。`pricing.json` 通过 `git push` 进 `main` 后，客户端从这里拉：
  ```
  https://raw.githubusercontent.com/EvanYu34/pricing-data/main/pricing.json
  ```
- 日更由 `update_pricing.yml` 自动完成；不需要人工 release。

## 项目特定信任分级

> 在 `C:\Users\admin\Documents\Projects\CLAUDE.md` 的通用分级基础上补充。

### 🟢 自动档（我直接做、合并）
- 修单个 scraper 的解析 bug + 加对应测试
- 升级 patch/minor 依赖（CI 全绿）
- 改 `scrapers/capabilities_fallback.py` 里的硬编码值（添新模型、修上下文窗口）
- 优化日志、错误信息措辞
- 改文档（README / CLAUDE.md）

### 🟡 同步档（开 PR 等用户 approve）
- 改 `pricing.json` 的 schema（增删字段、改字段类型）—— **下游消费者会受影响**
- 新增 provider scraper（schema 扩展）
- 改 `scripts/audit_pricing.py` 的告警阈值或规则
- 改 `utils/json_merger.py` 的合并语义
- 改 workflow cron 表达式或 trigger 行为
- 升级依赖大版本

### 🔴 阻塞档（动手前必须问用户）
- 删除 `pricing.json` 中已有的 model 条目（即使上游下线了，也要确认 downstream）
- 改变 raw URL 的稳定性（重命名仓库、改 default branch 等）
- 删除或重写 git 历史

## 评审简化

每次 PR body 里我会附 `/review` 自检结论。对这个项目特别要看的点：
- pricing.json 的 schema 是否真的改了（用 `git diff main -- pricing.json | head -50` 看）
- 新加的 scraper / parser 是否有覆盖测试
- CI workflow 改动是否会影响日更稳定性
