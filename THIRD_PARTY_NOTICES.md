# 第三方依赖与许可证说明

本仓库不包含第三方依赖的源码副本。克隆后按 `backend/requirements*.txt`、`web/package.json` 与 `web/pnpm-lock.yaml` 安装；各依赖按其原始许可证使用。以下为直接依赖，完整清单见 `third_party/`。

## 后端（Python，29 个已安装发行包）

| 包 | 版本 | 许可证 |
| --- | --- | --- |
| fastapi | 0.115.14 | MIT |
| pydantic | 2.11.7 | MIT |
| SQLAlchemy | 2.0.41 | MIT |
| uvicorn | 0.35.0 | BSD-3-Clause |
| starlette | 0.46.2 | BSD-3-Clause |
| anyio | 4.16.0 | MIT |
| greenlet | 3.5.6 | MIT |
| pytest | 8.4.1 | MIT |
| httpx | 0.28.1 | BSD-3-Clause |
| playwright | 1.51.0 | Apache-2.0 |

`third_party/python_packages.json` 由当前虚拟环境用 `importlib.metadata` 实测生成，共 29 个发行包，字段包含名称、版本、许可证字段、许可证分类器与项目地址。部分发行包的许可证只在其分类器中声明（例如 FastAPI 的 MIT 分类器），清单保留原始字段。

## 前端（Node，184 个已安装包）

| 包 | 版本 | 许可证 |
| --- | --- | --- |
| react | 18.3.1 | MIT |
| react-dom | 18.3.1 | MIT |
| vite | 5.4.14 | MIT |
| typescript | 5.7.2 | Apache-2.0 |
| vitest | 2.1.9 | MIT |
| jsdom | 25.0.1 | MIT |
| @vitejs/plugin-react | 4.3.4 | MIT |
| @testing-library/react | 16.1.0 | MIT |
| @testing-library/jest-dom | 6.6.3 | MIT |
| @testing-library/user-event | 14.5.2 | MIT |
| esbuild | 0.21.5 | MIT |

`third_party/node_packages.json` 由 `web/node_modules/.pnpm` 下各包的 `package.json` 实测汇总，共 184 个包，全部带许可证字段。许可证分布为 Apache-2.0、BSD-2-Clause、BSD-3-Clause、CC-BY-4.0、ISC、MIT、MIT-0。

## 浏览器

页面验收使用本机已安装的 Microsoft Edge（Chromium），不随仓库分发；其许可证由 Microsoft 提供。

## 数据与内容

所有业务数据、演示数据与测试数据均为虚构；没有第三方语料、图片、字体、音频或视频。原创内容的授权范围见 `SOURCES.md` 与 `LICENSE`。
