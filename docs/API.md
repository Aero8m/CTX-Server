# API 与业务规则

所有接口均以 `/api/v1` 为前缀。完整请求与响应结构见 [`contracts/openapi.json`](../contracts/openapi.json)，运行时也可访问 `/api/v1/openapi.json` 获取相同定义。

## 响应格式与状态码

- **普通成功响应**：`{ "data": ... }`
- **内容下载**：版本及草稿正文直接返回 UTF-8 JSON 字节
- **插件包下载**：直接流式返回 `application/octet-stream` 原始字节
- **错误响应**：

```json
{
  "error": {
    "code": "revision_conflict",
    "message": "草稿已被修改，请重新载入后合并",
    "details": { "current_revision": 2 },
    "request_id": "请求追踪标识"
  }
}
```

常见状态码：

| 状态码 | 含义 |
| --- | --- |
| `401` | 未认证或凭证已撤销 |
| `403` | CSRF 校验失败 |
| `404` | 对象不存在，或当前账号无权访问 |
| `409` | 修订冲突、幂等键冲突或发布预览已失效 |
| `413` | 请求体超过 2 MiB |
| `422` | 内容校验失败 |
| `429` | 触发限流（响应头含 `Retry-After`） |
| `503` | 数据库暂时不可用 |

## 接口速览

| 模块 | 主要路由 | 认证方式 |
| --- | --- | --- |
| 健康检查 | `GET /health/live`、`GET /health/ready` | 无 |
| 账号与外观 | `GET /auth/csrf`、`/auth/captcha`、`/auth/me`；`POST /auth/register`、`/auth/login`、`/auth/logout`、`/auth/password`、`/auth/appearance` | 浏览器会话（写操作需 CSRF） |
| 设备与分组 | `GET/POST /groups`、`PATCH/DELETE /groups/{id}`；`GET /devices`、`GET/PATCH /devices/{id}`、`POST /devices/{id}/revoke`、`POST /devices/{id}/pairing-code` | 浏览器会话 |
| 配对码 | `GET/POST /pairing-codes`、`POST /pairing-codes/{id}/revoke` | 浏览器会话 |
| 设备共享 | `GET/POST /shares`、`GET/PATCH/DELETE /shares/{id}`、`POST /shares/{id}/accept\|reject\|leave` | 浏览器会话 |
| 资源与草稿 | `GET/POST /resources`、`POST /resources/import`、`/resources/validate`、`GET/PATCH /resources/{id}`、`GET /resources/{id}/content`、`/resources/{id}/preview` | 浏览器会话 |
| 发布与回滚 | `POST /releases/preview`、`GET/POST /releases`、`GET /releases/{id}`、`POST /releases/{id}/rollback/preview`、`POST /releases/{id}/rollback` | 浏览器会话 |
| 版本下载 | `GET /versions/{id}/content` | 浏览器会话或设备 Bearer |
| 远程运维与截屏 | `GET /devices/{id}/operations`、`/operations/{op_id}`、`/calendar`；`POST /devices/{id}/operations/preview`、`/operations`；`POST /devices/{id}/screen`、`GET /screen/{id}/frame`、`POST /screen/{id}/stop` | 浏览器会话 |
| 远程提醒 | `GET/PUT /devices/{id}/reminder-settings`、`POST /reminders/settings/apply`；`GET /reminders/preferences`、`POST /reminders/preview`、`GET/POST /reminders`、`GET /reminders/{id}`、`POST /reminders/{id}/cancel`；`GET/POST /reminders/schedules`、`PATCH/DELETE /reminders/schedules/{id}` | 浏览器会话（复用 `notify` 权限） |
| 设备端协议 | `POST /device/pair`、`/device/sync`、`/device/receipts`、`/device/operations/poll`、`/device/operations/{id}/result`、`/device/operations/{id}/authorize-plugin-install`、`/device/reminders/poll`、`/device/reminders/{id}/result`、`/device/screen/poll`、`/device/screen/{id}/frame`、`/device/screen/{id}/stop` | 配对无认证，其余需设备 Bearer |
| 插件市场 | `GET /plugin-market/catalog`、`/catalog/{plugin_id}`、`/releases/{id}/download\|icon`、`/versions/{version}/download`；`GET/POST /submissions`、`GET /submissions/{id}/icon`、`POST /submissions/{id}/publish\|unlist`、`DELETE /submissions/{id}` | 目录公开，投稿管理需浏览器会话 |
| 契约定义 | `GET /openapi.json` | 无 |

## 认证与会话

### 浏览器会话

