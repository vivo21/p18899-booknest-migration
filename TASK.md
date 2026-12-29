# BookNest 社区图书借阅台：存储与交互重构迁移任务

## 一、背景

BookNest 是社区图书角的借阅登记台。馆员可以查看图书、读者与借阅记录，在列表里检索、筛选、续借和归还。

现有实现是一个可以运行的旧原型：后端的路由、校验和读写全部写在一个模块里，数据保存在一个 JSON 文件中；前端一次取回全部借阅记录，在浏览器里筛选。它在小规模演示时工作正常，公开冒烟测试全部通过，但在真实使用中暴露出一组问题：

- 并发写入会互相覆盖：两个请求同时改写同一个 JSON 文件，后写者覆盖先写者。
- 数据没有数据库约束：借阅可以指向不存在的图书或读者，编号可以重复。
- 借阅规则缺失：没有读者可借上限、逾期拦截与续借限制。
- 版本号只增不校验：过期页面提交的修改会静默覆盖别人的修改。
- 列表接口把全部记录读入内存后再拼装，图书与读者信息逐行拼装，数据量上来后无法满足查询预算。
- 页面没有服务端筛选与分页，筛选状态不进入 URL，刷新后丢失；快速输入时旧请求的响应会覆盖新结果。

你的任务是把它迁移为 **SQLAlchemy 2 + SQLite** 的分层实现，保留旧 HTTP 契约与公开测试，补齐业务规则、乐观版本、事务与并发安全、查询预算，并把前端迁移为服务端筛选与分页，使公开测试、构建与独立 verifier 全部通过。

## 二、技术栈与运行环境

- 后端：Python 3.10+、FastAPI 0.115.14、Pydantic 2.11.7、SQLAlchemy 2.0.41、uvicorn 0.35.0、SQLite。数据库访问必须使用 SQLAlchemy 的 Engine 与 ORM（或 `select()` + Core），不得继续用 JSON 文件存放业务数据。
- 前端：Node.js 20+、React 18.3.1、TypeScript 5.7.2、Vite 5.4.14、Vitest 2.1.9；`web/` 使用 pnpm，锁文件为 `pnpm-lock.yaml`。
- 测试：pytest 8.4.1；数据库使用本地 SQLite 文件，无需外部服务。

### 启动后端

在仓库根目录执行：

```text
python -m venv .venv
.venv\Scripts\python -m pip install -r backend\requirements-dev.txt
.venv\Scripts\python -m pytest backend\tests -q
.venv\Scripts\python -m uvicorn booknest.main:create_app --factory --app-dir backend --host 127.0.0.1 --port 8000
```

- 数据库 URL 默认是 `sqlite:///data/booknest.db`（相对仓库根目录），可用环境变量 `BOOKNEST_DATABASE_URL` 覆盖。
- `BOOKNEST_SEED=1` 强制清空业务表并写入演示数据；`BOOKNEST_SEED=0` 不写演示数据；未设置时仅在空库写入演示数据。
- 静态目录默认是 `web/dist`，可用 `BOOKNEST_STATIC_DIR` 覆盖。目录存在时，后端在 `/` 托管构建产物，非 `/api` 路径回退到 `index.html`。

### 启动前端

```text
cd web
pnpm install --frozen-lockfile
pnpm test
pnpm build
```

开发模式 `pnpm dev` 把 `/api` 代理到 `http://127.0.0.1:8000`。构建后的 `web/dist` 由 FastAPI 在同一端口托管。

### 应用工厂（验收接口，必须保留）

```python
booknest.main.create_app(database_url=None, *, seed=None, static_dir=None)
```

- `database_url` 为 SQLite URL；为空时读取 `BOOKNEST_DATABASE_URL`，再回退到默认库。
- `seed=True` 清空业务数据并写入演示数据；`seed=False` 不写；`seed=None` 仅在空库时写入。
- 创建 `app.state.engine`，其值必须是 SQLAlchemy 的 `Engine` 实例，verifier 会在该引擎上挂事件监听统计真实执行的 SQL 语句。
- `booknest` 包与 `booknest.main` 模块路径保持可导入；`python -m booknest.migrate` 保持可执行。

## 三、目标数据模型

SQLite 中建立以下三张业务表，表名与列名固定（verifier 会直接检查）：

**books**

| 列 | 约束 |
| --- | --- |
| id | INTEGER 主键 |
| title | TEXT NOT NULL |
| author | TEXT NOT NULL |
| isbn | TEXT NOT NULL，唯一 |
| copies_total | INTEGER NOT NULL |
| replacement_cents | INTEGER NOT NULL |

