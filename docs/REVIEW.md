# 内部设计复核记录

> 状态：已完成独立审查第 3 轮缺陷修复（交付正文数量与自述一致性），**等待工作台独立审查 Agent 第 4 轮复核**。本文件只记录执行方在设计阶段主动审视过的点、修复记录与已知取舍，不替代独立复核。

## 1. 题目完整性复核

- `TASK.md` 写明背景、技术栈、运行命令、工厂接口、目标数据模型（表名/列名/约束）、迁移 CLI 的输入/输出/幂等/原子性、HTTP 契约（字段/排序/过滤/错误码/校验优先级/版本优先级）、并发要求、查询预算、前端交互与 `data-testid`、完成条件与范围。verifier 的每条断言都能在 `TASK.md` 找到对应要求，没有隐藏规则。
- 初始 workspace 是可运行的旧 JSON 原型，公开测试 8 条全过；`data/legacy_snapshot.json` 为 10 书 / 6 读者 / 13 借阅的虚构数据，与 `demo_data.py` 一致。
- 参考解与替代解都保持公开测试 8/8 与前端 7/7，且都通过独立 verifier 49/49。

## 2. verifier 独立性复核

- 测试数据由 verifier 自己的快照生成，未调用被测实现的种子数据或内部函数（仅通过规格要求的 `create_app` 工厂与 `python -m booknest.migrate` 入口）。
- 期望值是人工核对的字面值（排序、计数、罚金、版本号、due 日期），不是被测实现输出的快照。
- 查询预算用 SQLAlchemy 真实事件统计；并发用真实 uvicorn 与多线程；UI 用真实 Edge 与网络层代理延迟旧响应。
- 反向验证：基线失败；11 个规避分支多数各破坏一项要求并失败（`evade-9` 的单个回归突变体同时覆盖归还按钮与 loading-state 两项）；参考、替代与 `alt-url-defaults` 三种正确实现都通过 49/49。
- UI 测试实际覆盖：主视图与中文文案、服务端搜索与 URL 同步/刷新恢复、搜索竞态（网络代理延迟旧响应）、翻页保留筛选、续借成功、版本冲突与自动刷新版本后再成功、归还成功（独立临时数据库）、loading-state、URL 非法 status/page 回退、越界页/零总数分页按钮禁用、空态、加载失败与重试。
- `validate_evidence.py` 实际核对：分支 SHA 与远程/矩阵/运行 JSON、矩阵与各运行 verifier 计数及失败清单、verifier 源码 `def test_` 函数数 == 矩阵 `verifier_tests` == 各分支运行总数、10 张截图的哈希/尺寸/`tap_expect_ok`/互异、依赖清单数量、environment 与 third_party 一致、README 含各分支完整 commit 与测试数量/依赖数量/环境版本号。

## 3. 主动发现并修正的问题（本轮过程）

1. 金额规范化在规格与参考实现之间不一致：`"4,200"` 曾按元换算为 420000 分。已在 `TASK.md` 明确“带小数点按元、不带小数点按分”，参考实现同步修正，verifier 用 `"4,200" → 4200`、`"$58.00" → 5800`、`"¥12.34" → 1234` 覆盖。
2. `test_successful_mutations_increment_version_once_per_operation` 最初的罚金期望写错（忽略了两次续借把 due 推到 07-13）。改为归还日 07-20 → 相对 due 07-13 为 7 天/350 分，属于测试期望修正，不是实现放水。
3. 分页 UI 测试在搜索防抖尚未发出请求时就断言并点击下一页，导致读到上一轮数据；改为先等待 `pagination-summary` 出现“共 9 条”（搜索已生效）再切换状态与翻页。
4. 版本冲突 UI 测试最初在打开页面前就外部续借，页面拿到的已是最新版本，无法触发冲突；改为页面加载完成后再外部续借，验证到真实的 409 与自动刷新版本后的二次成功。
5. 替代实现最初缺少 ORM 关系导致 `joinedload` 失败；补充 `Loan.book`/`Loan.member` 关系后通过公开测试与 verifier。