1. 调用 `GET /auth/csrf` 建立匿名会话，获取 `csrf_token`。
2. 注册前调用 `GET /auth/captcha`，获取 `id` 和 PNG data URL（3 分钟有效）。
3. 提交 `POST /auth/register`，携带用户名、密码、`captcha_id`、`captcha_answer` 及请求头 `X-CSRF-Token`。
4. 登录调用 `POST /auth/login`（用户名忽略大小写）。同一账号在 15 分钟内累计 **3 次**密码失败后，必须携带图形验证码。
5. 注册或登录成功后会**轮换 Cookie 和 CSRF token**，后续写操作须改用响应返回的新 token。
6. 退出登录立即撤销当前会话；修改密码或命令行重置密码会撤销该账号的**全部**浏览器会话。

同一会话重复调用 `/auth/csrf` 会返回稳定 token，便于多标签页共用。Cookie 仅存随机标识，数据库只存摘要。生产环境启用 `Secure`、`HttpOnly`、`SameSite=Lax`，有效期 7 天。

### 管理端外观

注册／登录返回的 `account` 以及 `GET /auth/me` 均包含 `appearance`。修改管理端外观时，携带 CSRF token 调用 `POST /auth/appearance`：

```json
{ "color": "#1191d3", "mode": "system" }
```

- `color`：六位十六进制 RGB。
- `mode`：`light`、`dark` 或 `system`（跟随系统时各设备自行判断）。
- 成功返回空数据对象 `{}`。

外观偏好仅属于当前管理端账号，与下发给教室设备的展示配置完全独立；未登录时使用上述默认值。

### 设备凭证

设备配对后使用 `Authorization: Bearer <device_secret>`，不依赖 Cookie 或 CSRF。该凭证只能用于同步自身、提交自身回执、轮询自身任务以及下载**曾分配给自己**的发布版本，不能访问管理端接口。

## 设备共享

共享接口需要浏览器登录，写操作校验 CSRF。**共享不改变设备所有者。**

创建邀请：`POST /shares`（`device_id` 与 `group_id` 二选一）：

```json
{
  "username": "teacher_b",
  "device_id": "0123456789abcdef0123456789abcdef",
  "permissions": ["view_details", "notify"]
}
```

- 用户名忽略大小写，只能邀请其他有效账号；每个发起账号每 10 分钟最多尝试 30 次。
- 创建返回 `201` 与 `pending` 记录；同一目标重复邀请同一接收者返回 `409`。
- 查询列表：`GET /shares?direction=received|sent`（默认 `received`），支持 `status=pending|accepted` 和分页。双方均可用 `GET /shares/{id}` 查看详情。
- 接收方操作：`POST /shares/{id}/accept` 接受，`/reject` 拒绝待处理邀请，已接受后用 `/leave` 退出。
- 创建者操作：`PATCH /shares/{id}` 提交完整的 `permissions` 列表，或 `DELETE /shares/{id}` 撤回邀请／取消授权。
- 拒绝、退出和撤销都会移除共享记录，同时保留审计日志。

可见性与权限规则：

- `GET /devices` 与 `GET /groups` 支持 `scope=all|owned|shared`（默认 `all`），返回 `is_owner`、`owner_username`、`permissions`、`share_sources` 和 `share_count`。
- 设备的有效权限为已接受的单台授权与当前分组授权的**并集**。创建者可见去重后的已接受成员数，成员仅见自己的权限来源。
- 已接受成员默认可见设备名称、创建者和在线状态；详情、运行状态、课表、操作记录、回执分别受 `view_details`、`view_telemetry`、`view_calendar`、`view_operations`、`view_receipts` 控制。没有操作记录权限时，只能查询本人仍有操作权限的任务。
- 设备改名需 `rename_device`；分组管理、配对、删除设备和共享管理仅限创建者。
- 运维权限标识与 `operation.action` 一致；调课权限自动包含查看当前课表。截屏需要 `screen` 且仅发起会话可读取图片，权限失效后立即关闭对应截屏并清理图片；尚未下发的任务标记为 `failed`，已领取任务继续处理。完整权限列表见 [`contracts/ShareEdit.schema.json`](../contracts/ShareEdit.schema.json)。
- 发布需要 `publish_profile` 或 `publish_display`（同时发布两者需要两项权限）；包含 `automaticUpdates` 的配置额外需要 `update_app`（版本字段 `requires_update_permission` 标示）；恢复历史发布额外需要 `rollback`。
- 成员只能使用自己账号下的草稿和发布正文。创建者可在设备详情 `publications` 查看最近 50 条分配的发布人、时间、类型、代次和结果。
- 失去访问权后，本人历史版本仍可读取，但发布详情隐藏该设备的实时结果；已提交的分配仍保留，设备凭证可继续下载。删除设备时清理单台共享，删除分组时仅清理该组共享。

## 插件市场

### 公开目录与下载