**members**

| 列 | 约束 |
| --- | --- |
| id | INTEGER 主键 |
| name | TEXT NOT NULL |
| email | TEXT 可为空 |
| max_loans | INTEGER NOT NULL |

**loans**

| 列 | 约束 |
| --- | --- |
| id | INTEGER 主键 |
| code | TEXT NOT NULL，唯一 |
| book_id | INTEGER NOT NULL，外键指向 `books.id` |
| member_id | INTEGER NOT NULL，外键指向 `members.id` |
| borrowed_on | DATE NOT NULL |
| due_on | DATE NOT NULL |
| returned_on | DATE 可为空 |
| version | INTEGER NOT NULL，默认 1 |

- 每个连接都要启用 `PRAGMA foreign_keys=ON`；在运行期插入指向不存在图书或读者的借阅记录必须被数据库拒绝。
- 日期以 ISO `YYYY-MM-DD` 保存；金额一律用整数分。
- 业务口径中的“今天”是 UTC 日期。
- 可以按需增加其他表（例如迁移记录），但不得用 JSON 字段替代上述规范化列。

## 四、数据迁移命令

```text
python -m booknest.migrate --source <源JSON路径> --database <sqlite URL>
```

源文件的顶层结构与 `data/legacy_snapshot.json` 一致：

```json
{
  "books": [{"id": 1, "title": "书名", "author": "作者", "isbn": "...", "copies_total": 2, "replacement_cents": 5800}],
  "members": [{"id": 1, "name": "读者", "email": "reader@example.test", "max_loans": 3}],
  "loans": [{"id": 1, "code": "L-1001", "book_id": 1, "member_id": 1, "borrowed_on": "2026/12/01", "due_on": "2026-12-15", "returned_on": null}]
}
```

规范化规则：

- 文本字段去掉首尾空白；`title`、`author`、`isbn`、`name`、`code` 去掉空白后不得为空，否则迁移失败。
- `email` 去空白后为空串时写入 NULL。
- `copies_total`、`max_loans` 允许整数或纯数字字符串。
- `replacement_cents`：整数或字符串。字符串带小数点时按元计并换算为分（可带 `$`、`¥`、千分位逗号），例如 `"$58.00"` → `5800`、`"¥12.34"` → `1234`；不带小数点时按整数分读取（可带 `$`、`¥`、千分位逗号），例如 `"5800"` → `5800`、`"4,200"` → `4200`；精度不足一分的（如 `"58.005"`）视为非法。
- `borrowed_on`、`due_on`、`returned_on` 允许 `YYYY-MM-DD` 与 `YYYY/MM/DD`；`returned_on` 为 `null` 或空串时写入 NULL；其他格式视为非法。
- 借阅的 `version` 缺省为 1。
- 借阅引用的 `book_id` 或 `member_id` 在导入后的库中不存在时，跳过该条借阅并计入 `skipped_orphan`；图书与读者本身不得跳过（字段非法即失败）。
- 按 `id` 执行 upsert：不存在则插入（计 `inserted`），已存在则用源记录覆盖（计 `updated`，无论字段是否变化）。重复执行迁移不得新增行、不得改变内容。
- 用显式 `id` 写入后，后续通过 API 新建的记录从当前最大 `id + 1` 继续。
- 整批迁移在一个事务内完成：任何解析错误、约束冲突或类型错误都必须返回非零退出码，并且本次不留下任何已写入的行。源文件不存在同样返回非零退出码。
- 成功时标准输出只输出一个 JSON 对象（可跨多行），可被整体解析：

```json
{
  "books": {"processed": 3, "inserted": 2, "updated": 1},
  "members": {"processed": 2, "inserted": 2, "updated": 0},
  "loans": {"processed": 4, "inserted": 3, "updated": 0, "skipped_orphan": 1}
}
```

`processed` 是源文件中该集合的记录数（借阅也按源条数统计）；`skipped_orphan` 是跳过的借阅条数（计入 `processed`，不计入 `inserted` 与 `updated`）。

数据迁移必须真正实现：迁移之后启动应用，读数来自 SQLite 数据库，`GET /api/health` 的 `storage` 为 `"sqlite"`。

## 五、HTTP 契约（保留兼容并补齐语义）

所有接口返回 JSON；日期使用 `YYYY-MM-DD`；未显式给出日期时使用 UTC 当天。

### 1. 健康检查

`GET /api/health` → `{"status": "ok", "storage": "sqlite"}`。

