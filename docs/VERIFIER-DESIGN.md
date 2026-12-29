# 独立 verifier 设计说明

## 一、定位与运行方式

- verifier 只存在于审查分支（`review-p18899`），不在 `workspace`、`solution-ref`、`alt-ref` 与规避分支中；做题者拿到的是 `workspace`（旧原型 + `TASK.md` + 公开测试）。
- `verifier/run.py --branch <branch>` 从本仓库创建临时 worktree，安装前端依赖、运行公开后端/前端测试、构建前端，然后以 `BOOKNEST_WORKTREE` 指向该 worktree 运行 `pytest verifier/`。临时 worktree 结束后清理（`--keep` 保留）。
- 被测实现通过 `booknest.main.create_app(database_url=..., seed=False)` 启动；API 测试用 FastAPI `TestClient`，并发与启动测试启动真实 `uvicorn` 进程，UI 测试用真实 Edge（Chromium）headless。
- 测试数据不是实现生成的：`verifier/support.py` 用独立 JSON 快照（`base_snapshot`、`rules_snapshot`、`e2e_snapshot` 与各测试内联快照），通过规格要求的 `python -m booknest.migrate` 命令导入临时 SQLite 文件。因此迁移、schema 与业务行为被同一入口独立验证。

## 二、测试清单（49 条，按模块）

### test_schema_migration.py（8）

| 测试 | 覆盖 |
| --- | --- |
| `test_schema_tables_columns_constraints_and_foreign_keys` | 三张表、列名、NOT NULL、`books.isbn` 与 `loans.code` 唯一索引、`loans` 两个外键指向 `books.id`/`members.id`（直接读 SQLite pragma，非实现自述） |
| `test_engine_is_sqlalchemy_and_enforces_foreign_keys` | `app.state.engine` 是 SQLAlchemy `Engine`；连接 PRAGMA `foreign_keys=1`；原始 SQL 插入不存在外键必须抛 `IntegrityError` |
| `test_migration_normalizes_text_money_and_dates` | 文本去空白、空邮箱→NULL、`copies_total`/`max_loans` 字符串整数、金额 `"$58.00"→5800`、`"4,200"→4200`、`"5800"→5800`、`"¥12.34"→1234`、两种日期格式、空串归还日期→NULL、默认 version |
| `test_migration_money_formats_extended` | 金额 `"$5,800"→5800`、`"¥1,234"→1234`、`"58.1"→5810`、`"58.00"→5800` |
| `test_migration_skips_orphan_loans_and_reports` | 未知 book_id / member_id 的借阅跳过并计入 `skipped_orphan`，报告字段与数值逐项核对 |
| `test_migration_is_idempotent_and_preserves_ids` | 两次迁移后三张表逻辑 dump 完全相同；第二次 `inserted=0`、`updated=processed`；ID 保留；新建记录 id 从最大 id+1 继续（7→`L-1007`） |
| `test_migration_second_run_overwrites_fields_and_continues_ids` | 第二次迁移用源记录覆盖已存在行的文本/金额/版本/日期，并插入新增图书；报告逐项核对；id 跳号（最大 10）后新建 id=11、code `L-1011` |
| `test_migration_malformed_source_is_atomic` | 金额精度非法、日期非法、ISBN 唯一冲突三种失败均非零退出且数据库三张表逻辑 dump 不变 |

### test_api_contract.py（7）

| 测试 | 覆盖 |
| --- | --- |
| `test_books_and_members_contract` | 图书/读者字段、顺序、`copies_available`、`active_loans` 的精确字典期望 |
| `test_loans_item_shape_and_default_order` | 14 字段精确集合；默认排序 `[5,3,1,2,4,6]`（按 due_on, id，人工核对）；已归还条目历史罚金（L-2005 提前归还 0 天） |
| `test_overdue_and_fine_are_driven_by_as_of` | 到期当日 0 天/0 分；次日 1 天/50 分；6-15 为 5 天/250 分；summary 随 as_of 变化；已归还条目按 `returned_on` 固定历史罚金（L-2003 = 5 天/250 分，跨 as_of 不变） |
| `test_q_is_literal_case_insensitive_and_trimmed` | `%`、`_`、反斜杠字面匹配；空白裁剪；ASCII 大小写不敏感；编号与读者名匹配；空结果 `total_pages=0`、summary 全零 |
| `test_q_boundary_80_and_81_and_whitespace` | q 恰好 80 字符可匹配 1 行；81 字符返回 422；纯空白 q 视为不过滤 |
| `test_status_filter_summary_scope_and_pagination` | status 过滤与 summary 作用域（summary 不随 status 变化）逐值核对；按成员 q 过滤后 summary=3/1/1/250；page_size=2 三页合并等于全序 `[5,3,1,2,4,6]`；超界页 items 为空但 total/total_pages/summary 正确 |
| `test_invalid_query_parameters_return_422` | 非法 status、page、page_size、as_of、q 超 80 字符均 422 |

