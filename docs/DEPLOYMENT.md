# 部署、迁移与恢复

## 生产拓扑

现有 Nginx 负责 HTTPS、前端静态文件和 `/api/` 代理；Compose 运行 Flask + Gunicorn，连接现有 MySQL。服务端业务数据、会话、设备凭证摘要、内容快照和回执均在 MySQL；API 容器无需数据卷。

生产要求 MySQL 8.0+、InnoDB、utf8mb4，以及支持 `!reset` 的 Docker Compose 2.24.4+。集成测试基线为 MySQL 8.4。容器使用非 root 用户、只读文件系统、受限临时目录和两个 Gunicorn worker。

## 首次安装

1. 在现有数据库创建独立库及账号。API 容器启动时会用 `DATABASE_URL` 中的账号迁移数据库，该账号需要业务库的读写、建表、索引和结构修改权限。

```sql
CREATE DATABASE ctx CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;
CREATE USER 'ctx_user'@'适当的来源地址' IDENTIFIED BY '独立的随机密码';
GRANT ALL PRIVILEGES ON ctx.* TO 'ctx_user'@'适当的来源地址';
```

2. 复制根目录 `.env.example` 为 `.env`，设置真实数据库 URL、域名和稳定密钥。可以用 `python -c "import secrets; print(secrets.token_urlsafe(48))"` 生成密钥。数据库用户名、密码中的 URL 特殊字符需要百分号编码。
3. 设置 `CTX_ENV=production`、`PUBLIC_URL=https://实际域名`、`TRUSTED_HOSTS=实际域名` 和 `PROXY_HOPS=1`。缺少关键参数、使用示例密钥或使用 SQLite 时应用拒绝启动。
4. 构建并启动后端：

```sh
docker compose up -d --build api
docker compose ps
docker compose logs --tail 100 api
```

API 容器先检查数据库连接，再执行 `db upgrade`。迁移成功后才会启动 Gunicorn。迁移失败时容器退出，原因可在 API 日志中查看。手动执行 `docker compose run --rm api flask --app ctx_server:create_app db upgrade` 也可以单独迁移。

5. 构建管理端：在 `frontend` 中执行 `npm ci`、`npm run build`，将 `frontend/dist` 的内容放入 Nginx 静态目录。也可在仓库根目录使用固定 Node 镜像导出：

```sh
docker build -f frontend/Dockerfile --target export --output type=local,dest=dist/frontend .
```

6. 将 `deploy/nginx.conf.example` 中域名、证书路径、静态目录及上游地址替换为真实值；运行现有环境的 `nginx -t`，通过后重载 Nginx。进入 HTTPS 页面注册，并使用模拟设备完成一次发布。

## 两种网络接入方式

### Nginx 和 MySQL 位于宿主机

使用默认 `compose.yaml`。API 只发布在 `127.0.0.1:8000`；Nginx 代理到该地址。容器通过 `host.docker.internal` 连接宿主机 MySQL。

MySQL 需要监听容器能够访问的宿主机地址，例如 Docker 网桥地址，并允许对应来源连接。宿主机的 `127.0.0.1` 仅属于宿主机，容器不能通过 `host.docker.internal` 访问仅监听回环地址的 MySQL。

### Nginx 和 MySQL 位于 Docker

将三个服务接入同一个受信网络；在 `.env` 设置现有网络名 `CTX_SHARED_NETWORK`，数据库 URL 使用现有 MySQL 服务名：

```sh
docker compose -f compose.yaml -f compose.network.yaml up -d --build api
```

该覆盖配置取消宿主机端口发布，Nginx 上游改为 `http://ctx-api:8000`。所有后续运行、迁移和运维命令都要保留相同的两个 `-f` 参数。

后端信任一个代理跳数，Nginx 配置覆盖传入的转发头。生产 API 只能由可信 Nginx 和运维健康检查访问；不得把 API 端口直接暴露公网。

## 常用配置

| 变量 | 默认值或要求 |
|---|---|
| `CTX_ENV` | 本地 `development`；生产必须 `production` |
| `DATABASE_URL` | 生产 `mysql+pymysql://...`，包含独立库名 |
| `SECRET_KEY` | 生产至少 32 字符，固定保存并备份 |
| `PUBLIC_URL` | 生产 HTTPS 公开地址 |
| `TRUSTED_HOSTS` | 允许的主机名，逗号分隔，不含协议 |
| `PROXY_HOPS` | 本地 0；生产单层 Nginx 为 1 |
| `WEB_WORKERS` | 2，每 worker 两个线程 |
| `DB_POOL_SIZE` | 每 worker 5，允许额外 2 个连接 |
| `API_BIND` / `API_PORT` | 宿主机模式默认 `127.0.0.1:8000` |
| `CTX_ENV_FILE` | Compose 服务环境文件，默认 `.env` |