### 2. 图书列表

`GET /api/books` → `{"items": [...], "total": N}`，按 `id` 升序。条目字段固定为：

`id`、`title`、`author`、`isbn`、`copies_total`、`copies_available`、`replacement_cents`。

`copies_available = copies_total − 未归还借阅数`，未归还指 `returned_on` 为空；不考虑日期。`total` 为条目数。

### 3. 读者列表

`GET /api/members` → `{"items": [...], "total": N}`，按 `id` 升序。条目字段固定为：

`id`、`name`、`email`、`max_loans`、`active_loans`。

`active_loans` 为该读者未归还借阅数。

### 4. 借阅列表

`GET /api/loans` 查询参数：

| 参数 | 说明 |
| --- | --- |
| `q` | 可选；去掉首尾空白后最长 80 字符（超长返回 422）；在 `code`、图书标题、读者姓名上做不区分大小写的**字面子串**匹配；`%`、`_`、反斜杠都按普通字符处理；空白串表示不过滤 |
| `status` | `all`（默认）、`active`、`overdue`、`returned` 之一；其他值返回 422 |
| `as_of` | `YYYY-MM-DD`；默认 UTC 当天；格式非法返回 422 |
| `page` | 从 1 开始，默认 1；小于 1 返回 422 |
| `page_size` | 1–50，默认 8；越界返回 422 |

借阅条目字段固定为：

`id`、`code`、`book_id`、`book_title`、`member_id`、`member_name`、`borrowed_on`、`due_on`、`returned_on`、`status`、`overdue`、`overdue_days`、`fine_cents`、`version`。

计算口径（全部以请求的 `as_of` 为准）：

- 未归还（`returned_on` 为空）时 `effective_end = as_of`；已归还时 `effective_end = returned_on`。
- `overdue_days = max(0, (effective_end − due_on).days)`；`fine_cents = overdue_days × 50`。
- `overdue = returned_on 为空 且 overdue_days > 0`。
- `status`：已归还时为 `returned`；未归还且 `overdue` 为真时为 `overdue`；否则为 `active`。
- 已归还的借阅保留归还时点算出的历史 `overdue_days` 与 `fine_cents`，`overdue` 恒为 `false`。
- 排序固定为 `due_on` 升序，其次 `id` 升序；分页沿用同一排序，不得重复或遗漏。

`status` 过滤含义：

| 值 | 条件 |
| --- | --- |
| `all` | 不过滤 |
| `active` | 未归还，且 `due_on >= as_of` |
| `overdue` | 未归还，且 `due_on < as_of` |
| `returned` | 已归还 |

响应结构：

```json
{
  "items": [],
  "page": 1,
  "page_size": 8,
  "total": 0,
  "total_pages": 0,
  "as_of": "2026-12-29",
  "summary": {"total": 0, "active": 0, "overdue": 0, "returned": 0, "fine_cents_open": 0}
}
```

- `items` 是过滤并按排序分页后的当前页；`total` 是同时满足 `q` 与 `status` 的记录数；`total_pages = ceil(total / page_size)`，`total` 为 0 时为 0；页码超出范围时 `items` 为空数组，`total`、`total_pages`、`summary` 仍按下述口径返回。
- `summary` 描述满足 `q`、**不应用 `status` 过滤**的完整集合：`total` 为该集合总数，`active` / `overdue` / `returned` 分别为三种状态的条数，`fine_cents_open` 为该集合中 `status=overdue` 记录的 `fine_cents` 之和。
- `as_of` 为本次实际使用的日期字符串。

### 5. 借出登记

`POST /api/loans`，成功返回 201 与借阅条目。

请求体：`book_id`、`member_id` 必填（≥1）；`borrowed_on` 可选（缺省为 `as_of`）；`as_of` 可选（缺省为 UTC 当天）。

校验顺序固定为：图书存在 → 读者存在 → 当前可借副本充足 → 读者没有逾期未还借阅 → 读者未归还借阅数小于 `max_loans`。

- 当前可借副本充足：该书未归还借阅数 **小于** `copies_total`。
- 读者逾期判定：存在未归还借阅，且其 `due_on < borrowed_on`（`due_on == borrowed_on` 不算逾期）。
- 读者未归还借阅数 **小于** `max_loans`。

错误码：

| 状态码 | `detail` | 含义 |
| --- | --- | --- |
| 404 | `book_not_found` | 图书不存在 |
| 404 | `member_not_found` | 读者不存在 |
| 409 | `copy_unavailable` | 该书已无未归还的空闲副本 |
| 409 | `member_has_overdue` | 读者存在逾期未还借阅 |
| 409 | `loan_limit_reached` | 读者未归还借阅数已达上限 |

