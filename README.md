# p18899 · BookNest 社区图书借阅台重构迁移题包

> 公开仓库默认分支 `review-p18899` 是完整审查包：题面 + 旧原型基线 + 独立 verifier + 参考/替代/规避补丁 + 证据。
> 做题用的干净初始工作区是 `workspace` 分支；`solution-ref`、`alt-ref`、`alt-url-defaults`、`evade-1` 至 `evade-11` 分支各自独立。
> 本地 `main` 保存基线，冻结期间不推送；待独立审查放行后由工作台发布。

本单要求交付一道完整的「FastAPI + React·重构迁移」题：任务说明、初始 workspace、参考解、verifier、来源与授权齐全；环境能独立启动并稳定复现；不完整实现与规避测试不通过，不同正确实现均通过。

## 一、任务摘要

**BookNest** 是社区图书角的借阅登记台。初始工程是一个可运行的旧原型：后端路由、校验与读写全部写在 `backend/booknest/main.py` 一个模块里，数据保存在一个 JSON 文件中；前端一次取回全部借阅记录后在浏览器里筛选；公开冒烟测试（后端 8 条、前端 7 条）全部通过。

真实使用中的问题：

| 编号 | 问题 | 层级 |
| --- | --- | --- |
| R1 | 数据没有数据库约束：可指向不存在的图书/读者，编号可重复；每个连接未启用外键 | 数据模型 |
| R2 | 旧 JSON 快照没有迁移入口：日期两种格式、金额带 `$`/`¥`/千分位、孤儿借阅、重复执行幂等与失败回滚 | 迁移 CLI |
| R3 | 逾期与罚金口径、字面搜索、status 过滤、summary 作用域、分页排序与 `total_pages` 语义 | HTTP 契约 |
| R4 | 借阅规则缺失：可借副本、读者上限、逾期拦截、续借边界（due 当日可续借） | 领域规则 |
| R5 | 版本只增不校验；并发借出可超借、并发续借可写两次 | 并发与一致性 |
| R6 | 列表把全部记录读入内存；关联信息逐行加载，超出查询预算 | 查询预算 |
| R7 | 前端一次取回全部记录；无服务端筛选/分页；筛选不进 URL；旧搜索响应覆盖新结果；翻页丢筛选；错误处理 | React 交互 |

完整规格（目标表结构、迁移命令、HTTP 字段与错误码、并发/预算、`data-testid`、完成条件）见 [`TASK.md`](TASK.md)。

## 二、交付内容

| 内容 | 位置 |
| --- | --- |
| 任务说明 | [`TASK.md`](TASK.md) |
| 基线旧原型 | `review-p18899` 根目录的 `backend/`、`web/`（与 `workspace` 业务代码一致） |
| 干净初始 workspace | `workspace` 分支（8 条公开后端测试、7 条前端测试、虚构演示数据） |
| 参考实现 | `solution-ref` 分支；补丁 [`solution/reference.patch`](solution/reference.patch) |
| 另一种正确实现 | `alt-ref` 分支；补丁 [`solution/alternate.patch`](solution/alternate.patch) |
| 第三种正确实现 | `alt-url-defaults` 分支（URL 同步始终写出默认值 `status=all&page=1`，验证默认值写不写都合规）；补丁 [`solution/alternate-url-defaults.patch`](solution/alternate-url-defaults.patch) |
| 11 个规避/不完整实现 | `evade-1` 至 `evade-11` 分支；补丁 `solution/evade-*.patch` |
| 独立 verifier | [`verifier/`](verifier/)：49 条测试 + `run.py` + `capture_evidence.py` + `validate_evidence.py` + `measure_query_budget.py` |
| verifier 设计 / AC 映射 | [`docs/VERIFIER-DESIGN.md`](docs/VERIFIER-DESIGN.md)、[`docs/AC-MAPPING.md`](docs/AC-MAPPING.md) |
| 分支与结果 | [`docs/BRANCHES.md`](docs/BRANCHES.md)、[`evidence/branch-matrix.json`](evidence/branch-matrix.json) |
| 原始运行记录 | [`evidence/runs/`](evidence/runs/)（15 份 JSON，含完整 stdout/stderr/退出码/耗时/版本） |
| 版本环境 | [`evidence/environment.json`](evidence/environment.json) |
| 页面截图与 DOM 断言 | [`evidence/screenshots/`](evidence/screenshots/)（10 张，1440×900，SHA-256 互异） |
| 内部复核记录 | [`docs/REVIEW.md`](docs/REVIEW.md)（待独立审查） |
| 来源与授权 | [`LICENSE`](LICENSE)、[`SOURCES.md`](SOURCES.md)、[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)、[`third_party/`](third_party/) |
| 仓库自查报告 | [`SELF-CHECK.md`](SELF-CHECK.md) |

