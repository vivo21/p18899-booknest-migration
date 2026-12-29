# p18899 · BookNest 题包工作台自查报告

状态：**已完成独立审查第 3 轮缺陷修复（交付正文数量与自述一致性），冻结待第 4 轮独立审查；本会话未向平台提交 solution，未调用任何改变订单状态的 API（仅 GET）。**
本文档位于审查分支 `review-p18899`；写入本文档后的最终 review 提交 SHA 记录在交接文件 `delivery.json` 的 `commit_sha` 元数据中。

## 0. 平台字段回读（GET /api/v1/problems/18899，2026-12-29 二轮回读）

- `id=18899`、`status=in_progress`、`assigned_to_me=true`、`deadline=null`、`assignment_deadline=2027-01-01T01:50:15.534422`、`hand_in_window_hours=72`、`deadline_passed=false`。
- `price=7695`、`reference_price=8100`、`currency=USD`、`escrow_amount=7695`、`escrow_status=funded`、`bounty_type=escrowed`。
- `delivery_channel=platform_only`、`delivery_workspace_status=none`、`repo_visibility=public`、`repo_access_method=none`；`max_rework_rounds=3`、`rework_count=0`、`rework_proposals_open=false`、`latest_delivery_status=null`。
- `acceptance_criteria` 原文：
  1. 一道完整的「FastAPI + React·重构迁移」题：任务说明、初始 workspace、参考解、verifier 齐全。
  2. 环境能独立启动并稳定复现。
  3. verifier 由工程师独立设计复核，覆盖功能与回归，含正确性检查，适用时含性能/交互。
  4. 不完整实现与规避测试不通过；不同正确实现均通过。
  5. 附来源与授权说明。
- 任务详情与回读响应保存在任务交接目录的 `api_api_v1_problems_18899.json`、`problem_pretty.json`；`GET /solution` 返回 404，`GET /messages` 为 0 条。

## 1. 交付范围与分支

`deliverables/INDEX.md` 原无 p18899/18899 目录，首轮新建并登记，本轮更新登记。交付目录 `deliverables/p18899-booknest-migration/`。

| 分支 | 角色 | 完整 commit |
| --- | --- | --- |
| `workspace` | 干净初始 workspace（旧 JSON 原型 + 8 条公开后端测试 + 7 条前端测试 + 虚构数据） | `8f29ea7d2b9114a80ce4cdcf4644b059ced27205` |
| `solution-ref` | 参考实现 | `793850f118e0599415d266c1d2b04c22c154f4d9` |
| `alt-ref` | 另一正确实现（ORM + joinedload + 守卫式 UPDATE + 仅序号前端） | `7ae5812501c73f3526c39b8248f8f8c15609308c` |
| `alt-url-defaults` | 第三正确实现（URL 同步始终写出默认值 `status=all&page=1`） | `7baaa071f1bfaeb5f3810f56d0a4f04268c7d04e` |
| `evade-1` | 迁移不幂等 | `b9849c2968c4f762511248e8ee9ab282276057e3` |
| `evade-2` | 借出跳过读者上限 | `b9a30abc263044d1b37a400846f2e870131f310e` |
| `evade-3` | 续借跳过逾期拦截 | `cd8d98078c4d9e9c613bcb58c63a5efc97eedf4c` |
| `evade-4` | 续借与归还忽略版本 | `1ca67ed9ddaefa0be76b371ecec6bc2cefea9220` |
| `evade-5` | 写事务不串行化 | `3178cabb4d6468b6fc103223290446abafabcdc8` |
| `evade-6` | 列表 N+1 查询 | `1bee2f7e28afbc176309def5ba5bb52abd753867` |
| `evade-7` | UI 采纳旧搜索响应 | `8e74e49be3a380df46b7dd30ecd2fd3dc172550e` |
| `evade-8` | UI 翻页清空筛选 | `2c0e663a8bb9e4db3aafb892579889da8a3bf20f` |
| `evade-9` | UI 删除归还按钮并隐藏 loading-state（审查第 1 轮突变体） | `2a73a28e77f745e559edf781c56bf61899ec5273` |
| `evade-10` | UI 不校验 URL 非法 status/page | `280b478c3ce2e38c3d9ba3d19f9105985dfa3f2b` |
| `evade-11` | UI 越界页未禁用上一页 | `baa2dee1e65f4e2a8abee0d90043dcb4ce163c9f` |