新建记录：`version` 初始为 1，`code = "L-" + (1000 + id)`，`due_on = borrowed_on + 14 天`，`returned_on` 为空；响应条目按请求的 `as_of`（缺省为 UTC 当天）计算 `status`、`overdue`、`overdue_days`、`fine_cents`。

### 6. 续借

`POST /api/loans/{id}/renew`，请求体 `version` 必填（≥1），`as_of` 可选（缺省 UTC 当天）。成功返回 200 与更新后的借阅条目。

校验顺序：借阅存在 → `version` 等于当前版本 → 未归还 → 在 `as_of` 未逾期。对应错误：

| 状态码 | `detail` | 含义 |
| --- | --- | --- |
| 404 | `not_found` | 借阅不存在 |
| 409 | `version_conflict` | 版本已过期；响应额外带 `current`，为按本次 `as_of` 计算的当前条目 |
| 409 | `already_returned` | 已归还的借阅不能续借 |
| 409 | `overdue_cannot_renew` | `due_on < as_of` 时不能续借（`due_on == as_of` 可以续借） |

成功时 `due_on` 在原到期日基础上加 14 天（从 `due_on` 起算，不是从 `as_of` 起算），`version` 恰好加 1。

### 7. 归还

`POST /api/loans/{id}/return`，请求体 `version` 必填（≥1），`returned_on` 可选（缺省为 `as_of`），`as_of` 可选（缺省 UTC 当天）。成功返回 200 与更新后的借阅条目。

校验顺序：借阅存在 → `version` 等于当前版本 → 未归还 → `returned_on >= borrowed_on`。对应错误：

| 状态码 | `detail` | 含义 |
| --- | --- | --- |
| 404 | `not_found` | 借阅不存在 |
| 409 | `version_conflict` | 版本已过期；响应额外带 `current` |
| 409 | `already_returned` | 已归还的借阅不能再次归还 |
| 422 | `invalid_return_date` | 归还日期早于借阅日期 |

成功时写入 `returned_on`，`version` 恰好加 1。

### 8. 错误响应与优先级

- 业务错误响应体为 `{"detail": "<稳定错误码>"}`；`version_conflict` 额外带 `current` 字段，内容为当前借阅条目（按本次请求的 `as_of` 或 UTC 当天计算）。
- 版本校验先于“已归还”“逾期”“归还日期”等状态与日期校验；版本不匹配时一律返回 `version_conflict`。
- 任何失败请求都不得写入或修改数据，包括借阅总数、版本号、日期与自增序列。
- 请求体或查询参数校验失败返回 422（错误体结构不限定）。

## 六、并发与一致性要求

- 多个请求并发为同一本书登记借出：成功数不得超过可用副本数，失败请求返回 409 `copy_unavailable`（不得出现 500 或其他错误码）；数据库中该书的未归还借阅数不得超过 `copies_total`。
- 多个请求携带同一 `version` 并发续借（或归还）同一借阅：至多一个成功，其余返回 409 `version_conflict`；版本号只增加一次，到期日（或归还日期）只变化一次。
- 版本检查与写入必须在同一个事务内完成；失败必须回滚。

## 七、查询预算

`GET /api/loans` 的任一合法请求（`page_size ≤ 50`）最多执行 **6 条** SQL 语句，包含总数、汇总、分页数据以及图书标题、读者姓名的加载。verifier 在 `app.state.engine` 上挂载 `before_cursor_execute` 事件，统计该请求期间真实执行的语句数。

必须真实从数据库加载并返回完整的 `book_title`、`member_name`、`summary`、`total` 等字段，不得通过删减字段、缓存整份响应或跳过数据加载来满足预算。

## 八、前端交互要求

界面文案为简体中文。状态枚举在 API 中保持英文编码，在页面上只能通过 `labels.ts` 的 `STATUS_LABELS` 映射为中文；筛选项标签、按钮、空态、加载态、错误提示同样使用中文，不得把接口枚举值直接渲染成用户可见文字。