## 三、分支与提交

| 分支 | 角色 | 完整 commit |
| --- | --- | --- |
| `workspace` | 干净初始 workspace（旧 JSON 原型） | `8f29ea7d2b9114a80ce4cdcf4644b059ced27205` |
| `solution-ref` | 参考实现（Core 查询 + BEGIN IMMEDIATE + 取消/序号双保险前端） | `793850f118e0599415d266c1d2b04c22c154f4d9` |
| `alt-ref` | 另一种正确实现（ORM + joinedload + 守卫式 UPDATE + 仅序号前端） | `7ae5812501c73f3526c39b8248f8f8c15609308c` |
| `alt-url-defaults` | 第三种正确实现：URL 同步始终写出默认值 `status=all&page=1` | `7baaa071f1bfaeb5f3810f56d0a4f04268c7d04e` |
| `evade-1` | 迁移不做 upsert，第二次运行冲突 | `b9849c2968c4f762511248e8ee9ab282276057e3` |
| `evade-2` | 借出跳过读者上限 | `b9a30abc263044d1b37a400846f2e870131f310e` |
| `evade-3` | 续借跳过逾期拦截 | `cd8d98078c4d9e9c613bcb58c63a5efc97eedf4c` |
| `evade-4` | 续借与归还忽略请求版本 | `1ca67ed9ddaefa0be76b371ecec6bc2cefea9220` |
| `evade-5` | 写事务不使用 `BEGIN IMMEDIATE` | `3178cabb4d6468b6fc103223290446abafabcdc8` |
| `evade-6` | 列表为每条借阅单独查询图书标题与读者姓名 | `1bee2f7e28afbc176309def5ba5bb52abd753867` |
| `evade-7` | 前端不取消也不丢弃旧搜索响应 | `8e74e49be3a380df46b7dd30ecd2fd3dc172550e` |
| `evade-8` | 前端翻页清空搜索与状态筛选 | `2c0e663a8bb9e4db3aafb892579889da8a3bf20f` |
| `evade-9` | 前端删除归还按钮并隐藏 loading-state | `2a73a28e77f745e559edf781c56bf61899ec5273` |
| `evade-10` | 前端不校验 URL 非法 status/page | `280b478c3ce2e38c3d9ba3d19f9105985dfa3f2b` |
| `evade-11` | 越界页未禁用上一页 | `baa2dee1e65f4e2a8abee0d90043dcb4ce163c9f` |
| `review-p18899` | 审查包（默认分支：题面 + verifier + 补丁 + 证据） | 本分支最新提交，见 `git rev-parse review-p18899` |

参考解/替代解/规避解都基于 `workspace`，只修改 `backend/booknest/` 与 `web/src/`；`TASK.md`、`README.md`、公开测试、演示数据与 `labels.ts` 既有文案保持不变。`solution/` 下 14 个补丁均已对 `workspace` 执行 `git apply --check` 通过。

## 四、验证结果

环境：Windows 10（10.0.26300）、Python 3.10.11、Node.js v24.22.3、pnpm 11.28.5、git 2.56.0、Microsoft Edge（Chromium）headless。Python/Node 关键版本见 [`evidence/environment.json`](evidence/environment.json)，完整依赖清单见 `third_party/`（Python 29 个、Node 184 个）。