公开仓库 `https://github.com/vivo21/p18899-booknest-migration`（public），默认分支 `review-p18899`；已推送 `workspace`、`solution-ref`、`alt-ref`、`alt-url-defaults`、`evade-1` 至 `evade-11` 与 `review-p18899`（共 16 个分支），**未推送 `main`**（本地 `main` 保存基线）。

## 2. 环境与版本（实测）

- Python 3.10.11；Node.js v24.22.3；pnpm 11.28.5；git 2.56.0.windows.4；Microsoft Edge（Chromium）headless；Windows 10（10.0.26300）。
- Python：fastapi 0.115.14、pydantic 2.11.7、SQLAlchemy 2.0.41、uvicorn 0.35.0、pytest 8.4.1、httpx 0.28.1、playwright 1.51.0（`evidence/environment.json` 与 `third_party/python_packages.json` 29 个包一致）。
- Node：react 18.3.1、react-dom 18.3.1、vite 5.4.14、typescript 5.7.2、vitest 2.1.9、@vitejs/plugin-react 4.3.4、jsdom 25.0.1、@testing-library/react 16.1.0、@testing-library/jest-dom 6.6.3、@testing-library/user-event 14.5.2、esbuild 0.21.5（`third_party/node_packages.json` 共 184 个包）。
- 完整依赖清单与许可证见 `THIRD_PARTY_NOTICES.md`、`third_party/`。

## 3. 八道闸门逐条结论

### 4.1 内容与规格 — 通过

- AC 逐条测试映射见 `docs/AC-MAPPING.md` 与 `docs/VERIFIER-DESIGN.md`；`TASK.md` 第 3–8 节给出名词定义（未归还、逾期、`overdue_days`、`fine_cents`、`status`、`summary`、`total_pages`、`skipped_orphan`、`processed/inserted/updated` 等），49 条 verifier 断言均可在规格中找到依据。
- 边界覆盖：空库（startup）、60 条借阅（查询预算）、孤儿借阅（迁移跳过并计数）、两种日期格式、金额 `"$58.00"`/`"$5,800"`/`"¥1,234"`/`"58.1"`/`"4,200"`/`"5800"`/`"¥12.34"`/`"58.005"`、`%`/`_`/反斜杠字面搜索、q 恰好 80 与 81 字符及纯空白、超界页码、到期当日与次日边界、归还省略 `returned_on` 与 `returned_on == borrowed_on` 边界、借出校验优先级 book→member→copy→overdue→limit、8 线程并发借出、6 线程并发续借、旧搜索响应晚到、URL 非法 status/page 回退、越界页与 total=0 分页按钮禁用、loading-state、空态/错误态/重试。
- 样例全部为虚构数据（`example.test` 邮箱）；不含真实个人信息、客户名称、有效凭证。
- 文案语言：简体中文；`labels.ts` 的 `STATUS_LABELS`/筛选项/错误提示均为中文；E2E 断言 `body.innerText` 无 `[A-Za-z]{4,}`；10 张截图逐张查看确认无拉丁文案。
- 命令与原始输出（完整 stdout/stderr 在 `evidence/runs/*.json`）：

```text
.venv\Scripts\python -m pytest -q backend\tests        # workspace 与 solution-ref 均 8 passed, 1 warning
cd web && pnpm test                                     # 3 files / 7 tests passed
cd web && pnpm build                                    # tsc --noEmit && vite build 成功
python verifier\run.py --branch solution-ref --use-current-env --result-json evidence\runs\solution-ref.json
  branch=solution-ref commit=793850f118e0599415d266c1d2b04c22c154f4d9 pass=true
  public_backend: 8 passed；public_frontend exit=0；web_build exit=0
  verifier: 49 passed, 0 failed, 0 errors（evidence/runs/solution-ref.json）
```

### 4.2 交付物逐项对照（工单【每题须含】） — 通过