- `GET /plugin-market/catalog`：公开列出已上架插件，支持 `q`（按名称或插件 ID 搜索）和 `page`／`page_size`。返回最近上架且可下载的 Release 标签（`release_version`）、仓库所有者（`author`）和图标字段（内置图标名 `icon` 或自定义路径 `icon_path`）。
- `GET /plugin-market/catalog/{plugin_id}`：返回插件说明、图标、权限和可用 `releases`。每条 Release 的 `version` 为 GitHub 标签，`package_version` 用于客户端安装校验；`versions` 为旧客户端保留按包内版本下载的列表。
- `GET /plugin-market/catalog/{plugin_id}/releases/{object_id}/icon`：公开返回归一化后的 PNG 图标字节（仅当清单 `icon` 为包内图片路径时可用）。
- `GET /plugin-market/catalog/{plugin_id}/releases/{object_id}/download`：服务端流式反代转发 `.ctxpkg`（实时校验大小与 SHA-256，不在本地落盘）。旧客户端可继续使用 `/plugin-market/catalog/{plugin_id}/versions/{version}/download`。下架或源附件缺失／变更时返回 `404`／`409`。

### 投稿与管理（需登录与 CSRF）

- `POST /plugin-market/submissions`：请求体只需 `repository`（`owner/name`）。服务读取 GitHub 最新正式 Release 的首个 `.ctxpkg` 附件，校验清单（含 `icon`／`sidebarIcon`）、图标与摘要后立即上架。首次发布返回 `201`，同一账号重复提交同一附件返回原记录和 `200`；同一插件和仓库已由其他账号发布时返回 `409`。
- `GET /plugin-market/submissions`：普通用户只看本人发布的记录，`PLUGIN_MARKET_ADMIN_ID` 指定的管理员可看全部记录（支持分页）。状态为 `approved`（已上架）或 `withdrawn`（已下架）；自定义图标可通过 `GET /plugin-market/submissions/{object_id}/icon` 读取。
- `POST /plugin-market/submissions/{object_id}/unlist`：发布者或管理员下架对应版本，可选传 `reason`。
- `POST /plugin-market/submissions/{object_id}/publish`：发布者或管理员重新校验 GitHub Release 附件并重新上架。
- `DELETE /plugin-market/submissions/{object_id}`：发布者或管理员删除投稿记录与对应版本条目。

## 资源与草稿

创建或导入：`POST /resources` 或 `POST /resources/import`：

```json
{
  "name": "高一课表",
  "kind": "profile",
  "content": {
    "version": 1,
    "profile": { "name": "高一", "subjects": [], "timeLines": [], "schedules": [] }
  }
}
```

- 成功返回 `resource` 与 `warnings`，新草稿修订号为 `1`。
- `POST /resources/validate` 接收 `kind` 与 `content`，仅执行校验与规范化而不保存。前端导入与在线保存前均先调用此接口，确保非法输入不进入渲染层。
- `PATCH /resources/{id}` 必须携带当前 `revision`，可更新 `name`、`content`、`archived`。每次成功更新都会递增修订号；修订过期返回 `409` 且不覆盖草稿。
- 列表默认只返回未归档资源，传入 `archived=true` 可查归档内容。归档不会删除历史发布。
- `GET /resources/{id}/preview?date=2026-10-26` 按已保存档案预览指定日期；可传 `schedule_id` 指定周课表，但日期特殊安排仍拥有最高优先级。

## 预览、发布、自动化与回滚

### 1. 预览发布

调用 `POST /releases/preview`：

```json
{
  "resources": [{ "id": "32位资源ID", "revision": 1 }],
  "device_ids": ["32位设备ID"],
  "group_ids": [],
  "note": "下周课表"
}
```

- 单次发布最多包含一个 `profile` 和一个 `display_config`。
- 服务端校验资源归属、修订、目标权限与撤销状态，展开分组并去重，返回实际设备名单、规范化内容和 `preview_token`。目标为空或超过 **1000 台**设备会被拒绝。
- **自动化规则模式（`rules_mode`）**：常规发布可选 `preserve`、`replace` 或 `clear`。网页默认保留；API 省略该参数时，有规则则替换、无规则则在常规发布时保留。全量发布不支持保留。
- **高风险规则**：预览返回的 `risks` 会列出规则名称与敏感动作类别，并隐藏高风险规则正文。发布或回滚含高风险规则的档案时，除档案发布权限外还需 `publish_risky`。

### 2. 提交发布

使用**完全相同的请求体**调用 `POST /releases`，并携带以下请求头：

```text
X-CSRF-Token: 当前会话 token
Idempotency-Key: 本次操作生成并保留的随机 ID（最多 64 字符）
X-Preview-Token: 预览接口返回的令牌
X-Confirm-Risk: yes   # 仅当预览包含高风险规则时必需
```

