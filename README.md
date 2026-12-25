# CTX-Server

**ClassTopLand Next** 的云端管理服务，提供账号与设备管理、课表与展示配置编辑、不可变发布历史、设备共享、插件市场以及可持久化的模拟设备。

仓库包含三部分：

- **后端（`backend/ctx_server/`）**：Flask API、SQLAlchemy 数据模型、校验、认证与设备协议实现，以及 Python 模拟设备。
- **管理端（`frontend/`）**：Vue 3 + TypeScript 中文控制台，覆盖课表编排、展示配置、教室运维和插件市场。
- **共享契约（`contracts/`）**：OpenAPI 与 JSON Schema 定义，用于同步前后端类型（`frontend/src/wire.ts` 由契约生成）。

## 核心功能

| 模块 | 主要能力 |
| --- | --- |
| 账号与安全 | 用户名密码注册、图形验证码、数据库会话、CSRF 防护、固定窗口限流 |
| 设备与分组 | 配对码配对、重新配对、分组管理、在线状态、撤销与清理、独立双通道同步 |
| 设备共享 | 按单台或分组共享给其他账号，支持细粒度权限预设、邀请接受/拒绝/退出与实时撤销 |
| 课表与自动化 | 原生 JSON 档案导入、网页新建与可视化编辑（科目、时间线、周课表、自动化规则）、日期预览 |
| 展示配置 | 外观、课程条、全局提醒、桌面倒计时、窗口拦截、插件偏好、自动更新开关（按格式版本协商） |
| 发布与回滚 | 发布预览、固定目标与幂等提交、双通道应用回执、不可变历史与一键回滚 |
| 远程运维 | 临时调课、通知、应用重启、Windows 电源操作、远程应用更新、插件静默安装、规则单台执行与实时截屏 |
| 插件市场 | 从 GitHub Release 读取 `.ctxpkg` 并直接上架，内置周期同步校验，下载时流式反代透传包体 |

> **提示**　课表草稿与发布正文按账号隔离；设备离线时继续保留最后一次成功应用的内容。

## 快速开始

### 环境要求

- Python 3.13+
- Node.js 24 与 npm
- 可选：MySQL 8.0+（仅在连接 MySQL 开发库或运行 MySQL 验收时需要）
- 可选：Docker Desktop / Docker Engine（仅在启动测试库或容器部署时需要）

### 一键本地启动（推荐）

在仓库根目录执行：

- **Windows**：运行 `.\dev.cmd`（也可在资源管理器中双击 `dev.cmd`）
- **Linux / macOS**：运行 `bash dev.sh`

脚本会自动完成以下事情：

1. 在缺少依赖时创建 `.venv` 并安装后端、前端依赖；
2. 默认使用 Flask 实例目录下的 SQLite 文件 `ctx-development.db` 并执行数据库迁移；
3. 在同一终端启动 Flask（`http://127.0.0.1:5000`）与 Vite（`http://127.0.0.1:5173`），按 `Ctrl+C` 一并停止。

