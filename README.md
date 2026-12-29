# BookNest 社区图书借阅台

旧原型把借阅数据放在一个 JSON 文件里：后端路由、校验和读写写在同一模块，前端一次取回全部记录后在浏览器里筛选。这个工作区是重构迁移任务的起点，公开冒烟测试当前全部通过。

## 技术栈

- 后端：Python 3.10+、FastAPI 0.115.14、Pydantic 2.11.7、SQLAlchemy 2.0.41、uvicorn 0.35.0、SQLite。
- 前端：Node.js 20+、React 18.3.1、TypeScript 5.7.2、Vite 5.4.14、Vitest 2.1.9；包管理使用 pnpm。

## 启动

```text
python -m venv .venv
.venv\Scripts\python -m pip install -r backend\requirements-dev.txt
.venv\Scripts\python -m pytest backend\tests -q
.venv\Scripts\python -m uvicorn booknest.main:create_app --factory --app-dir backend --host 127.0.0.1 --port 8000
```

```text
cd web
pnpm install --frozen-lockfile
pnpm test
pnpm build
```

后端工厂为 `booknest.main.create_app(database_url=None, *, seed=None, static_dir=None)`。默认数据库地址 `sqlite:///data/booknest.db`，当前旧原型会在同名位置使用 `.json` 文件；演示数据在 `backend/booknest/demo_data.py` 与 `data/legacy_snapshot.json`。构建后的 `web/dist` 由后端在 `/` 托管。

## 任务

完整要求、接口契约、目标数据模型、迁移命令语义、并发与查询预算、前端 `data-testid` 与完成条件见 **`TASK.md`**。迁移后的数据必须来自 SQLite 数据库，迁移命令为：

```text
python -m booknest.migrate --source data\legacy_snapshot.json --database sqlite:///data/booknest.db
```

## 目录

| 路径 | 内容 |
| --- | --- |
| `backend/booknest/` | 后端代码（待迁移） |
| `backend/tests/` | 公开冒烟测试（8 条，迁移前后都应通过） |
| `data/legacy_snapshot.json` | 旧数据快照（虚构演示数据） |
| `web/src/` | React 前端（待迁移） |
| `TASK.md` | 任务说明与验收要求 |
| `SOURCES.md`、`THIRD_PARTY_NOTICES.md`、`third_party/` | 来源、授权与第三方依赖清单 |
| `LICENSE` | MIT 许可证 |

## 范围

修改 `backend/booknest/` 与 `web/src/`，可按需要新增模块与文件；不要修改 `backend/tests/` 的公开测试与 `TASK.md`。所有数据均为虚构，不含真实个人信息或有效凭证。