会话标识、设备凭证、配对码和验证码使用 `SECRET_KEY` 参与摘要。更换密钥会使旧会话、设备凭证和配对码失效，需要重新登录与配对；恢复时必须使用与数据库备份匹配的密钥。

## 账号与定期清理

```sh
docker compose run --rm api flask --app ctx_server:create_app accounts create teacher
docker compose run --rm api flask --app ctx_server:create_app accounts reset-password teacher
docker compose run --rm api flask --app ctx_server:create_app accounts disable teacher
docker compose run --rm api flask --app ctx_server:create_app accounts enable teacher
docker compose run --rm api flask --app ctx_server:create_app cleanup
```

密码通过隐藏输入读取。重置密码撤销全部浏览器会话；停用账号同时禁止设备认证。可将 `cleanup` 加入现有运维调度，每日清理过期临时记录；发布版本和回执历史不会被清理。

## 插件市场

插件维护者在各自的 GitHub 仓库发布 Release，并附上通过 ClassTopLand Next 插件中心导出的 `.ctxpkg`。所有公开 GitHub 仓库都可直接发布到插件市场，无需人工审核。需要接收私有仓库时，可在 `PLUGIN_MARKET_REPOSITORIES` 中填写对应的 `owner/name`，多个仓库用逗号分隔。

公开仓库可匿名读取。可配置 GitHub App 提高 Release 元数据同步的请求额度。读取私有仓库时，GitHub App 需要 `Contents: Read-only` 权限，并安装到允许发布的私有仓库。设置 `PLUGIN_MARKET_GITHUB_APP_ID`、`PLUGIN_MARKET_GITHUB_INSTALLATION_ID` 和 `PLUGIN_MARKET_GITHUB_KEY_FILE`，将 PEM 只读挂载到最后一项指定的容器路径。[GitHub API 请求额度](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)

用户登录 CTX 网页，在「插件市场 → 我的插件」填写 `owner/name` 即可立即上架。服务选择 GitHub 最新正式 Release 中第一个 `.ctxpkg` 附件。上架版本展示 Release 标签，作者展示 GitHub 仓库所有者。发布者也可在同一页面直接下架、重新上架或删除自己发布的版本记录。

可在环境变量中设置 `PLUGIN_MARKET_ADMIN_ID`（32 位十六进制 CTX 账号 ID，可在网页「账号设置」页面复制）。该账号在「插件市场 → 插件管理」页面可以查看全部用户投稿的插件，并直接执行下架、重新上架或删除操作。

插件更新有两种方式：维护者发布带新标签的正式 Release 后，服务端内置的周期同步会自动发现并上架新版本；如需立即生效，也可在网页再次提交一次仓库。用户在 Qt 插件中心选择新版并确认替换。

服务端在运行期间会通过内置后台调度自动同步校验已上架版本（默认间隔 `PLUGIN_MARKET_SYNC_INTERVAL=300` 秒，设为 `0` 可关闭），无需额外配置宿主机定时命令：一方面检查已上架版本，当源 GitHub Release 被删除、附件被替换或仓库不再可访问时自动下架（GitHub 暂时不可用或限流时保留现有目录，待后续同步恢复）；另一方面对存在已上架版本的仓库自动检测最新正式 Release 并上架新版本（不会重新上架已手动下架的版本）。

下载插件时，服务端实时向 GitHub Release 附件发起流式反代透传并校验字节数与 SHA-256 摘要，不在数据库保存 `.ctxpkg` 二进制包体。投稿或重新上架时仍会一次性拉取并校验包体清单与摘要（插件包上限 32 MiB），之后仅保留元数据。

## 更新与回退

1. 记录当前 Git 版本、后端镜像 ID 和前端静态文件版本，备份数据库与 `.env`。
2. 暂停写入入口，运行 `docker compose up -d --build api`，由新容器在启动时迁移数据库。
3. 检查 API 日志确认迁移成功，待健康检查通过后切换完整的前端构建目录。
4. 通过真实 HTTPS 地址检查登录、设备列表和模拟同步，再恢复入口。