## 3-A. 独立审查第 1 轮缺陷修复记录（Round 2）

| 审查缺陷 | 事实与复现 | 本轮修改 | 回归证据 |
| --- | --- | --- | --- |
| high：verifier 未覆盖归还 UI、loading-state、URL 非法回退与越界/零总数分页禁用态；删除 `action-return` 并隐藏 `loading-state` 的突变体仍 40/40 | 复核 `verifier/` 确实无 `loading-state`/`action-return` 命中；在本地复现该突变并确认旧 40 条全过 | 新增 4 条 UI E2E（loading-state 延迟请求、归还成功、URL 非法回退、越界/零总数禁用）+ 5 条后端边界（q 80/81/空白、扩展金额、二次覆盖 upsert 与跳号续号、校验优先级、归还缺省日期/borrowed_on 边界）；新增 `evade-9`（删除归还按钮+隐藏 loading-state）、`evade-10`（不校验 URL 非法参数）、`evade-11`（越界页未禁用上一页）；verifier 40→49 条 | `evidence/branch-matrix.json`：solution-ref 49/49、alt-ref 49/49、evade-9 47/49、evade-10 48/49、evade-11 48/49；`evidence/runs/` 原始输出 |
| medium：截图/manifest 缺少归还成功与 loading 态，SELF-CHECK 把 05 说成续借/归还成功 | `manifest.json` 原仅 8 张，05 只有续借 toast | `capture_evidence.py` 增加延迟代理捕获 `09-loading-state.png`、真实点击 `action-return` 捕获 `10-return-success.png` 并断言 toast/行状态/按钮消失/API version +1；manifest 更新为 10 张，哈希互异；SELF-CHECK 更正 05=续借、10=归还 | `evidence/screenshots/` 10 张 + `manifest.json`（`tap_expect_ok=true`）；已逐张查看 09/10 |
| low：自述超出已验证事实（UI 未测 loading 态；validate_evidence 未核对 README 数量/版本） | 旧 `verifier/` grep `loading-state` 为 0；旧 `validate_evidence.py` 只查 README 含 commit 与运行/矩阵一致 | 已补 loading 态断言；`validate_evidence.py` 扩展为核对源码测试函数数/矩阵/运行总数、README 测试数量、依赖数量、环境版本号与源码/清单一致；SELF-CHECK 与 REVIEW 措辞与脚本行为对齐并对齐为同一套 | `python verifier\validate_evidence.py` exit 0（输出见 `SELF-CHECK.md`） |

## 3-B. 独立审查第 2 轮缺陷修复记录（Round 3）

| 审查缺陷 | 事实与复现 | 本轮修改 | 回归证据 |
| --- | --- | --- | --- |
| medium：URL 非法参数回退测试要求默认参数必须从 URL 消失，超出 `TASK.md` 的“默认值可不写入”，拒绝只写出默认值的合规实现 | `TASK.md` 原文“URL 查询参数 `q`、`status`、`page` 与当前筛选状态一致（默认值可不写入）”；旧断言要求 `status`/`page` 为 null；复现时在 `solution-ref` 基础上仅把 URL 同步改为始终写 `status=all&page=1`，旧 49 条测试将有 1 条失败 | `verifier/test_ui_e2e.py` 的 `test_invalid_url_status_and_page_fall_back_to_defaults` 改为接受缺省或默认值（`status` ∈ {null, all}，`page` ∈ {null, 1}）并断言非法值 `bogus`/`0`/`abc` 不残留；新增第三种正确实现分支 `alt-url-defaults`（仅改 URL 同步 2 处，始终写出 `status=all&page=1`）；同步更新 `docs/VERIFIER-DESIGN.md` 的表述 | `evidence/runs/alt-url-defaults.json`：49/49；`solution-ref` 49/49、`alt-ref` 49/49；`evade-10` 仍 48/49（唯一失败 `test_invalid_url_status_and_page_fall_back_to_defaults`） |
| low：“每个规避分支只破坏一项要求”与 `evade-9` 同时删除归还按钮并隐藏 loading-state 的事实矛盾 | `evade-9` 的 diff 同时改动 `action-return` 按钮与 `loading-state` 渲染条件 | 统一 delivery 正文、README、SELF-CHECK、docs/REVIEW、docs/VERIFIER-DESIGN、solution/README 的措辞：多数分支各破坏一项；`evade-9` 的单个回归突变体同时覆盖归还按钮与 `loading-state` 两项 | Round 3 已统一措辞；Round 4 修正 delivery 正文遗留的补丁/运行/实现数量，并由 `check_delivery_consistency.py` 断言一致（输出见交接 selfcheck.md） |

