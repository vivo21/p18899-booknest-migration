# 来源与授权说明

## 1. 题目与素材来源

- 本题（ClawHunt 问题 18899，题包名 BookNest 社区图书借阅台）由执行方为本次交付**原创编写**：业务故事、接口契约、旧原型代码、公开测试、参考解、替代解、规避实现、独立 verifier、文档与界面全部为新写内容。
- 没有使用任何真实客户、真实图书馆、真实借阅系统或真实生产数据；没有复制任何第三方题面、课程作业、开源项目源码或数据集。
- 所有图书、作者、ISBN、读者姓名、邮箱、借阅记录均为虚构，邮箱统一使用保留域名 `example.test`；号码仅用于演示，不对应任何真实出版物。
- 没有引用或打包第三方语料、图片、字体、音频或视频；界面样式为手写 CSS。
- 迁移测试夹具（`data/legacy_snapshot.json` 与 `verifier/` 内的快照）同样为虚构数据。

## 2. 软件依赖

- 后端通过 `pip` 使用 FastAPI、Pydantic、SQLAlchemy、uvicorn、pytest、httpx 等开源依赖；前端通过 `pnpm` 使用 React、Vite、TypeScript、Vitest、Testing Library、jsdom 等开源依赖。
- 依赖源码不进入本仓库；克隆后由包管理器按锁文件安装。各包的版本与许可证清单见 `third_party/python_packages.json`、`third_party/node_packages.json` 与 `THIRD_PARTY_NOTICES.md`。
- 页面验收使用本机已安装的 Microsoft Edge（Chromium），不随仓库分发浏览器。

## 3. 授权范围

- 原创题面、代码、测试与文档以 MIT License 发布（见 `LICENSE`）。
- 执行方在此授予买家及其指定接收方永久、全球、免费、可转授的权利：使用、复制、修改、合并、发布、分发、再许可本交付包，并将其纳入 AI 模型训练与评测数据集，无需另行署名（保留 MIT 许可证声明即可）。
- 第三方依赖各自遵循其原始许可证；它们仅作为运行与构建依赖被使用，未修改、未重新打包。

## 4. 可追溯性

- 题面规格：`TASK.md`。
- 初始工作区：公开仓库的 `workspace` 分支。
- 参考实现、替代实现、规避实现：分别位于 `solution-ref`、`alt-ref`、`evade-1` 至 `evade-8` 分支，补丁在 `solution/`。
- 判分器：`verifier/`；原始运行记录：`evidence/runs/`；分支矩阵：`evidence/branch-matrix.json`。
