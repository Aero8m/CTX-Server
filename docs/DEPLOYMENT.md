# 部署、迁移与恢复

## 生产拓扑

- **Nginx**：负责 HTTPS 终结、前端静态文件托管和 `/api/` 反向代理。
- **Compose API 服务**：运行 Flask + Gunicorn（非 root 用户、只读文件系统、受限 `/tmp`、默认 2 个 worker）。
- **MySQL**：保存所有业务数据、会话、凭证摘要、不可变发布快照和回执；API 容器本身**不需要持久化数据卷**。

环境要求：

- MySQL `8.0+`（InnoDB、`utf8mb4`；集成测试基线为 `8.4`）
- Docker Compose `2.24.4+`（需支持 `!reset` 语法）

## 首次安装

1. **创建独立数据库与账号**（API 启动时会用 `DATABASE_URL` 账号自动执行迁移，需读写、建表、索引与结构修改权限）：

   ```sql
   CREATE DATABASE ctx CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;
   CREATE USER 'ctx_user'@'适当的来源地址' IDENTIFIED BY '独立的随机密码';
   GRANT ALL PRIVILEGES ON ctx.* TO 'ctx_user'@'适当的来源地址';
   ```

2. **配置环境变量**：复制根目录 [`.env.example`](../.env.example) 为 `.env`，填入真实数据库 URL、域名与稳定随机密钥：

   ```sh
   python -c "import secrets; print(secrets.token_urlsafe(48))"
   ```

   - 用户名、密码中若含 URL 特殊字符，需做百分号编码。
   - 必须设置 `CTX_ENV=production`、`PUBLIC_URL=https://实际域名`、`TRUSTED_HOSTS=实际域名`、`PROXY_HOPS=1`。缺少必填项、沿用示例密钥或使用 SQLite 时，应用会拒绝启动。

3. **构建并启动后端**：

   ```sh
   docker compose up -d --build api
   docker compose ps
   docker compose logs --tail 100 api
   ```

   容器启动流程为：检查数据库连接 → 执行 `db upgrade` → 启动 Gunicorn。迁移失败时容器会直接退出，可通过日志定位。如需手动迁移：

   ```sh
   docker compose run --rm api flask --app ctx_server:create_app db upgrade
   ```

4. **构建并部署前端静态文件**：在 `frontend` 目录执行 `npm ci && npm run build`，将 `frontend/dist` 内容复制到 Nginx 静态根目录；也可用固定 Node 镜像导出：

   ```sh
   docker build -f frontend/Dockerfile --target export --output type=local,dest=dist/frontend .
   ```

5. **配置 Nginx**：将 [`deploy/nginx.conf.example`](../deploy/nginx.conf.example) 中的域名、证书路径、静态目录和上游地址替换为真实值；执行 `nginx -t` 通过后重载 Nginx。随后访问 HTTPS 站点完成注册并用模拟设备验证一次发布。

## 两种网络接入方式

| 场景 | Compose 命令 | API 绑定／上游地址 | 说明 |
| --- | --- | --- | --- |
| Nginx 与 MySQL 在宿主机 | `docker compose up -d --build api` | 绑定 `127.0.0.1:8000` | 容器经 `host.docker.internal` 连接宿主机 MySQL；MySQL 须监听容器可访问的地址（如 Docker 网桥），仅监听 `127.0.0.1` 不可达 |
| Nginx 与 MySQL 在 Docker | `docker compose -f compose.yaml -f compose.network.yaml up -d --build api` | 取消宿主机端口，上游用 `http://ctx-api:8000` | 在 `.env` 设置共享网络 `CTX_SHARED_NETWORK`，数据库 URL 使用 MySQL 服务名；后续所有运维命令均须保留两个 `-f` |

后端只信任 1 跳代理，Nginx 须覆盖传入的转发头。**严禁将 API 端口直接暴露到公网。**

## 环境变量速查