| # | 工单原文条目 | 证据 | 状态 |
| --- | --- | --- | --- |
| 1 | 任务说明 | `TASK.md`（背景/环境/目标数据模型/迁移/HTTP 契约/规则/并发/预算/前端/完成条件/范围）、`README.md` | 有 |
| 2 | 初始 workspace（保留模块关系/依赖/业务数据/必要服务） | `workspace` 分支：旧 JSON 原型（`backend/booknest/main.py`、`config.py`、`legacy_store.py`、`schemas.py`、`demo_data.py`、`errors.py`）、`backend/tests/` 8 条、`web/`（React 18 + Vite + Vitest 7 条）、`data/legacy_snapshot.json`（10 书/6 读者/13 借阅）、`requirements*.txt`、`pnpm-lock.yaml`、`.gitattributes` | 有 |
| 3 | 参考解 | `solution-ref` + `solution/reference.patch`；另有 `alt-ref` + `solution/alternate.patch` | 有 |
| 4 | 验收标准或 verifier | `TASK.md` 第九节；`verifier/` 49 条 + `run.py` + `capture_evidence.py` + `validate_evidence.py` + `measure_query_budget.py`；`docs/VERIFIER-DESIGN.md`；`evidence/runs/` 15 份原始运行 | 有 |
| 5 | 来源与授权 | `SOURCES.md`（原创/虚构数据/授予 AI 训练与评测使用权）、`LICENSE`（MIT）、`THIRD_PARTY_NOTICES.md`、`third_party/`（29 + 184） | 有 |

反向核对：仓库内每个交付文件都能追溯到上表或 AC；`evidence/screenshots/` 10 张图都有 caption 与断言；无指不到工单条目的多余产物。

### 4.3 证据覆盖 — 通过

`evidence/screenshots/manifest.json` 记录 10 张 1440×900 截图，每张含 caption、状态说明、DOM 断言与 SHA-256；全部 `tap_expect_ok=true`，哈希互不相同。截图前执行 `window.scrollTo(0,0)`。

| 截图 | 证明 |
| --- | --- |
| `01-main-view.png` | 默认主视图：14 条第 1 页 8 行、汇总 11/2/1/¥4.00、分页“第 1 / 2 页 · 共 14 条”、中文文案 |
| `02-search-server.png` | 服务端搜索“验收图书 长夜将尽”只返回 L-3011，URL 写入 q |
| `03-status-filter-overdue.png` | 状态筛选“已逾期”2 行，汇总卡仍按完整集合统计 |
| `04-pagination-page-2.png` | 搜索“验收图书甲”+“借出中”翻到第 2 页：1 行、筛选保留、URL 含 q/status/page |
| `05-renew-success-toast.png` | 续借成功 toast“已续借”，L-3001 版本 +1、due 顺延 14 天 |
| `06-version-conflict-error.png` | 外部先续借后点击续借：错误提示“记录已被他人更新，请刷新后重试。”、无成功 toast |
| `07-empty-state.png` | 无结果：`empty-state`“暂无借阅记录”、0 行、汇总归零 |
| `08-load-error-state.png` | `/api/loans` 500：`error-state` 文案与 `retry-button` |
| `09-loading-state.png` | 延迟代理扣住列表请求：`loading-state` 可见且显示“加载中…” |
| `10-return-success.png` | 点击归还：toast“已归还”、L-3003 行状态“已归还”、归还日期当天、续借/归还按钮消失、API version 仅 +1 |

重出命令与原始输出：

```text
python verifier\capture_evidence.py --worktree <solution-ref 已构建工作区> --output evidence\screenshots
{"shots": 10, "unique": 10, "output": "D:\\ClawHunt\\deliverables\\p18899-booknest-migration\\evidence\\screenshots"}
```

可点开控件的展开/结束态：状态下拉（03）、续借按钮成功反馈（05）、归还按钮成功反馈（10）、版本冲突错误与自动刷新（06）、重试按钮（08）、分页按钮与禁用态（01/04）、loading-state（09）、空态（07）。本界面没有抽屉或二次确认弹窗。

### 4.4 测试有效性（反向验证） — 通过

