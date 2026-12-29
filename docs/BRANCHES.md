# 分支、角色与判分结果

所有结果来自 `verifier/run.py --branch <name>` 的真实运行，原始输出在 `evidence/runs/<name>.json`；汇总在 `evidence/branch-matrix.json`。

## 分支列表

| 分支 | 角色 | 完整 commit | 公开后端 | 公开前端/构建 | 独立 verifier | 预期 |
| --- | --- | --- | --- | --- | --- | --- |
| `workspace` | 干净初始 workspace（旧 JSON 原型） | `8f29ea7d2b9114a80ce4cdcf4644b059ced27205` | 8/8 | 通过 | 1 通过 / 31 失败 / 8 错误 | 失败 |
| `solution-ref` | 参考实现 | `793850f118e0599415d266c1d2b04c22c154f4d9` | 8/8 | 通过 | 40/40 | 通过 |
| `alt-ref` | 另一种正确实现 | `7ae5812501c73f3526c39b8248f8f8c15609308c` | 8/8 | 通过 | 40/40 | 通过 |
| `evade-1` | 迁移不做 upsert | `b9849c2968c4f762511248e8ee9ab282276057e3` | 8/8 | 通过 | 39/40（迁移幂等） | 失败 |
| `evade-2` | 借出跳过读者上限 | `b9a30abc263044d1b37a400846f2e870131f310e` | 8/8 | 通过 | 38/40（上限 + 失败不耗 id） | 失败 |
| `evade-3` | 续借跳过逾期拦截 | `cd8d98078c4d9e9c613bcb58c63a5efc97eedf4c` | 8/8 | 通过 | 39/40（续借逾期） | 失败 |
| `evade-4` | 续借与归还忽略版本 | `1ca67ed9ddaefa0be76b371ecec6bc2cefea9220` | 8/8 | 通过 | 35/40（3 条版本 + 并发续借 + UI 冲突） | 失败 |
| `evade-5` | 写事务不使用 BEGIN IMMEDIATE | `3178cabb4d6468b6fc103223290446abafabcdc8` | 8/8 | 通过 | 39/40（并发借出） | 失败 |
| `evade-6` | 列表 N+1 查询 | `1bee2f7e28afbc176309def5ba5bb52abd753867` | 8/8 | 通过 | 39/40（查询预算） | 失败 |
| `evade-7` | UI 采纳旧搜索响应 | `8e74e49be3a380df46b7dd30ecd2fd3dc172550e` | 8/8 | 通过 | 39/40（搜索竞态） | 失败 |
| `evade-8` | UI 翻页清空筛选 | `2c0e663a8bb9e4db3aafb892579889da8a3bf20f` | 8/8 | 通过 | 39/40（翻页保留筛选） | 失败 |
| `review-p18899` | 审查包（默认分支，包含题面、verifier、补丁、证据） | 见 `git rev-parse review-p18899` | — | — | — | — |

## 规避分支的精确失败用例

| 分支 | 失败的 verifier 用例 |
| --- | --- |
| `evade-1` | `test_migration_is_idempotent_and_preserves_ids` |
| `evade-2` | `test_checkout_member_loan_limit`、`test_failed_checkout_does_not_mutate_or_consume_ids` |
| `evade-3` | `test_renew_overdue_blocked_with_boundary` |
| `evade-4` | `test_renew_stale_version_returns_conflict_and_current`、`test_return_stale_version_returns_conflict_and_current`、`test_version_conflict_precedes_state_and_date_errors`、`test_concurrent_renew_same_version_only_one_wins`、`test_version_conflict_shows_error_and_refreshes_versions` |
| `evade-5` | `test_concurrent_checkout_never_oversells` |
| `evade-6` | `test_loans_query_budget_with_full_relations` |
| `evade-7` | `test_latest_search_response_wins` |
| `evade-8` | `test_pagination_preserves_filters_and_url` |

## 为什么基线是“可运行但不合格”

`workspace` 的旧原型通过公开 8 条后端测试与 7 条前端测试、前端可构建，但 verifier 只在 `test_static_spa_is_served_and_api_404_kept_json` 上通过：迁移命令不存在、没有 SQLAlchemy 引擎、schema/约束缺失、规则/版本/并发/预算/服务端分页 UI 均不满足。这证明公开测试只保护旧契约，目标能力由独立 verifier 判定。

## 补丁与分支一致性

`solution/*.patch` 由 `git diff workspace <branch>` 生成；10 个补丁都在 `workspace` 上 `git apply --check` 通过（实测输出见 `SELF-CHECK.md`）。分支与补丁的对应关系见 `solution/README.md`。