启动后打开 **[http://127.0.0.1:5173](http://127.0.0.1:5173)** 即可使用。Vite 会把 `/api/` 请求代理到 `127.0.0.1:5000`。如需连接已创建的 MySQL 开发库，在运行脚本前于当前终端设置 `DATABASE_URL` 即可。

### 手动启动（连接 MySQL 开发库）

1. **安装后端依赖**（PowerShell，在仓库根目录）：

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.lock
   .\.venv\Scripts\python.exe -m pip install --no-deps --no-build-isolation -e backend
   ```

   > 开发锁文件已固定 `setuptools` 和 `wheel`，安装本项目时无需重新解析运行依赖。

2. **可选：用 Docker 启动临时测试数据库**

   ```powershell
   docker compose -f compose.test.yaml up -d --wait
   ```

   `compose.test.yaml` 使用临时内存存储，仅用于开发和测试；对应连接串见 `backend/.env.example`。

3. **执行迁移并启动 API**

   ```powershell
   $env:CTX_ENV = 'development'
   $env:DATABASE_URL = 'mysql+pymysql://ctx_user:your-password@127.0.0.1:3306/ctx_dev?charset=utf8mb4'
   $env:SECRET_KEY = 'development-only-change-before-deploy'
   Set-Location backend
   ..\.venv\Scripts\python.exe -m flask --app ctx_server:create_app db upgrade
   ..\.venv\Scripts\python.exe -m flask --app ctx_server:create_app run --host 127.0.0.1 --port 5000
   ```

4. **在另一个终端启动前端**

   ```powershell
   Set-Location frontend
   npm ci
   npm run dev
   ```

   打开 [http://127.0.0.1:5173](http://127.0.0.1:5173)，注册账号后即可生成配对码。浏览器只访问 Vite 开发服务器，不直接请求后端端口。

## 管理端使用概览

登录后进入工作台，首次使用按 **「准备课表 → 连接教室 → 发布到教室」** 即可完成闭环：

- **我的课表**：按客户端分区提供「基本信息、科目管理、时间线管理、课表管理、自动化、导入与备份」。时间线支持拖动、缩放、撤销与重做；发布自动化规则时可选择保留、替换或清空；已有临时调课数据在导入、保存和发布时会被保留。
- **我的配置**：采用列表与独立编辑页，按「外观、课程条、全局提醒、桌面倒计时、窗口拦截、插件、自动更新」分区，支持组件预览、拖动排序和课程间距设置。
- **教室设备与共享**：配对向导会等待设备真实完成配对。创建者在教室卡片、详情页或「管理分组」中选择「共享」，填写对方用户名并勾选权限；对方在「收到的邀请」接受后即可使用。单台与分组授权取并集，分组成员变动自动生效。升级已有服务需执行数据库迁移，Qt 客户端无需重新配对。
- **发布与结果**：点击「保存并发布」后选择教室并核对预览，提交后在结果页确认各教室是否生效。
- **插件市场**：支持未登录浏览目录。注册用户在「插件市场 → 我的插件」填写 GitHub 仓库（`owner/name`）后，市场读取最新正式 Release 的首个 `.ctxpkg` 直接上架；发布者或市场管理员（`PLUGIN_MARKET_ADMIN_ID`）可下架、重新上架或删除记录。服务端默认每 5 分钟自动同步校验并在有新正式 Release 时自动上架，下载时流式反代透传包体。

> **客户端兼容提示**　ClassTopLand Next 桌面客户端支持云同步；窗口拦截、自动更新、全局提醒、自动化规则等能力依赖客户端声明对应的格式版本（详见[数据格式](docs/FORMATS.md)）。没有桌面客户端时，也可以直接用下方模拟设备体验完整流程。

完整操作与验收清单见 [管理端使用与易用性验收](docs/USABILITY.md)。

## 使用模拟设备

在网页生成配对码后，于仓库根目录执行：

```powershell
# 首次配对并执行一次同步
.\.venv\Scripts\python.exe -m ctx_server.simulator --server http://127.0.0.1:5000 --state-dir .device-state/classroom-1 --pair ABCDEFGH2345 --once

# 持续轮询同步
.\.venv\Scripts\python.exe -m ctx_server.simulator --server http://127.0.0.1:5000 --state-dir .device-state/classroom-1
```

在网页导入或新建 `examples/profiles/minimal.json` 对应的课表档案、保存展示配置并发布，模拟设备会下载、校验、保存并发送回执。

> 状态目录保存设备凭证和最后应用内容，请勿删除；**同一状态目录不能同时运行两个模拟进程**。

常用故障与更新模拟参数：

| 参数 | 作用 |
| --- | --- |
| `--block-local-edit` | 模拟本地有未保存编辑，上报 `blocked/local_edit` |
| `--fail-save` | 模拟磁盘写入失败，上报 `failed` |
| `--drop-receipt` | 暂存待发送回执而不上传，下次正常启动时优先补发 |
| `--repeat-receipt` | 重复发送回执，用于验证服务端幂等去重 |
| `--offline` | 模拟设备离线，保留本地最后应用内容 |
| `--simulate-updates` | 开启远程应用更新模拟（初始 Build 1，默认可更新到 Build 2） |
| `--available-build <N>` | 指定模拟的目标 Build 编号（配合 `--simulate-updates`） |
| `--fail-update` | 模拟远程更新安装失败 |

去掉故障参数后重新运行即可验证恢复。更多协议细节见 [设备协议与 Qt 接入](docs/DEVICE_PROTOCOL.md)。

## 测试与构建

```powershell
# 后端快速测试（MySQL 专项会自动跳过）
.\.venv\Scripts\python.exe -m pytest backend/tests -q

# 后端真实数据库测试（仅限名称含 test 的隔离库，会清空业务表）
$env:TEST_DATABASE_URL = 'mysql+pymysql://ctx_test:ctx-test-password@127.0.0.1:33306/ctx_test?charset=utf8mb4'
$env:TEST_MIGRATION_DATABASE_URL = 'mysql+pymysql://ctx_test:ctx-test-password@127.0.0.1:33306/ctx_migration_test?charset=utf8mb4'
.\.venv\Scripts\python.exe -m pytest backend/tests -q

# 前端单元测试与生产构建
Set-Location frontend
npm test
npm run build

# Playwright 端到端测试（独立使用 5001 / 5174 端口）
npx playwright install chromium
$env:E2E_DATABASE_URL = 'mysql+pymysql://ctx_test:ctx-test-password@127.0.0.1:33306/ctx_e2e_test?charset=utf8mb4'
npm run test:e2e
```

未设置 `E2E_DATABASE_URL` 时，端到端测试使用隔离的 SQLite 文件。验证码用例由测试进程直接写入数据库准备数据，生产 HTTP 接口不存在固定验证码或测试后门。

## 更新接口契约

修改后端请求／响应模型后，按顺序重新生成契约与前端类型并一并提交：

```powershell
# 1. 在 backend/ 导出 OpenAPI 与 JSON Schema
Set-Location backend
..\.venv\Scripts\python.exe -m flask --app ctx_server:create_app export-contracts --output ../contracts

# 2. 在 frontend/ 重新生成 src/wire.ts
Set-Location ../frontend
npm run contracts
```

## 目录结构

```text
CTX-Server/
├── backend/
│   ├── ctx_server/          # Flask API、模型、业务服务、校验、插件市场、模拟设备
│   ├── migrations/          # Alembic 数据库迁移
│   └── tests/               # 后端单元测试与 MySQL 专项测试
├── frontend/
│   ├── src/                 # Vue 3 + TypeScript 管理端（wire.ts 为生成文件）
│   └── tests/               # Playwright 浏览器端到端测试
├── contracts/               # OpenAPI 与 JSON Schema（运行时亦可访问 /api/v1/openapi.json）
├── deploy/                  # Nginx 示例配置与测试库初始化 SQL
├── docs/                    # 协议、格式、部署、API 与验收文档
├── examples/                # 最小课表档案与默认展示配置示例
├── scripts/dev.py           # 本地前后端联动启动脚本
├── compose*.yaml            # Docker Compose 生产、共享网络与测试数据库配置
├── dev.cmd / dev.sh         # Windows / Linux 一键启动入口
└── .env.example             # 生产环境变量模板
```

## 文档索引

| 文档 | 适合何时阅读 |
| --- | --- |
| [管理端使用与易用性验收](docs/USABILITY.md) | 了解各页面入口、日常操作流程、设备共享步骤和真人验收清单 |
| [部署、迁移与恢复](docs/DEPLOYMENT.md) | 生产部署、环境变量配置、Nginx 配置、插件市场运维、备份恢复与故障排查 |
| [API 与业务规则](docs/API.md) | 对接 HTTP 接口、了解认证/CSRF/限流、事务锁顺序、共享权限和发布幂等规则 |
| [设备协议与 Qt 接入](docs/DEVICE_PROTOCOL.md) | 接入桌面客户端、排查设备配对/同步/回执、远程运维、更新和截屏问题 |
| [数据格式](docs/FORMATS.md) | 核对原生档案、展示配置各版本（v1/v2/v4/v5/v6）字段边界、默认值与摘要规则 |
| [实现结构与验收记录](docs/IMPLEMENTATION.md) | 了解架构取舍、阶段交付情况以及各里程碑的历史验证记录 |
| [OpenAPI 定义](contracts/openapi.json) | 查看完整接口请求与响应结构（运行时也可访问 `/api/v1/openapi.json`） |