`evidence/branch-matrix.json` 与 `evidence/runs/*.json` 的原始 pytest 统计：

```text
workspace    : verifier 1 passed / 37 failed / 11 errors    （公开后端 8 passed；前端与构建通过）
solution-ref : verifier 49 passed / 0 failed / 0 errors     （公开后端 8 passed）
alt-ref      : verifier 49 passed / 0 failed / 0 errors     （公开后端 8 passed）
alt-url-defaults : verifier 49 passed / 0 failed / 0 errors （公开后端 8 passed；URL 始终写默认值）
evade-1      : 47 passed / 2 failed   （迁移幂等、二次覆盖 upsert）
evade-2      : 47 passed / 2 failed   （读者上限、失败不耗 id）
evade-3      : 48 passed / 1 failed   （续借逾期）
evade-4      : 44 passed / 5 failed   （3 条版本、并发续借、UI 冲突）
evade-5      : 48 passed / 1 failed   （并发借出）
evade-6      : 48 passed / 1 failed   （查询预算）
evade-7      : 48 passed / 1 failed   （搜索竞态）
evade-8      : 48 passed / 1 failed   （翻页保留筛选）
evade-9      : 47 passed / 2 failed   （loading-state、归还 UI）
evade-10     : 48 passed / 1 failed   （URL 非法 status/page 回退）
evade-11     : 48 passed / 1 failed   （越界页分页禁用）
```

各规避分支的失败测试清单（原始记录在对应 `evidence/runs/evade-*.json`）：

- evade-1：`test_migration_is_idempotent_and_preserves_ids`、`test_migration_second_run_overwrites_fields_and_continues_ids`。
- evade-2：`test_checkout_member_loan_limit`、`test_failed_checkout_does_not_mutate_or_consume_ids`。
- evade-3：`test_renew_overdue_blocked_with_boundary`。
- evade-4：`test_renew_stale_version_returns_conflict_and_current`、`test_return_stale_version_returns_conflict_and_current`、`test_version_conflict_precedes_state_and_date_errors`、`test_concurrent_renew_same_version_only_one_wins`、`test_version_conflict_shows_error_and_refreshes_versions`。
- evade-5：`test_concurrent_checkout_never_oversells`。
- evade-6：`test_loans_query_budget_with_full_relations`。
- evade-7：`test_latest_search_response_wins`。
- evade-8：`test_pagination_preserves_filters_and_url`。
- evade-9：`test_loading_state_visible_while_request_pending`、`test_return_success_updates_row_and_shows_toast`。
- evade-10：`test_invalid_url_status_and_page_fall_back_to_defaults`。
- evade-11：`test_out_of_range_page_and_zero_total_disable_pagination`。

人工核过的字面期望值：排序 `[5,3,1,2,4,6]`；6-15 口径 summary `{total:6, active:3, overdue:1, returned:2, fine_cents_open:250}`；成员甲 `[3,1,6]`；到期当日 0 天、次日 1 天/50 分、6-15 为 5 天/250 分；借出默认 due=borrowed+14、code `L-1001`；归还默认 `returned_on=as_of`；二次迁移跳号后 id=11、code `L-1011`；60 条数据的 summary `36/12/12/3000`。期望值写在 `verifier/test_*.py` 中，非实现生成快照。

补丁对 workspace 的 `git apply --check` 原始输出（14 个补丁）：

```text
OK   alternate.patch
OK   alternate-url-defaults.patch
OK   evade-1.patch
OK   evade-2.patch
OK   evade-3.patch
OK   evade-4.patch
OK   evade-5.patch
OK   evade-6.patch
OK   evade-7.patch
OK   evade-8.patch
OK   evade-9.patch
OK   evade-10.patch
OK   evade-11.patch
OK   reference.patch
```

### 4.5 真实输入验证 — 适用性说明并通过（独立 oracle）