`pool_pre_ping` 会在连接取用时检查失效连接；连接检查有限重试。执行中的事务断线返回错误，不自动重放可能已经提交的写请求。客户端按幂等键或原回执重试。

应用回退优先使用兼容数据库结构的旧镜像。数据库回退要先在隔离环境验证；本项目初始迁移的 `downgrade base` 会删除所有业务表，不能用于保留数据的生产回滚。

## 数据库备份与恢复

使用独立、受限权限的 MySQL 客户端配置文件保存连接信息，避免把生产密码放在命令参数中。Linux 示例：

```ini
[client]
host=数据库地址
user=备份账号
password=备份密码
default-character-set=utf8mb4
```

备份业务库并单独安全保存 `.env`：

```sh
mysqldump --defaults-extra-file=/root/.ctx-db.cnf --single-transaction --no-tablespaces --hex-blob --set-gtid-purged=OFF --result-file=/backup/ctx.sql ctx
```

先向空的隔离库恢复，核对 `alembic_version`、账号、资源、发布和已应用状态，再决定生产切换：

```sh
mysql --defaults-extra-file=/root/.ctx-restore.cnf ctx_restore < /backup/ctx.sql
```

Windows 使用 `mysqldump --result-file=...`，避免旧 PowerShell 文本重定向改变 SQL 编码。恢复可通过 MySQL 客户端的 `source` 命令执行 SQL 文件。

## 子页面刷新返回 404

前端使用 Vue Router 的 HTML5 history 模式。站内点击导航由浏览器处理，但刷新 `/devices`、`/profiles`、`/guide` 等路径时，请求首先到达 Nginx。静态目录不存在同名文件，需要返回 `index.html`，再由前端匹配路由。

在实际提供 HTTPS 服务的站点 `server` 中，确认根目录直接包含构建后的 `index.html`，并修改已有的 `location /`：

```nginx
root /var/www/ctx/current;
index index.html;

location / {
    try_files $uri $uri/ /index.html;
    expires -1;
}
```

不要重复添加第二个 `location /`。`/api/` 继续使用仓库示例中的后端代理，`/assets/` 继续检查真实静态文件；不要将所有 404 统一改成 `index.html`，否则 API 错误也可能变成 HTML。

如果使用宝塔等面板，将 `try_files $uri $uri/ /index.html;` 配置到该站点的 Nginx 配置或适用的伪静态规则中，并检查是否已有冲突的 `location /`。该配置应在 HTTPS 站点生效，仅修改 HTTP 跳转站点不起作用。

```sh
sudo nginx -t
# 上一条成功后再重载
sudo systemctl reload nginx

curl -I https://实际域名/profiles
curl -I https://实际域名/guide
curl -fsS https://实际域名/api/v1/health/ready
```

前两项应返回 200 和 HTML 类型，健康检查应返回 JSON。仓库的 `deploy/nginx.conf.example` 已包含回退规则；如果仍返回 404，检查服务器实际加载的站点、`root` 路径和外层代理配置。此修复不需要重新构建前端。参见 [Vue Router 官方部署说明](https://router.vuejs.org/guide/essentials/history-mode.html)。

## 健康检查与故障定位

- `/api/v1/health/live`：进程能够处理请求。
- `/api/v1/health/ready`：数据库可访问，基础业务表存在。
- 生产健康检查必须经过 HTTPS，或在受信内网携带正确 Host 和 `X-Forwarded-Proto: https`；Compose 已配置内网检查。
- API 日志包含请求 ID、路由、状态和耗时，不输出请求体、Cookie、密码或设备凭证。
- 查询故障时关联响应的 `X-Request-ID` 与日志。设备“在线”和“已应用”相互独立，应分别检查。

当前机器 Docker Desktop 启动失败，因此镜像构建及 Compose 运行验收尚未通过；已完成的实际检查记录见 `IMPLEMENTATION.md`。独立 MySQL 验证不代表 Docker 部署已经通过。

## 自动化升级与回退

先部署服务端，再更新试点 Qt 客户端，最后发布管理端静态文件。复用现有版本、授权和运维表，未新增音频存储或数据库迁移。检查旧设备是否在新格式预览中被排除，用普通提醒验证新设备同步、单台执行和回执。共享成员按需授予高风险发布和执行权限。

需要回退时先停止新格式发布，恢复兼容的历史档案与展示配置，确认设备回执。保留发布记录，先回退管理端和客户端，最后回退服务端。旧服务端无法识别新增运维字段。