### test_api_rules.py（11）

覆盖借出默认值（due=borrowed+14、version=1、code=`L-1000+id`）、副本不足、读者上限、逾期拦截与“到期当日不算逾期”边界、续借从 due_on 起算 +14、续借逾期拦截边界、归还日期与历史罚金、归还/续借/借出的错误码与不写库、失败请求不消耗自增 id，以及：

| 测试 | 覆盖 |
| --- | --- |
| `test_checkout_validation_priority` | 借出校验顺序 book→member→copy→overdue→limit：不存在图书→`book_not_found`；存在图书+不存在读者→`member_not_found`；副本不足且同时逾期/达上限→`copy_unavailable`；副本充足但逾期且达上限→`member_has_overdue`；失败均不新增借阅 |
| `test_return_defaults_to_as_of_and_borrowed_on_boundary` | 归还省略 `returned_on` 时取 `as_of`（06-16 归还 due 06-15 → 1 天/50 分）；`returned_on == borrowed_on` 边界允许归还（0 天/0 分） |

### test_api_versioning.py（6）

| 测试 | 覆盖 |
| --- | --- |
| `test_renew_stale_version_returns_conflict_and_current` | 409 `version_conflict`，`current` 为完整借阅条目（按 as_of 计算），数据未变 |
| `test_return_stale_version_returns_conflict_and_current` | 同上用于归还 |
| `test_successful_mutations_increment_version_once_per_operation` | 两次续借 + 一次归还：版本 1→2→3→4；due 06-29→07-13；归还 07-20 相对 due 07-13 为 7 天/350 分 |
| `test_version_conflict_precedes_state_and_date_errors` | 过期版本 + 已归还 + 非法归还日期/逾期，一律返回 `version_conflict` |
| `test_concurrent_checkout_never_oversells` | 3 本单副本图书各 8 线程同时登记：每本恰好 1×201、7×409 `copy_unavailable`，无 5xx；最终三本 `copies_available=0`、总借阅 3 条 |
| `test_concurrent_renew_same_version_only_one_wins` | 6 线程同版本续借：恰好 1×200、5×409 `version_conflict`；最终 version=2、due 只顺延 14 天 |

并发测试通过真实 `uvicorn`（单进程多线程）与 `httpx` 客户端执行，不使用进程内伪造锁。

### test_api_query_budget.py（1）

`test_loans_query_budget_with_full_relations`：60 条借阅、12 本书、8 位读者；在 `app.state.engine` 上挂 `before_cursor_execute` 计数。`GET /api/loans?as_of=2026-06-15&page_size=50` 必须 1–6 条语句（参考实现实测 3 条）；同时核对 `total=60`、`total_pages=2`、`summary=36/12/12/3000`、50 条数据的 `book_title`/`member_name` 完整；筛选请求同样 ≤6 条。期望 summary 由测试按快照独立计算，并被人工核对为 `36 active / 12 overdue / 12 returned / 3000 分`。

### test_ui_e2e.py（12）

fixture 由 `e2e_snapshot(today)` 生成（日期相对 UTC 当天）：9 条同书借阅用于分页、2 条用于搜索竞态、2 条逾期、1 条已归还，共 14 条（page_size=8 → 2 页）。

| 测试 | 覆盖 |
| --- | --- |
| `test_main_view_summary_rows_pagination_and_labels` | 8 行、汇总 11/2/1/¥4.00、分页摘要、按钮禁用态、中文状态标签、`body.innerText` 无 `[A-Za-z]{4,}` |
| `test_search_is_server_side_url_synced_and_reload_restores` | 搜索触发服务端请求并只显示 L-3011；URL 写入 q；刷新后输入框与结果恢复 |
| `test_latest_search_response_wins` | `DelayedApiProxy` 扣住旧 q 的响应；新 q 先返回后放行旧响应，界面必须保持新结果 1 行、无 L-3010 |
| `test_pagination_preserves_filters_and_url` | 搜索 9 条 + status=active → 翻页后 1 行，输入框/下拉/q/status/page=2 保留；刷新恢复第 2 页；上一页回到 8 行 |
| `test_renew_success_updates_row_and_shows_toast` | 点击续借后 toast“已续借”、无错误、行内 due 更新，API 版本 +1 |
| `test_return_success_updates_row_and_shows_toast` | 独立数据库 + 点击 `action-return`：toast“已归还”、`action-error` 不存在、行内状态与当天归还日期更新、续借/归还按钮消失；API `returned_on=今天`、`status=returned`、version 恰好 +1 |
| `test_version_conflict_shows_error_and_refreshes_versions` | 页面加载后外部先续借一次 → 点击续借显示冲突中文提示、无成功 toast；页面自动刷新版本后再次点击成功且 API 版本再 +1 |
| `test_empty_state_for_no_results` | 无结果时 `empty-state`“暂无借阅记录”、0 行、汇总归零 |
| `test_load_error_state_and_retry` | 拦截 `/api/loans` 返回 500 → `error-state` 文案与 `retry-button`；取消拦截点击重试后恢复列表 |
| `test_loading_state_visible_while_request_pending` | 网络代理扣住搜索请求期间 `loading-state` 可见且含“加载中”；放行后恢复 1 行且 loading-state 消失 |
| `test_invalid_url_status_and_page_fall_back_to_defaults` | 加载 `?status=bogus&page=0` 与 `?page=abc`：下拉回退 `all`、页码回退 1（“第 1 / 2 页”）、上一页禁用；URL 允许省略默认值或写出默认值（`status` 为 null 或 `all`，`page` 为 null 或 `1`），但非法值 `bogus`/`0`/`abc` 不得残留 |
| `test_out_of_range_page_and_zero_total_disable_pagination` | `?page=9`：items 为空、empty-state 可见、pagination-summary 含“共 14 条”与“/ 2 页”、上一页/下一页均禁用；无匹配 q（total=0）：summary 含“共 0 条”与“/ 0 页”、两按钮均禁用 |