## 3-C. 独立审查第 3 轮缺陷修复记录（Round 4）

| 审查缺陷 | 事实与复现 | 本轮修改 | 回归证据 |
| --- | --- | --- | --- |
| medium：交付正文关键文件清单/数量仍是上一轮数据（13 个补丁、14 份运行、两套完整实现），与仓库实际 14/15/3 不符（R3） | 旧 `delivery.json` solution_text 的【关键文件】写“evade-*.patch（13 个）”“evidence/runs/（14 份原始运行 JSON）”，AC1 写“solution-ref 与 alt-ref 是两套完整实现”；仓库实测 14 个补丁（含 `alternate-url-defaults.patch`）、15 份运行（含 `alt-url-defaults.json`）、3 个正确实现分支；旧 SELF-CHECK/REVIEW 的“逐处核对一致”表述过宽 | 修正 `generate_delivery.py` 的 solution_text：【关键文件】改为“alternate-url-defaults.patch …（共 14 个）”“evidence/runs/（15 份原始运行 JSON，含 alt-url-defaults.json）”，AC1 改为“solution-ref、alt-ref 与 alt-url-defaults 是三套完整实现”；重新生成 `delivery.json`；新增交接目录 `check_delivery_consistency.py` 断言正文数字、附件、commit_sha 与仓库/远程一致；修正 SELF-CHECK/REVIEW 的过宽表述 | `check_delivery_consistency.py` 输出记录在交接 selfcheck.md；`validate_evidence.py` exit 0；`linkcheck.py delivery.json` exit 0；delivery.json SHA-256 记录在交接 selfcheck.md |

本轮只改交付正文生成器与文档（SELF-CHECK、docs/REVIEW），未改实现代码、verifier 测试、补丁或运行证据。

## 4. 已知取舍与不确定性

- 仅支持 SQLite 文件数据库（与 `TASK.md` 一致），不覆盖 PostgreSQL/多进程部署；并发验证针对单进程多线程。
- 前端页面固定每页 8 条；UI 测试不检查像素样式与响应式布局，只检查 `data-testid`、文本、URL、请求行为与错误/空/加载态。
- 余额/罚金只用于展示与汇总，不提供缴费接口、不落账；这是题面范围，不是遗漏。
- 迁移的 `updated` 计数定义为“已存在记录被重新写入”，即使字段未变化；`processed` 为源记录条数；`skipped_orphan` 计入 `processed` 而不计入 `inserted`/`updated`。规则已写入 `TASK.md`。
- 查询预算以“语句条数”计，不限制耗时；60 条数据的实测参考实现为 3 条。
- `create_app` 在调用时建表并执行 seed；uvicorn 工厂通过环境变量 `BOOKNEST_DATABASE_URL`/`BOOKNEST_SEED`/`BOOKNEST_STATIC_DIR` 控制，测试环境通过 `seed=False` 显式隔离。

## 5. 待独立审查重点建议

1. 逐条对照 `TASK.md` 与 verifier 测试，确认没有规格之外的要求，也没有只写在规格里却未被测试的硬要求。
2. 检查 `evade-1`…`evade-11` 的失败清单是否都命中设计目标，是否出现“规避分支意外通过”的缺口。
3. 自行构造至少 5 个边界输入（金额格式、日期格式、`%`/`_`/反斜杠、并发、版本优先级）复跑。
4. 核对 README/SELF-CHECK 中的测试数量、SHA、版本号、截图哈希与原始运行 JSON 是否一致。
5. 全新空目录匿名 clone 后按 README 复跑一条命令与公开测试。