版本：Python 3.10.11、Node v24.22.3、pnpm 11.28.5、git 2.56.0.windows.4、fastapi 0.115.14、pydantic 2.11.7、SQLAlchemy 2.0.41、uvicorn 0.35.0、pytest 8.4.1、httpx 0.28.1、playwright 1.51.0、react 18.3.1、react-dom 18.3.1、vite 5.4.14、typescript 5.7.2、vitest 2.1.9、@vitejs/plugin-react 4.3.4、jsdom 25.0.1、@testing-library/react 16.1.0、@testing-library/jest-dom 6.6.3、@testing-library/user-event 14.5.2、esbuild 0.21.5。

验证数字：verifier 49 条；公开后端 8 条；公开前端 7 条；third_party Python 29 个、Node 184 个。

每个分支都实际执行：`pnpm install --frozen-lockfile` → 公开后端测试（8 条）→ 公开前端测试（7 条）→ `pnpm build` → 独立 verifier（49 条）。

| 分支 | 公开后端 | 公开前端 | 构建 | 独立 verifier | 结论 |
| --- | --- | --- | --- | --- | --- |
| `workspace` | 8/8 | 通过 | 成功 | 1 通过 / 37 失败 / 11 错误 | 基线应失败 |
| `solution-ref` | 8/8 | 通过 | 成功 | **49/49** | 通过 |
| `alt-ref` | 8/8 | 通过 | 成功 | **49/49** | 通过 |
| `alt-url-defaults` | 8/8 | 通过 | 成功 | **49/49** | 通过（URL 写出默认值也合规） |
| `evade-1` | 8/8 | 通过 | 成功 | 47/49 | 仅拦截迁移幂等与二次覆盖两条 |
| `evade-2` | 8/8 | 通过 | 成功 | 47/49 | 仅拦截读者上限与失败不耗 id 两条 |
| `evade-3` | 8/8 | 通过 | 成功 | 48/49 | 仅拦截续借逾期用例 |
| `evade-4` | 8/8 | 通过 | 成功 | 44/49 | 拦截 3 条版本用例、并发续借用例与 UI 冲突用例 |
| `evade-5` | 8/8 | 通过 | 成功 | 48/49 | 仅拦截并发借出用例 |
| `evade-6` | 8/8 | 通过 | 成功 | 48/49 | 仅拦截查询预算用例 |
| `evade-7` | 8/8 | 通过 | 成功 | 48/49 | 仅拦截搜索竞态用例 |
| `evade-8` | 8/8 | 通过 | 成功 | 48/49 | 仅拦截翻页保留筛选用例 |
| `evade-9` | 8/8 | 通过 | 成功 | 47/49 | 仅拦截 loading-state 与归还 UI 两条 |
| `evade-10` | 8/8 | 通过 | 成功 | 48/49 | 仅拦截 URL 非法 status/page 回退用例 |
| `evade-11` | 8/8 | 通过 | 成功 | 48/49 | 仅拦截越界页分页禁用用例 |

49 条 verifier 测试的模块分布：schema/migration 8、HTTP 契约 7、业务规则 11、版本与并发 6、查询预算 1、UI E2E 12、启动 4。逐条映射见 [`docs/VERIFIER-DESIGN.md`](docs/VERIFIER-DESIGN.md)。

### 查询预算实测

在 `app.state.engine` 上挂载 SQLAlchemy `before_cursor_execute` 事件，对 60 条借阅、12 本书、8 位读者执行 `GET /api/loans?as_of=2026-06-15&page_size=50`：

| 分支 | 实际 SQL 语句数（要求 ≤6） | 说明 |
| --- | --- | --- |
| `solution-ref` | 3 | summary 行、count、分页数据（含 JOIN 关联列） |
| `alt-ref` | 3 | summary 行、count、ORM `joinedload` 分页数据 |
| `evade-6` | 103 | 分页 50 行 × 2 条额外查询 + 3 条基础语句，被 verifier 拦截 |

（原始失败输出见 `evidence/runs/evade-6.json` 的 `checks.verifier.stdout`。）

### 页面截图

10 张真实 Edge/Chromium 截图，全部带 DOM 断言、尺寸与 SHA-256，清单见 [`evidence/screenshots/manifest.json`](evidence/screenshots/manifest.json)。覆盖主视图、服务端搜索与 URL 同步、状态筛选、翻页保留筛选、续借成功 toast、版本冲突错误、空态、加载失败与重试、loading-state（09）与归还成功（10）。