1. **固定每页 8 条，服务端筛选与分页**：列表请求 `GET /api/loans` 必须携带 `q`、`status`、`page`、`page_size=8`（`status=all` 时可不带或带 `all`），页面只渲染当前页 `items`。
2. **URL 同步与恢复**：URL 查询参数 `q`、`status`、`page` 与当前筛选状态一致（默认值可不写入）；首次加载从 URL 读取（`status` 非法回退 `all`，`page` 非法或小于 1 回退 1）；搜索词或状态变化时把 `page` 重置为 1；翻页只改变 `page`，保留 `q` 与 `status`；刷新带参数的 URL 后恢复到同一筛选与页码。
3. **搜索防抖与竞态**：搜索输入使用约 250ms 防抖（可更短）；同一页面只采纳最新一次列表请求的结果。旧请求可以中止，也可以用请求序号丢弃；旧响应不得覆盖新筛选条件下的结果。
4. **汇总卡片**：`summary-active`、`summary-overdue`、`summary-returned` 分别显示“借出中 N”“已逾期 N”“已归还 N”；`summary-fine` 显示“未收罚金 ¥X.XX”；数值取自最近一次成功响应中 `summary` 的 `active`、`overdue`、`returned`、`fine_cents_open`。
5. **分页控件**：`pagination-summary` 文本为 `第 {page} / {total_pages} 页 · 共 {total} 条`；`page-prev` 在第 1 页禁用，`page-next` 在最后一页禁用；页码超出范围或总数为 0 时两个按钮都禁用。
6. **行操作**：未归还的行显示“续借”“归还”按钮（`action-renew`、`action-return`），已归还的行不显示按钮，只显示“已归还”。点击后调用对应 POST 接口，请求体的 `version` 取该行当前的 `version`。
   - 成功：刷新当前页列表，并显示 `toast`：“已续借”或“已归还”。
   - 失败：在 `action-error` 中显示 `labels.ts` 映射的中文错误（未知错误码使用 `default` 文案）；不得出现成功提示。`version_conflict` 时同时重新加载当前页以刷新行版本，已经显示的错误提示保持可见。
7. **加载、错误与空态**：请求进行中显示 `loading-state`；请求失败显示 `error-state`，文案为“加载失败，请稍后重试。”并提供 `retry-button`，点击后重新请求；非加载、非错误且当前页无记录时显示 `empty-state`，文案为“暂无借阅记录”。
8. **文字闸门**：页面主标题为“图书借阅台”。整页可见文本不得出现拉丁字母组成的单词（借阅编号如 `L-1001`、ISO 日期除外）；verifier 会取 `document.body.innerText` 并以 `[A-Za-z]{4,}` 扫描。

必须保留以下 `data-testid`：`summary-active`、`summary-overdue`、`summary-returned`、`summary-fine`、`search-input`、`status-filter`、`loan-row`、`pagination-summary`、`page-prev`、`page-next`、`action-renew`、`action-return`、`toast`、`action-error`、`empty-state`、`error-state`、`retry-button`、`loading-state`。

## 九、完成条件

1. 第三节到第八节的要求全部实现，页面与服务端行为一致。
2. `pytest backend/tests -q` 全部通过。
3. `cd web && pnpm test` 全部通过，`cd web && pnpm build` 成功。
4. 独立 verifier 在基线实现上失败，在参考实现与另一种正确实现上通过；不完整或规避实现（缺业务规则、忽略版本、并发超借、逐行查询、旧响应覆盖、翻页丢筛选等）被 verifier 拦截。
5. 保持公开测试、演示数据、接口字段、已有中文文案与 `data-testid` 兼容；不要修改 `backend/tests/` 中的公开测试与 `TASK.md` 来规避要求。
6. `python -m booknest.migrate` 能把 `data/legacy_snapshot.json` 导入目标 SQLite 数据库，重复执行保持幂等。
7. 独立 verifier 通过 `booknest.main.create_app(database_url=None, *, seed=None, static_dir=None)` 启动应用，通过 `app.state.engine` 统计真实 SQL 语句，并通过真实 uvicorn 进程与 Edge 浏览器验收页面。保持这个工厂接口、数据库引擎状态与模块路径可导入。

## 十、范围与来源

- 修改范围：`backend/booknest/` 与 `web/src/`（可新增模块、文件）；`backend/tests/`、`TASK.md`、`README.md` 与 `labels.ts` 中已有的中文文案作为回归依据。
- 允许调整 `web/package.json` 的脚本但必须保留 `test`、`build`；新增依赖须同步锁文件并在 `THIRD_PARTY_NOTICES.md` 登记。
- 所有图书、作者、读者、邮箱与借阅记录均为虚构数据，不含真实个人信息或有效凭证。
- 原创代码与题面以 MIT License 发布，见 `LICENSE`；第三方依赖与许可证见 `SOURCES.md`、`THIRD_PARTY_NOTICES.md` 与 `third_party/`。