- 草稿或分组成员变化后必须重新预览。
- 同一 `Idempotency-Key` + 相同请求体返回原发布结果；用于不同请求体时返回 `409`。请求超时后应保留并复用原幂等键，避免重复发布。
- **锁顺序与原子性**：发布时按 ID 顺序锁定发布人及所有目标设备创建者的账号，再按设备 ID 顺序锁定目标设备，在同一事务中写入不可变版本、固定目标分配和设备当前目标。分组成员变化、配对与发布遵循相同锁顺序。任一步失败整体回滚，不会出现只更新一个通道的情况。

### 3. 查询与回滚

- `GET /releases/{id}` 返回各目标的最新尝试结果，`superseded` 标示是否已被后续目标替代。设备离线不会抹掉历史结果。
- 回滚先调用 `POST /releases/{id}/rollback/preview`，再调用 `POST /releases/{id}/rollback`（请求体为 `device_ids`、`group_ids`、`note`，请求头要求与正常发布相同）。历史字节会被原样复制到新发布，分配代次继续递增；含高风险规则时同样需要 `publish_risky` 与 `X-Confirm-Risk: yes`，且所有回滚都需要 `rollback` 权限。
- 包含展示配置 `v4`、`v5` 或 `v6` 的发布／回滚会在预览中自动排除未声明相应能力的设备；`v5`／`v6` 若包含 `automaticUpdates`，还要求目标设备同时声明 `v4`。全局提醒与自动更新设置共用展示配置的发布回执。

## 远程运维、更新与规则执行

- **远程应用更新**：向设备操作接口提交 `{"action":"update_app"}` 预览并下发。记录可通过 `GET /devices/{id}/operations` 与 `GET /devices/{id}/operations/{operation_id}` 查看（按操作记录权限过滤）。
- **单台执行自动化规则**：有 `run_rule` 权限的用户调用 `GET /devices/{id}/operations` 会同时返回 `rules`。预览时提交 `{"action":"run_rule","rule_id":"规则ID"}`，高风险规则还需 `publish_risky` 与 `confirm_risk: true`。只执行设备已有规则，不接受临时动作正文。
- 能力协商与回执要求见 [设备协议与 Qt 接入](DEVICE_PROTOCOL.md)。

## 分页、筛选与设备撤销

列表接口统一使用 `page`（默认 `1`）与 `page_size`（默认 `20`，上限 `100`），返回 `items`、`total`、`page`、`page_size`。

| 资源 | 支持的筛选参数 |
| --- | --- |
| 设备 | `q`、`group_id`、`revoked=false` |
| 资源 | `q`、`kind`、`archived=true\|false` |
| 发布 | `device_id` |

> **撤销设备**：`POST /api/v1/devices/{id}/revoke` 会撤销连接并**永久删除**设备及其配对码、发布分配与回执、遥测、运维、截屏和设备审计记录，返回 `{"data":{}}`。此后查询旧设备返回 `404`，旧凭证认证返回 `401`。历史发布内容仍可用于回滚，发布详情只保留仍有分配记录的设备。管理端可通过教室列表「显示旧版撤销记录」定位并删除旧版遗留记录。

## 限流策略

数据库保存共享的固定窗口限流桶，因此业务事务回滚不会丢失失败计数。触发 `429` 时响应头含 `Retry-After`，过期临时记录通过 `flask cleanup` 清理。

| 操作 | 限制 |
| --- | --- |
| 注册 | 每 IP 10 分钟 5 次 |
| 登录 | 每 IP 5 分钟 30 次；每用户名 5 分钟 15 次 |
| 配对 | 每 IP 每分钟 10 次；每个配对码 10 分钟 10 次 |
| 发起设备共享 | 每发起账号 10 分钟 30 次 |

## Python 调用示例

适用于已通过网页注册的测试账号：

```python
import requests

api = "http://127.0.0.1:5000/api/v1"
session = requests.Session()

csrf = session.get(f"{api}/auth/csrf").json()["data"]["csrf_token"]
login = session.post(
    f"{api}/auth/login",
    headers={"X-CSRF-Token": csrf},
    json={"username": "teacher", "password": "your-test-password"},
)
login.raise_for_status()
csrf = login.json()["data"]["csrf_token"]

pairing = session.post(
    f"{api}/pairing-codes",
    headers={"X-CSRF-Token": csrf},
    json={"name": "一班教室", "group_id": None},
)
pairing.raise_for_status()
print(pairing.json()["data"]["code"])
```

账号隔离、会话失效、下载归属、幂等请求和事务回滚等场景均有后端测试覆盖。