| 变量 | 默认值／要求 |
| --- | --- |
| `CTX_ENV` | 本地 `development`；生产必须 `production` |
| `DATABASE_URL` | 生产 `mysql+pymysql://...`（独立库名） |
| `SECRET_KEY` | 生产至少 32 字符，须固定保存并与数据库一同备份 |
| `PUBLIC_URL` | 生产必须为 `https://...` 公开地址 |
| `TRUSTED_HOSTS` | 允许的主机名，逗号分隔，不含协议 |
| `PROXY_HOPS` | 本地 `0`；生产单层 Nginx 为 `1` |
| `WEB_WORKERS` | `2`（每 worker 2 线程） |
| `DB_POOL_SIZE` | 每 worker `5`（额外允许 `2` 个连接） |
| `API_BIND` / `API_PORT` | 宿主机模式默认 `127.0.0.1:8000` |
| `CTX_ENV_FILE` | Compose 环境文件路径，默认 `.env` |
| `CTX_SHARED_NETWORK` | Docker 同网络模式下的既有网络名 |
| `PLUGIN_MARKET_ADMIN_ID` | 可选；32 位十六进制 CTX 账号 ID，可在「账号设置」复制，拥有市场全局管理权限 |
| `PLUGIN_MARKET_REPOSITORIES` | 可选；允许投稿的私有 GitHub 仓库列表（`owner/name`，逗号分隔） |
| `PLUGIN_MARKET_SYNC_INTERVAL` | 可选；插件市场后台自动同步间隔（秒），默认 `300`，设为 `0` 关闭 |
| `PLUGIN_MARKET_GITHUB_APP_ID` | 可选；GitHub App ID（公开仓库提高限额，私有仓库必需） |
| `PLUGIN_MARKET_GITHUB_INSTALLATION_ID` | 可选；GitHub App Installation ID |
| `PLUGIN_MARKET_GITHUB_KEY_FILE` | 可选；挂载到容器内的只读 GitHub App PEM 私钥路径 |

> **注意**：`SECRET_KEY` 参与会话标识、设备凭证、配对码和验证码的摘要计算。更换密钥会使既有会话、设备凭证和配对码全部失效；恢复数据库备份时必须配套使用当时的 `SECRET_KEY`。

## 账号运维与定期清理

```sh
docker compose run --rm api flask --app ctx_server:create_app accounts create teacher
docker compose run --rm api flask --app ctx_server:create_app accounts reset-password teacher
docker compose run --rm api flask --app ctx_server:create_app accounts disable teacher
docker compose run --rm api flask --app ctx_server:create_app accounts enable teacher
docker compose run --rm api flask --app ctx_server:create_app cleanup
```

- 密码通过隐藏输入读取，不出现在命令行参数或日志中。
- 重置密码会撤销该账号全部浏览器会话；停用账号会同时禁止浏览器和设备认证。
- 建议将 `cleanup` 加入定时任务每日执行，清理过期临时记录（**不会**删除发布版本或回执历史）。

## 插件市场

- **发布与来源**：维护者在 GitHub 发布正式 Release 并附上 `.ctxpkg` 安装包。所有公开仓库均可直接投稿上架；私有仓库需加入 `PLUGIN_MARKET_REPOSITORIES` 并配置具备 `Contents: Read-only` 权限且已安装到目标仓库的 GitHub App（详见 [GitHub API 请求额度](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)）。
- **管理操作**：登录用户在「插件市场 → 我的插件」填写 `owner/name` 即可上架最新正式 Release 的首个 `.ctxpkg`，并可管理自己发布的版本。配置 `PLUGIN_MARKET_ADMIN_ID` 后，该账号可在「插件市场 → 插件管理」下架、重新上架或删除任意投稿。
- **后台自动同步**：服务内置周期同步（默认每 `PLUGIN_MARKET_SYNC_INTERVAL=300` 秒，设为 `0` 可关闭），无需额外宿主机定时任务。同步时会下架已失效、附件被替换或不再可访问的版本（GitHub 暂时故障或限流时保留现有目录），并自动发现和上架新正式 Release（不会重新上架已被手动下架的版本）。
- **包体处理**：投稿或重新上架时会一次性拉取校验包体清单与摘要（上限 `32 MiB`）；下载时实时向 GitHub 流式反代透传并校验字节数与 SHA-256，数据库不缓存 `.ctxpkg` 二进制包体。

## 更新与回退

### 常规更新