## 五、如何复现

### 1. 环境准备

- Python 3.10+；Node.js 20+ 与 pnpm 9+（锁文件为 9.0）；Microsoft Edge 或 Chromium（页面验收使用）。

```text
python -m venv .venv
.venv\Scripts\python -m pip install -r backend\requirements-dev.txt -r verifier\requirements.txt
```

Windows 下若 Node/pnpm 不在 `PATH`，可设置 `BOOKNEST_NODE_BIN` 与 `BOOKNEST_PNPM_SCRIPT`，或给 `run.py` 传 `--node-bin` 与 `--pnpm-script`。

### 2. 一条命令验收任意分支

在 `review-p18899` 分支的仓库根目录：

```text
.venv\Scripts\python verifier\run.py --branch solution-ref --use-current-env --result-json evidence\runs\solution-ref.json
```

`verifier/run.py` 会：从本仓库创建目标分支的临时 worktree → 安装前端依赖 → 运行公开后端/前端测试 → 构建前端 → 以 `BOOKNEST_WORKTREE` 指向候选工作区运行独立 verifier → 输出 JSON 并清理临时 worktree（`--keep` 可保留）。

- `--branch workspace` 返回非零（verifier 37 失败 + 11 错误）；`solution-ref` 与 `alt-ref` 返回 0；`evade-*` 各自失败对应测试。
- 若当前 Python 缺少依赖，可去掉 `--use-current-env`，运行器会在临时 worktree 内创建隔离 venv 并安装。

### 3. 从干净工作区应用补丁

```text
git switch -c my-booknest-fix workspace
git apply solution\reference.patch
```

`solution/` 中的 14 个补丁均已对 `workspace` 执行 `git apply --check` 通过。

### 4. 重出截图

```text
git worktree add ..\booknest-ref solution-ref
cd ..\booknest-ref\web && pnpm install --frozen-lockfile && pnpm build
cd <review 仓库根目录>
python verifier\capture_evidence.py --worktree ..\booknest-ref --output evidence\screenshots
```

脚本会断言页面状态、`scrollTo(0,0)` 后截图、写入 `manifest.json`，并检查 10 张截图 SHA-256 互不相同。

### 5. 核对证据一致性

```text
python verifier\validate_evidence.py
```

该脚本核对：各分支 SHA 与 README/运行 JSON 一致、15 个分支的 verifier 计数与失败清单、verifier 源码测试函数数/矩阵/运行总数一致、10 张截图的哈希/尺寸/断言、依赖清单数量与环境版本一致、README 含各分支完整 commit、README 中的测试数量/依赖数量/环境版本号与源码及清单一致。

## 六、来源与许可

- 原创题面、代码、测试、文档与虚构数据以 MIT License 发布：见 [`LICENSE`](LICENSE)。
- 所有图书、作者、ISBN、读者、邮箱与借阅记录均为虚构；无真实生产数据、个人隐私或有效凭证：见 [`SOURCES.md`](SOURCES.md)。
- 第三方依赖仅按原始许可证使用，版本与许可证清单：[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)、`third_party/python_packages.json`（29 个）、`third_party/node_packages.json`（184 个）。
- 执行方授予买家及其指定方将本交付包用于 AI 模型训练与评测的权利（含修改与再分发，保留 MIT 许可证声明）。

## 七、已知范围与取舍

- 仅支持 SQLite 文件数据库；并发验证针对单进程多线程 uvicorn。
- 页面固定每页 8 条；界面文案为简体中文，借阅编号与日期按 ISO 文本展示。
- 罚金仅计算与展示，不提供缴费接口或账务落库；这是题面范围。
- 迁移 `updated` 计数为“已存在记录被重新写入”，`processed` 为源记录条数，`skipped_orphan` 计入 `processed` 不计入 `inserted`/`updated`。
- `review-p18899` 根目录的基线应用与 `workspace` 分支业务代码一致；评审请以 `workspace` 作为做题起点，以 `review-p18899` 作为题面/verifier/证据包。