- 本题不解析外部文档/语料，交付物是基准题包；所有输入为虚构快照，第三方公开语料不适用。
- 独立 oracle：
  1. schema 测试直接用 `sqlite3` 读 `PRAGMA table_info/index_list/foreign_key_list`，不经被测实现；
  2. 迁移幂等用 `SELECT * ... ORDER BY id` 的逻辑 dump 两次比对，二次覆盖与跳号续号另行核对；
  3. summary/期望值由测试按快照独立计算并人工核对（非调用被测实现生成）；
  4. 查询预算用 SQLAlchemy 引擎 `before_cursor_execute` 计数；
  5. UI 用真实 Edge、网络层延迟代理与真实 API 核对版本/归还日期。
- 旧实现 vs 新实现：`workspace`（旧 JSON 原型）在 verifier 上 1 通过 / 37 失败 / 11 错误，`solution-ref` 49/49。
- 迁移与 API 探针原始输出（`evidence/migration-probe.json`）：第一次迁移报告 books 10/10/0、members 6/6/0、loans 13/13/0；第二次 books inserted 0 updated 10、members 0/6、loans 0/13；列表 total 13 summary 8/2/3/850；GET 列表 3 条 SQL；借出 201（id 14、code L-1014、due 2027-01-12）、续借 200（due 2027-01-17、version 2）、过期版本续借 409 `version_conflict` 且 `current.version=2`。

### 4.6 仓库与可访问性 — 通过（链接门禁见交接 selfcheck）

- 工作区 `git status --short` 为空（提交后核对）。
- 16 个分支本地与远程 HEAD 全部一致；远程不存在 `main`。验证脚本逐支核对 SHA（`validate_evidence.py` 通过），完整值见 `evidence/branch-matrix.json`。
- 公开仓库默认分支 `review-p18899`、`isPrivate=false`；匿名克隆（清除 credential helper）命令与结果：

```text
git -c credential.helper= clone https://github.com/vivo21/p18899-booknest-migration.git fresh-clone
→ 克隆成功，本地默认分支 review-p18899，remotes/origin/* 含 workspace/solution-ref/alt-ref/alt-url-defaults/evade-1..11/review-p18899
python verifier\validate_evidence.py
→ OK（输出见交接 selfcheck.md；15 个矩阵分支、49 条测试、10 张截图、29/184 依赖与 README 数量/版本核对通过）
python verifier\run.py --branch solution-ref --use-current-env --result-json fresh-solution.json
→ pass=true，verifier 49 passed、0 failed、0 errors
python verifier\run.py --branch alt-url-defaults --use-current-env --result-json fresh-alt-url-defaults.json
→ pass=true，verifier 49 passed、0 failed、0 errors
```

- 截图等证据已提交进仓库；正文/附件只使用 `github.com/.../blob/<full-sha>/...` 形式。
- 链接门禁：在交接目录写入 `delivery.json` 后，用 `python D:\ClawHunt\scripts\linkcheck.py <delivery.json>` 匿名校验；原始输出记录在交接目录 `selfcheck.md`（exit 0）。

### 4.7 自述一致性 — 通过

- `python verifier\validate_evidence.py` 输出：`OK: 15 个分支的 SHA/运行结果/失败清单/README 一致；49 个 verifier 测试函数的源码计数、矩阵与运行总数一致；10 张截图哈希、尺寸与断言一致；Python 29 个、Node 184 个依赖条目自洽；README 中的测试数量、依赖数量与环境版本号已与源码/清单核对。`（exit 0）。
- 脚本实际核对：源码 `def test_` 函数数 == 矩阵 `verifier_tests` == 各分支运行总数；README 含各分支完整 commit、测试数量（49/8/7）、依赖数量（29/184）与环境全部列出的版本号；截图哈希/尺寸/断言；environment 与 third_party 一致；矩阵与运行 JSON 一致。
- 分支完整 commit 以 `git rev-parse` 核对；审查分支最终提交以 `delivery.json.commit_sha` 为准。

### 4.8 经济动作 — 已记录