1. 记录当前 Git 版本、后端镜像 ID 和前端静态文件版本，备份数据库与 `.env`。
2. 暂停写入入口，执行 `docker compose up -d --build api`，由新容器启动时自动迁移数据库。
3. 查看 API 日志确认迁移成功，健康检查通过后切换完整的前端构建目录。
4. 通过真实 HTTPS 地址验证登录、设备列表和模拟同步，再恢复入口。

> `pool_pre_ping` 会在取用连接时检测失效连接并有限重试；执行中事务断线会直接报错，不会自动重放可能已提交的写请求（客户端按幂等键或原回执重试）。

### 自动化功能升级顺序

先部署服务端 → 再更新试点 Qt 客户端 → 最后发布管理端静态文件。该功能复用既有版本、授权和运维表，无需额外音频存储或迁移。上线后检查旧设备是否在新格式预览中被正确排除，并用普通提醒验证新设备同步、单台执行与回执。

### 回退注意事项

- 应用回退优先切回兼容当前库结构的旧镜像。
- 数据库回退必须先在隔离库验证；**初始迁移的 `downgrade base` 会删除所有业务表，严禁用于保留数据的生产回滚**。
- 回退自动化功能时：先停止新格式发布、恢复兼容历史版本并确认设备回执，然后先回退管理端和客户端，最后再回退服务端（旧服务端无法识别新增运维字段）。

## 数据库备份与恢复

建议用独立、受限权限的 MySQL 客户端配置文件存放凭证，避免在命令行中明文传递密码：

```ini
[client]
host=数据库地址
user=备份账号
password=备份密码
default-character-set=utf8mb4
```

备份业务库（同时单独安全保存 `.env`）：

```sh
mysqldump --defaults-extra-file=/root/.ctx-db.cnf --single-transaction --no-tablespaces --hex-blob --set-gtid-purged=OFF --result-file=/backup/ctx.sql ctx
```

先恢复到空的隔离库，核对 `alembic_version`、账号、资源、发布和已应用状态后再决定是否切换：

```sh
mysql --defaults-extra-file=/root/.ctx-restore.cnf ctx_restore < /backup/ctx.sql
```

> **Windows 提示**：请使用 `mysqldump --result-file=...`，避免旧版 PowerShell 重定向破坏 SQL 文件编码；恢复时可在 MySQL 客户端中用 `source` 命令执行。

## 常见问题排查

### 子页面刷新返回 404

前端采用 Vue Router 的 HTML5 History 模式。站内点击由浏览器处理，但直接刷新 `/devices`、`/profiles`、`/guide` 等路径时，请求会打到 Nginx；因不存在同名静态文件，需回退到 `index.html`。

在实际提供 HTTPS 服务的 `server` 块中确认并修改现有 `location /`（**不要重复添加第二个 `location /`**）：

```nginx
root /var/www/ctx/current;
index index.html;

location / {
    try_files $uri $uri/ /index.html;
    expires -1;
}
```

`/api/` 保持反代到后端，`/assets/` 保持读取真实文件；不要把所有 404 都重定向到 `index.html`。使用宝塔等面板时，请确认配置生效于 HTTPS 站点本身而非 HTTP 跳转站点。修改后执行验证（无需重新构建前端）：

```sh
sudo nginx -t && sudo systemctl reload nginx

curl -I https://实际域名/profiles
curl -I https://实际域名/guide
curl -fsS https://实际域名/api/v1/health/ready
```

前两条应返回 `200` 及 HTML 内容类型，第三条应返回 JSON。更多参考见 [Vue Router 部署说明](https://router.vuejs.org/guide/essentials/history-mode.html)。

### 健康检查与日志定位

- `/api/v1/health/live`：进程存活。
- `/api/v1/health/ready`：数据库可达且核心业务表存在。
- 生产健康检查须经由 HTTPS，或在受信内网携带正确 `Host` 与 `X-Forwarded-Proto: https`（Compose 已内置）。
- API 日志包含请求 ID、路由、状态与耗时，不记录请求体、Cookie、密码或设备凭证。排查时可通过响应头 `X-Request-ID` 关联日志。
- 设备「在线」与「已应用」相互独立，排查时请分别确认。