## 八、独立审查第 1 轮缺陷处置（Round 2）

| 审查发现 | 修改 | 回归证据 |
| --- | --- | --- |
| verifier 未覆盖归还 UI、loading-state、URL 非法回退、越界/零总数分页禁用态，删除归还按钮并隐藏加载态的突变体仍可 40/40 | 新增 4 条 UI E2E：`test_loading_state_visible_while_request_pending`、`test_return_success_updates_row_and_shows_toast`、`test_invalid_url_status_and_page_fall_back_to_defaults`、`test_out_of_range_page_and_zero_total_disable_pagination`；新增回归规避分支 `evade-9`（删除归还按钮 + 隐藏 loading-state）、`evade-10`（不校验 URL 非法参数）、`evade-11`（越界页未禁用上一页）；verifier 从 40 条增至 49 条 | `evidence/branch-matrix.json` 与 `evidence/runs/`：solution-ref 49/49、alt-ref 49/49、evade-9 47/49（2 条目标用例失败）、evade-10 48/49、evade-11 48/49 |
| 截图/manifest 缺少“归还成功”与 loading 态，SELF-CHECK 对 05 的描述过宽 | `capture_evidence.py` 增加真实延迟代理捕获 `09-loading-state.png`、点击 `action-return` 捕获 `10-return-success.png`，并对 toast“已归还”、行状态/归还日期、按钮消失与 API version +1 做断言；manifest 更新为 10 张；SELF-CHECK 区分 05 续借成功与 10 归还成功 | `evidence/screenshots/manifest.json`（10 张、sha256 互异、tap_expect_ok=true）；`evidence/runs/solution-ref.json` 49/49 |
| 自述超出已验证事实：UI 测试未覆盖 loading 态；validate_evidence 未核对 README 数量/版本 | 已用真实断言补上 loading 态；扩展 `validate_evidence.py`：核对 verifier 源码测试函数数 == 矩阵 `verifier_tests` == 每个分支运行总数，核对 README 的测试数量、依赖数量、环境版本号与源码/清单一致；SELF-CHECK 与 REVIEW 措辞与脚本行为对齐 | `python verifier\validate_evidence.py` exit 0（输出见 `SELF-CHECK.md`） |

另外响应审查补充观察，新增 5 条后端边界测试：`test_q_boundary_80_and_81_and_whitespace`（q 80/81/空白）、`test_migration_money_formats_extended`（`$5,800`/`¥1,234`/`58.1`/`58.00`）、`test_migration_second_run_overwrites_fields_and_continues_ids`（二次覆盖 upsert 与 id 跳号续号）、`test_checkout_validation_priority`（book→member→copy→overdue→limit）、`test_return_defaults_to_as_of_and_borrowed_on_boundary`（归还缺省 as_of 与 borrowed_on 边界）。

## 九、独立审查第 2 轮缺陷处置（Round 3）

| 审查发现 | 修改 | 回归证据 |
| --- | --- | --- |
| URL 非法参数回退测试要求默认参数必须从 URL 消失，超出 `TASK.md` 的“默认值可不写入”，拒绝只写出默认值的合规实现 | `verifier/test_ui_e2e.py` 的 `test_invalid_url_status_and_page_fall_back_to_defaults` 改为接受缺省或默认值：`status` 允许 `null` 或 `all`，`page` 允许 `null` 或 `1`，并断言非法值 `bogus`/`0`/`abc` 不再残留；新增第三种正确实现分支 `alt-url-defaults`（URL 同步始终写出 `status=all&page=1`），证明默认值写与不写都通过 | `evidence/runs/`：`alt-url-defaults` 49/49、`solution-ref` 49/49、`alt-ref` 49/49；`evade-10` 仍 48/49，唯一失败该 URL 回退用例 |
| “每个规避分支只破坏一项要求”与 `evade-9` 同时删除归还按钮并隐藏 loading-state 的事实矛盾 | 统一交付正文、README、SELF-CHECK、docs 的措辞：多数分支各破坏一项，`evade-9` 的单个回归突变体同时覆盖归还按钮与 loading-state 两项 | 文档与 `delivery.json` 的 solution_text 全文一致 |
