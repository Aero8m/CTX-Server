# CTX-Server

ClassTopLand Next 的账号、设备、课表与展示配置管理服务。提供 Flask API、Vue 管理端、不可变发布历史和可持久化的模拟设备。

首版支持用户名密码注册、图形验证码、设备配对和分组、原生 JSON 档案导入、网页课表档案新建与编辑、课程条／外观／桌面倒计时／窗口规则／插件启用偏好配置、发布预览、双通道应用回执和回滚。课表草稿和发布正文按账号隔离。设备离线时保留最后成功应用的内容。

**设备共享**　创建者在「教室设备」的教室卡片或「管理分组」中选择「共享」，填写对方用户名并勾选权限。对方在「收到的邀请」接受后即可使用。单台和分组授权取并集，分组成员变动自动生效。升级已有服务需要执行下方数据库迁移，Qt 客户端无需重新配对。详见[共享操作说明](docs/USABILITY.md#设备共享)。

## 本地启动

需要 Python 3.13+、Node.js 24 和 npm。在仓库根目录执行对应命令。

- Windows：`.\dev.cmd`，也可以在资源管理器中双击 `dev.cmd`。
- Linux：`bash dev.sh`。

脚本会在缺少依赖时安装，默认使用 Flask 实例目录下的 `ctx-development.db`（SQLite）。执行数据库迁移后，在同一终端启动 Flask 和 Vite，按 Ctrl+C 停止两者。打开 [本地管理端](http://127.0.0.1:5173) 即可使用。Vite 将 `/api/` 代理到 `127.0.0.1:5000`。如需使用已创建的 MySQL 开发库，在运行脚本前设置当前终端的 `DATABASE_URL`。

### 手动启动

MySQL 验收需要 MySQL 8.0+。下面是手动连接 MySQL 开发库的 PowerShell 命令。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.lock
.\.venv\Scripts\python.exe -m pip install --no-deps --no-build-isolation -e backend
```

开发锁文件同时固定 setuptools 和 wheel，安装本项目时不需要重新解析运行依赖。

配置一个已创建的开发数据库，然后执行迁移并启动 API：

```powershell
$env:CTX_ENV = 'development'
$env:DATABASE_URL = 'mysql+pymysql://ctx_user:your-password@127.0.0.1:3306/ctx_dev?charset=utf8mb4'
$env:SECRET_KEY = 'development-only-change-before-deploy'
Set-Location backend
..\.venv\Scripts\python.exe -m flask --app ctx_server:create_app db upgrade
..\.venv\Scripts\python.exe -m flask --app ctx_server:create_app run --host 127.0.0.1 --port 5000
```

在另一个终端启动前端：

```powershell
Set-Location frontend
npm ci
npm run dev
```

打开 [本地管理端](http://127.0.0.1:5173)，注册账号，生成配对码。Vite 将 `/api/` 代理到 `127.0.0.1:5000`，浏览器不直接连接后端端口。

已有 Docker 引擎时，可先启动一次性的测试数据库：

```powershell
docker compose -f compose.test.yaml up -d --wait
```

对应数据库地址见 `backend/.env.example`。`compose.test.yaml` 使用临时内存存储，仅用于开发和测试。

## 管理端使用

登录后进入工作台，按「准备课表 → 连接教室 → 发布到教室」完成首次使用。档案编辑按客户端分为「基本信息、科目管理、时间线管理、课表管理」，使用表格与弹窗编辑，时间线支持拖动、缩放、撤销和重做。自动化分区支持提醒、触发器、分支与循环，发布时可保留、替换或清空规则，已有临时调课数据在导入、保存与发布时保留。“我的配置”采用列表与独立编辑页，按客户端分为「外观、课程条、桌面倒计时、窗口拦截、插件」，支持组件预览、拖动排序和课程间距设置。编辑区沿用网页版风格，通过顶部横向标签切换分区，内容直接铺在页面中。点击「保存并发布」后，选择教室、核对可读预览，再到结果页确认是否生效。「我的配置」和「使用帮助」为独立导航入口，账号设置从头像入口进入。

配对向导会等待设备真实完成配对。ClassTopLand Next 桌面客户端支持云同步；窗口拦截与插件偏好需要支持配置格式 v2 的版本，也可以使用下方模拟设备验证发布流程。操作说明、兼容入口和真人验收清单见 [管理端使用与易用性验收](docs/USABILITY.md)。

## 插件市场

仓库维护者通过 GitHub Release 发布 `.ctxpkg`。注册用户在「插件市场 → 我的插件」填写仓库，市场会读取最新正式 Release 的首个插件包并直接上架，发布者（或通过 `PLUGIN_MARKET_ADMIN_ID` 指定的市场管理员）可随时下架、重新上架或删除版本记录。服务端内置周期同步（默认每 5 分钟）会自动校验既有版本并在仓库发布新正式 Release 时自动上架新版，下载时流式反代透传插件包，不缓存二进制包体。在网页或 ClassTopLand Next 插件中心均可下载安装。市场目录支持未登录浏览。仓库与管理员配置见 [插件市场部署](docs/DEPLOYMENT.md#插件市场)。

## 模拟一台设备

从网页取得配对码后，在仓库根目录执行：

```powershell
.\.venv\Scripts\python.exe -m ctx_server.simulator --server http://127.0.0.1:5000 --state-dir .device-state/classroom-1 --pair ABCDEFGH2345 --once
.\.venv\Scripts\python.exe -m ctx_server.simulator --server http://127.0.0.1:5000 --state-dir .device-state/classroom-1
```

在网页导入或新建 `examples/profiles/minimal.json` 对应的课表档案、保存展示配置并发布，模拟设备会下载、保存并发送回执。状态目录包含设备凭证和最后应用内容，应保留在该设备上；同一目录不能同时运行两个模拟进程。

故障演示使用 `--block-local-edit`、`--fail-save`、`--drop-receipt`、`--repeat-receipt` 或 `--offline`。去掉故障参数并重新运行即可验证恢复。`--drop-receipt` 保留待发送回执，下一次正常启动会先补发。

在模拟设备命令上加 `--simulate-updates`，即可在设备详情或「分组运维」发起远程更新，并通过「我的配置 → 自动更新」发布开关。模拟设备初始运行 Build 1，默认可更新到 Build 2。用 `--available-build` 指定其他目标，用 `--fail-update` 模拟安装失败。现有 Qt 客户端需支持新协议后才能接收这些操作。详见 [设备协议](docs/DEVICE_PROTOCOL.md)。

## 测试和构建

```powershell
# 快速测试；MySQL 专项会明确跳过
.\.venv\Scripts\python.exe -m pytest backend/tests -q

# 真实数据库验证：仅使用名称含 test 的隔离数据库，测试会清空其中的业务表
$env:TEST_DATABASE_URL = 'mysql+pymysql://ctx_test:ctx-test-password@127.0.0.1:33306/ctx_test?charset=utf8mb4'
$env:TEST_MIGRATION_DATABASE_URL = 'mysql+pymysql://ctx_test:ctx-test-password@127.0.0.1:33306/ctx_migration_test?charset=utf8mb4'
.\.venv\Scripts\python.exe -m pytest backend/tests -q

Set-Location frontend
npm test
npm run build
npx playwright install chromium
$env:E2E_DATABASE_URL = 'mysql+pymysql://ctx_test:ctx-test-password@127.0.0.1:33306/ctx_e2e_test?charset=utf8mb4'
npm run test:e2e
```

浏览器测试独立使用 5001／5174 端口；未设置 `E2E_DATABASE_URL` 时使用隔离 SQLite 文件。验证码测试通过测试进程直接准备数据库记录，生产 HTTP 接口不存在固定验证码或测试后门。

## 文档与目录

- [部署、迁移和备份恢复](docs/DEPLOYMENT.md)
- [API 使用与事务规则](docs/API.md)
- [设备协议和 Qt 接入](docs/DEVICE_PROTOCOL.md)
- [原生档案与展示配置](docs/FORMATS.md)
- [管理端使用与易用性验收](docs/USABILITY.md)
- [实现结构与验收记录](docs/IMPLEMENTATION.md)
- [OpenAPI](contracts/openapi.json)，运行时也可读取 `/api/v1/openapi.json`
- `backend/ctx_server/`：认证、模型、业务服务、校验及模拟设备。
- `frontend/`：中文管理界面；`frontend/src/wire.ts` 由后端契约生成。

更新协议后，在 `backend` 目录运行 `python -m flask --app ctx_server:create_app export-contracts --output ../contracts`，再在 `frontend` 执行 `npm run contracts` 并提交生成结果。

桌面端浏览市场需要支持该入口的 ClassTopLand Next 版本。已下载的插件包也可从客户端的插件中心手动安装。