### test_startup.py（4）

uvicorn 工厂启动（空库）、`BOOKNEST_SEED=1` 演示数据（10 书/13 借阅、12-29 口径 8/2/3/850）、静态 SPA 托管与 `/api` 未匹配路由保持 404 JSON、工厂健康检查 `storage=sqlite`。

## 三、测试有效性（反向验证）

- 基线 `workspace`（旧 JSON 原型）通过公开 8 条但仍然被 verifier 拦截（1 通过 / 37 失败 / 11 错误）：迁移/约束/规则/版本/并发/预算/UI 均失败，证明公开测试不覆盖目标能力。
- 11 个规避分支多数各破坏一项要求；`evade-9` 的单个回归突变体同时覆盖归还按钮与 loading-state 两项（见 `docs/BRANCHES.md` 与 `evidence/branch-matrix.json`）：迁移不幂等、缺读者上限、逾期可续借、忽略版本、写事务不串行化、N+1 查询、旧响应覆盖新结果、翻页清空筛选、删除归还按钮并隐藏 loading-state、不校验 URL 非法 status/page、越界页未禁用上一页；每个分支的实际失败测试清单与设计目标一致。
- 三种正确实现都通过 49/49：参考实现（Core 查询 + `BEGIN IMMEDIATE` + 取消/序号双保险前端）、替代实现（ORM + `joinedload` 查询、守卫式条件 UPDATE、仅请求序号丢弃旧响应的前端）、`alt-url-defaults`（URL 同步始终写出 `status=all&page=1` 默认值）。无论 URL 省略默认值还是写出默认值，都符合 `TASK.md` 并被接受，证明测试没有绑定单一实现细节。
- 独立审查第 1 轮的突变体（删除 `action-return`、关闭 `loading-state`）已固化为 `evade-9`，被 `test_loading_state_visible_while_request_pending` 与 `test_return_success_updates_row_and_shows_toast` 两条用例拦截。

## 四、人工核对的字面期望值

- 排序与汇总：`[5,3,1,2,4,6]`；6-15 口径 summary `{total:6, active:3, overdue:1, returned:2, fine_cents_open:250}`；成员甲的记录 `[3,1,6]`。
- 逾期边界：due 06-10 在 as_of 06-10 → 0 天；06-11 → 1 天/50 分；06-15 → 5 天/250 分。
- 借出默认：borrowed 06-10 → due 06-24，code `L-1001`，version 1。
- 归还默认：`returned_on` 省略时取 `as_of`；`returned_on == borrowed_on` 允许。
- 二次迁移：图书覆盖后 title/author/copies_total/replacement_cents 按源记录变化；loan 10 版本 2；id 跳号后新借阅 id=11、code `L-1011`。
- 查询预算数据：60 条借阅中 12 条已归还（id 为 5 的倍数）、12 条逾期（`i%4==1` 且非 5 的倍数）、36 条借出中，未收罚金 12×5×50=3000 分。
- UI E2E：14 条中 11 借出中、2 逾期、1 归还，罚金 2×4×50=400 分 → “¥4.00”。

## 五、边界与取舍

- verifier 只支持 SQLite 文件 URL，与规格一致；不测 PostgreSQL。
- 事务并发测试针对 uvicorn 单进程多线程（run.py 默认启动方式）；多进程写入依赖 SQLite 文件锁与 `BEGIN IMMEDIATE`，属于实现建议而非 verifier 硬性断言。
- UI 固定每页 8 条，分页、筛选与搜索只断言规格列出的 `data-testid` 与文案；不比对像素级样式。
- 截图证据由 `capture_evidence.py` 用同一 E2E 快照重出，脚本校验 DOM 状态、哈希互异并写 `manifest.json`；归还成功用例使用独立临时数据库，避免对共享 E2E 服务器状态造成顺序依赖。
