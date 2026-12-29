# 参考解、替代解与规避补丁

所有补丁都以 `workspace` 分支为基线（`git diff workspace <branch>`），在仓库根目录执行：

```text
git switch -c my-booknest-fix workspace
git apply solution\reference.patch
```

| 文件 | 对应分支 | 内容 |
| --- | --- | --- |
| `reference.patch` | `solution-ref` | 参考实现：SQLAlchemy Core 查询 + `BEGIN IMMEDIATE` 写事务、迁移 CLI、借阅规则、乐观版本、服务端筛选分页 UI |
| `alternate.patch` | `alt-ref` | 另一种正确实现：ORM Session + `joinedload` 查询、守卫式条件 UPDATE、仅用请求序号丢弃旧响应的前端 |
| `alternate-url-defaults.patch` | `alt-url-defaults` | 第三种正确实现：与参考解相同，但 URL 同步始终写出默认值 `status=all&page=1`（验证“默认值可不写入”的另一种合规写法） |
| `evade-1.patch` | `evade-1` | 迁移不做 upsert：第二次运行违反主键/唯一约束 |
| `evade-2.patch` | `evade-2` | 借出时跳过读者可借上限校验 |
| `evade-3.patch` | `evade-3` | 续借时跳过逾期拦截 |
| `evade-4.patch` | `evade-4` | 续借与归还忽略请求版本号 |
| `evade-5.patch` | `evade-5` | 写事务不使用 `BEGIN IMMEDIATE`，并发借出可超借或报错 |
| `evade-6.patch` | `evade-6` | 列表为每条借阅单独查询图书标题与读者姓名（N+1） |
| `evade-7.patch` | `evade-7` | 前端不取消也不丢弃旧搜索响应 |
| `evade-8.patch` | `evade-8` | 前端翻页时清空搜索与状态筛选 |
| `evade-9.patch` | `evade-9` | 前端删除归还按钮并隐藏 loading-state（独立审查第 1 轮突变体） |
| `evade-10.patch` | `evade-10` | 前端不校验 URL 非法 status/page（不回退默认值） |
| `evade-11.patch` | `evade-11` | 前端越界页未禁用上一页按钮 |

补丁是完整的解题改动（与对应分支逐字节一致），不是最小差异片段。多数规避分支只围绕一个目标点改写，其余逻辑与参考解一致；`evade-9` 的单个回归突变体同时移除归还按钮与 `loading-state` 两项 UI 能力（对应独立审查第 1 轮突变体）。

验证任一分支：

```text
python verifier\run.py --branch solution-ref --result-json evidence\runs\solution-ref.json
```

详见根目录 `README.md` 与 `docs/BRANCHES.md`。
