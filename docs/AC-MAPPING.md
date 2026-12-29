# 交付物与验收标准映射

## 一、工单【每题须含】逐项对照（原文 → 证据）

| # | 工单原文条目 | 证据（文件 / 分支 / 测试 / 运行记录） | 状态 |
| --- | --- | --- | --- |
| 1 | 任务说明 | `TASK.md`：背景、技术栈与运行、目标数据模型、迁移命令语义、HTTP 契约、并发、查询预算、前端交互、完成条件、范围；`README.md` 为包说明 | 有 |
| 2 | 初始 workspace（保留模块关系/依赖/业务数据/必要服务） | `workspace` 分支：`backend/booknest/` 旧 JSON 原型（main/config/legacy_store/schemas/demo_data）、`backend/tests/` 8 条公开测试、`web/` React 18 + Vite 前端、`data/legacy_snapshot.json`（10 书 / 6 读者 / 13 借阅，虚构数据）、`backend/requirements*.txt`、`web/pnpm-lock.yaml`、`.gitattributes` | 有 |
| 3 | 参考解 | `solution-ref` 分支（SQLAlchemy 2 + SQLite 分层、迁移命令、借阅规则、乐观版本、BEGIN IMMEDIATE 并发写、≤6 条 SQL、服务端筛选分页 UI）；补丁 `solution/reference.patch` | 有 |
| 4 | 验收标准或 verifier | `TASK.md` 第九节完成条件；独立 `verifier/` 49 条测试 + `verifier/run.py` + `verifier/capture_evidence.py` + `verifier/validate_evidence.py` + `verifier/measure_query_budget.py`；`docs/VERIFIER-DESIGN.md` 逐条说明；原始运行在 `evidence/runs/` | 有 |
| 5 | 来源与授权说明 | `SOURCES.md`（原创声明、虚构数据、授权范围含 AI 训练与评测）、`LICENSE`（MIT）、`THIRD_PARTY_NOTICES.md`、`third_party/python_packages.json`（29）、`third_party/node_packages.json`（184） | 有 |

## 二、平台验收标准逐条证据

| AC | 原文要求 | 交付证据 | 结论 |
| --- | --- | --- | --- |
| AC1 | 一道完整的「FastAPI + React·重构迁移」题：任务说明、初始 workspace、参考解、verifier 齐全 | 上表 1–4；`workspace` = `8f29ea7d2b9114a80ce4cdcf4644b059ced27205`；`solution-ref` = `793850f118e0599415d266c1d2b04c22c154f4d9`；`verifier/` 49 条（schema/migration 8、HTTP 契约 7、业务规则 11、版本与并发 6、查询预算 1、UI E2E 12、启动 4） | 满足 |
| AC2 | 环境能独立启动并稳定复现 | `verifier/test_startup.py` 4 条：uvicorn 工厂启动、空库、`BOOKNEST_SEED=1` 演示数据、静态 SPA 与 `/api` 404；`verifier/run.py --branch <branch>` 一条命令完成安装、公开后端 8 条、公开前端 7 条、构建、独立 verifier。`evidence/runs/*.json` 保存完整命令、stdout/stderr、退出码、版本号与耗时；全新匿名克隆复验记录见 `SELF-CHECK.md` 第四道闸门 | 满足 |
| AC3 | verifier 由工程师独立设计复核，覆盖功能与回归，含正确性检查，适用时含性能/交互 | `docs/VERIFIER-DESIGN.md` 给出 49 条测试的设计意图、字面期望值（人工核对）、独立 oracle（直接读 SQLite 约束、迁移后原始 JSON 对账、按快照独立计算 summary）、查询预算用 SQLAlchemy `before_cursor_execute` 实测、Edge/Playwright 12 条交互（含 loading-state、归还成功、URL 非法回退、越界/零总数分页禁用）与中文文案扫描；`docs/REVIEW.md` 记录内部设计复核与本轮已知范围；独立复核由工作台审查 Agent 执行 | 满足（待第 2 轮独立审查） |
| AC4 | 不完整实现与规避测试不通过；不同正确实现均通过 | `evidence/branch-matrix.json` + `evidence/runs/`：`solution-ref` 49/49、`alt-ref` 49/49（ORM 查询 + 守卫式 UPDATE + 仅序号丢弃旧响应的前端）、`alt-url-defaults` 49/49（URL 同步始终写出默认值 `status=all&page=1`）；`workspace` 与 `evade-1`…`evade-11` 均未通过 verifier，且各自失败点与规避设计一致 | 满足 |
| AC5 | 附来源与授权说明 | `SOURCES.md` 声明原创、无真实数据/无第三方语料、第三方依赖仅按许可证使用、授予买家 AI 训练与评测使用权；`LICENSE` MIT；依赖清单按实际安装生成 | 满足 |

## 三、任务完成条件（TASK.md 第九节）对照

| 完成条件 | 证据 |
| --- | --- |
| 1. 数据模型、迁移、HTTP 契约、规则、并发、查询预算、前端全部实现 | `solution-ref` 分支；verifier 49/49 |
| 2. 公开后端测试通过 | `evidence/runs/solution-ref.json` → `checks.public_backend.summary.passed=8` |
| 3. 公开前端测试与构建通过 | `checks.public_frontend.exit_code=0`、`checks.web_build.exit_code=0`；7 条前端测试 |
| 4. 基线失败、参考/替代/第三实现通过、规避被拦截 | `evidence/branch-matrix.json` |
| 5. 保持公开测试/演示数据/字段/文案兼容 | `backend/tests/test_public_smoke.py` 在 `workspace`、`solution-ref`、`alt-ref` 上均 8/8；`web/src/labels.ts` 未改 |
| 6. `python -m booknest.migrate` 幂等 | `verifier/test_schema_migration.py::test_migration_is_idempotent_and_preserves_ids`、`test_migration_malformed_source_is_atomic`、`test_migration_second_run_overwrites_fields_and_continues_ids`、`test_migration_money_formats_extended` |
| 7. 工厂接口、`app.state.engine`、真实 uvicorn/Edge 可验 | `verifier/test_startup.py`、`verifier/test_api_query_budget.py`、`verifier/test_ui_e2e.py` |