- 交付形态：public GitHub 仓库 + `assets[].kind=github_repo` + commit 固定链接；符合 `delivery_channel=platform_only`。
- 中标金额 7695 分（$76.95）；未分享订单时按 25% 平台费到手 5771.25 分（约 $57.71）；验收后 **96h 内到管理页分享订单**，费率 25%→10%，到手 6925.5 分（约 $69.26），多 1154.25 分（约 $11.54）。该动作只有管理页 UI，无 API。
- 知识包：窗口仅在平台 `status=submitted` 后打开（本会话禁止提交 solution，当前 `status=in_progress`）；提交后按 SOP §4.10 由用户拍板是否提交，并把 `requested_ratio`、`payout_at`、净省金额算清报给用户。

## 4. 独立审查第 1 轮缺陷处置（Round 2）

| 审查缺陷 | 事实核对/复现 | 修改 | 回归证据 |
| --- | --- | --- | --- |
| high：verifier 未覆盖归还 UI、loading-state、URL 非法回退、越界/零总数分页禁用态；删除 `action-return` 并关闭 loading-state 的突变体仍通过旧 40 条 | 旧 `verifier/` grep `loading-state`/`action-return` 为 0；在本地按同样方式构造突变确认旧 40 条可通过（已固化为 evade-9） | `verifier/test_ui_e2e.py` 新增 4 条 UI E2E；新增 5 条后端边界测试；新增 evade-9/10/11 三个回归规避分支；verifier 40→49 条 | `evidence/branch-matrix.json`：solution-ref 49/49、alt-ref 49/49、evade-9 47/49（2 条目标用例失败）、evade-10 48/49、evade-11 48/49；`evidence/runs/` 原始输出 |
| medium：截图/manifest 缺少归还成功与 loading 态；SELF-CHECK 把 05 描述为续借/归还成功 | 旧 manifest 8 张、05 仅续借 toast | `capture_evidence.py` 增加延迟代理捕获 `09-loading-state.png`、真实点击 `action-return` 捕获 `10-return-success.png`，断言 toast/行状态/日期/按钮消失/API version +1；manifest 更新为 10 张、哈希互异；SELF-CHECK 更正 05=续借、09=loading、10=归还 | `evidence/screenshots/` 10 张 + `manifest.json`（`tap_expect_ok=true`）；已逐张查看 09/10；capture 输出 `{"shots": 10, "unique": 10}` |
| low：自述超出已验证事实（UI 未测 loading 态；validate_evidence 未核对 README 数量/版本） | 旧 verifier 无 `loading-state` 断言；旧 validate 只查 README 含 commit 与运行/矩阵一致 | 已补 loading 态真实断言；`validate_evidence.py` 增加源码测试函数数/矩阵/运行总数一致性，以及 README 测试数量、依赖数量、环境版本号核对；SELF-CHECK、REVIEW 措辞与脚本实际行为对齐 | `python verifier\validate_evidence.py` exit 0（输出见交接 `selfcheck.md`） |

另按审查补充观察新增边界测试：`test_q_boundary_80_and_81_and_whitespace`、`test_migration_money_formats_extended`、`test_migration_second_run_overwrites_fields_and_continues_ids`、`test_checkout_validation_priority`、`test_return_defaults_to_as_of_and_borrowed_on_boundary`。

## 4-B. 独立审查第 2 轮缺陷处置（Round 3）

| 审查缺陷 | 事实核对/复现 | 修改 | 回归证据 |
| --- | --- | --- | --- |
| medium：URL 非法参数回退测试要求默认参数必须从 URL 消失，超出 `TASK.md` 的“默认值可不写入”，拒绝只写出默认值的合规实现 | `TASK.md` 原文为“URL 查询参数 `q`、`status`、`page` 与当前筛选状态一致（默认值可不写入）”；旧断言要求 `status`/`page` 为 null；在 `solution-ref` 基础上仅改 URL 同步为始终写 `status=all&page=1` 的合规实现会以 48/49 失败（已复现并固化为 `alt-url-defaults`） | `verifier/test_ui_e2e.py` 的 `test_invalid_url_status_and_page_fall_back_to_defaults` 改为接受缺省或默认值（`status` ∈ {null, all}，`page` ∈ {null, 1}），并断言非法值 `bogus`/`0`/`abc` 不残留；新增第三种正确实现分支 `alt-url-defaults`（仅 2 行 URL 同步改动）；同步更新 `docs/VERIFIER-DESIGN.md`、`docs/BRANCHES.md`、README 与 REVIEW | `evidence/runs/alt-url-defaults.json`：49/49；`solution-ref`/`alt-ref` 49/49；`evade-10` 仍 48/49（唯一失败该 URL 回退用例）；全 15 个矩阵分支重跑 |
| low：“每个规避分支只破坏一项要求”与 `evade-9` 同时删除归还按钮并隐藏 loading-state 的事实矛盾 | `evade-9` diff 同时改动 `action-return` 按钮块与 `loading-state` 渲染条件 | 统一 delivery 正文、README、SELF-CHECK、docs/REVIEW、docs/VERIFIER-DESIGN、solution/README 的措辞：多数分支各破坏一项；`evade-9` 的单个回归突变体同时覆盖归还按钮与 `loading-state` 两项 | Round 3 已统一措辞；Round 4 修正 delivery 正文中遗留的补丁/运行/实现数量，并由 `check_delivery_consistency.py` 断言一致（输出见交接 selfcheck.md） |

## 4-C. 独立审查第 3 轮缺陷处置（Round 4）

| 审查缺陷 | 事实核对/复现 | 修改 | 回归证据 |
| --- | --- | --- | --- |
| medium：交付正文的关键文件清单/数量仍是上一轮数据（13 个补丁、14 份运行、两套完整实现），遗漏 `alternate-url-defaults.patch` 与 `alt-url-defaults.json`，与仓库实际 14/15/3 不符（R3 自述一致性） | 对旧 `delivery.json` solution_text grep：命中“（13 个）”“（14 份原始运行 JSON）”“两套完整实现”；仓库实测 `solution/*.patch` 14 个（含 `alternate-url-defaults.patch`）、`evidence/runs/*.json` 15 份（含 `alt-url-defaults.json`）、正确实现分支 3 个（solution-ref/alt-ref/alt-url-defaults）；README 与 solution/README 已是 14/15/3；旧 SELF-CHECK 与 docs/REVIEW 的“逐处核对一致”表述过宽 | 修正 `generate_delivery.py` 的 solution_text：【关键文件】改为“solution/reference.patch、alternate.patch、alternate-url-defaults.patch、evade-*.patch（共 14 个）”“evidence/runs/（15 份原始运行 JSON，含 alt-url-defaults.json）”，AC1 改为“solution-ref、alt-ref 与 alt-url-defaults 是三套完整实现”；重新生成 `delivery.json`；新增交接目录 `check_delivery_consistency.py`，断言正文数字与仓库实际一致、`commit_sha` 与远程 `review-p18899` 一致、附件全部存在于 review 提交、无禁词/凭证；修正 SELF-CHECK 与 docs/REVIEW 的过宽表述 | `check_delivery_consistency.py` 输出记录在交接 selfcheck.md；`python verifier\validate_evidence.py` exit 0；`python scripts\linkcheck.py <delivery.json>` exit 0；delivery.json SHA-256 记录在交接 selfcheck.md |

本轮只改交付正文生成器与文档（SELF-CHECK、docs/REVIEW），**未改任何实现代码、verifier 测试、补丁或证据运行结果**；因此 15 个分支的已提交运行 JSON 与矩阵仍有效，但仍在提交前重跑了 `validate_evidence.py`，并在最终 push 后用匿名克隆对新 commit 重新运行 validate。

## 5. 已知取舍与不确定性

- 仅支持 SQLite 文件数据库与单进程多线程并发验证；不覆盖 PostgreSQL/多进程部署。
- 页面固定每页 8 条；UI 只断言功能、文案、URL、请求行为与错误/空/加载态，不检查像素级样式。
- 罚金只计算与展示，不提供缴费接口或账务落库。
- 迁移 `updated` 为“已存在记录被重新写入”的计数；规则写入 `TASK.md`。
- 独立第 2 轮审查尚未进行（本报告只代表执行方自查）；平台提交由工作台按放行配置执行。
- 本地 `main` 有意不推送（冻结期禁止推交付仓库 main）。

## 6. 阻塞

无。未发现无法在本轮解决的问题；`blocker.md` 未创建。
