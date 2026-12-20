# API 与业务规则

接口以 `/api/v1` 为前缀。完整请求／响应结构见 `contracts/openapi.json`，由运行时校验模型生成，`/api/v1/openapi.json` 返回相同定义。

## 响应与认证

成功返回 `{ "data": ... }`。版本及草稿内容下载直接返回 UTF-8 JSON 字节，插件包下载返回 `application/octet-stream` 原始字节。错误格式：

```json
{"error":{"code":"revision_conflict","message":"草稿已被修改，请重新载入后合并","details":{"current_revision":2},"request_id":"请求追踪标识"}}
```

主要状态码：401 未认证／凭证撤销，403 CSRF 失败，404 对象不存在或当前账号无权访问，409 修订／幂等／发布预览冲突，413 超过 2 MiB，422 内容校验失败，429 限流，503 数据库暂时不可用。

### 浏览器会话

1. `GET /auth/csrf` 建立匿名会话，并返回 `csrf_token`。
2. 注册前 `GET /auth/captcha` 返回 `id` 和 PNG data URL，验证码 3 分钟内有效。
3. `POST /auth/register` 提交用户名、密码、`captcha_id` 和 `captcha_answer`，头部附 `X-CSRF-Token`。
4. 登录使用 `POST /auth/login`；用户名忽略大小写。账号在 15 分钟窗口累计三次密码失败后，需要图形验证码。
5. 注册／登录成功会轮换 Cookie 和 CSRF token。后续浏览器写操作继续携带返回的新 token。
6. 退出立即撤销当前会话；修改密码和命令行重置密码撤销该账号所有浏览器会话。

同一会话调用 `/auth/csrf` 得到稳定 token，适合多个浏览器标签页。Cookie 中只有随机标识，数据库只保存其摘要。生产启用 Secure、HttpOnly、SameSite=Lax，有效期 7 天。

### 管理端外观

注册、登录返回的 `account` 和 `GET /auth/me` 包含 `appearance`。在顶部「外观」中修改设置时，管理端携带 CSRF token 调用 `POST /auth/appearance`，例如 `{"color":"#1191d3","mode":"system"}`。颜色为六位十六进制 RGB，模式为 `light`、`dark` 或 `system`。成功返回空数据对象。

设置仅属于当前账号，其他浏览器登录或刷新后读取。新账号和恢复默认使用上述示例值，跟随系统时各设备自行判断明暗。未登录使用默认值。此设置与下发给教室设备的显示配置独立。

### 设备

配对后使用 `Authorization: Bearer <device_secret>`，不依赖 Cookie 或 CSRF。凭证只能同步自己、提交自己的回执和下载曾分配给自己的发布内容。访问管理接口仍需要浏览器会话。

## 设备共享

共享接口需要浏览器登录，写操作校验 CSRF。共享不改变设备所有者。邀请示例为 `POST /shares`，请求体如下。

```json
{"username":"teacher_b","device_id":"0123456789abcdef0123456789abcdef","permissions":["view_details","notify"]}
```

- `device_id`、`group_id` 二选一。用户名忽略大小写，仅能邀请其他有效账号，每个发起账号每 10 分钟最多尝试 30 次。创建返回 201 和 `pending` 记录，同一目标与接收者重复邀请返回 409。
- `GET /shares?direction=received|sent` 默认查询收到的共享，可加 `status=pending|accepted` 和分页参数。双方可调用 `GET /shares/{id}` 查看详情。
- 接收者使用 `POST /shares/{id}/accept` 接受，或用 `/reject` 拒绝待处理邀请。已接受后用 `/leave` 退出。创建者使用 `PATCH /shares/{id}` 提交完整的 `permissions` 列表，或用 `DELETE /shares/{id}` 撤回邀请、取消授权。拒绝、退出和撤销均移除记录并保留审计。
- `GET /devices` 和 `GET /groups` 使用 `scope=all|owned|shared`，默认返回全部可见对象。响应包含 `is_owner`、`owner_username`、`permissions`、`share_sources` 和 `share_count`。设备的有效权限为已接受的单台和当前分组权限并集。创建者可见去重的已接受成员数，成员只见自己的权限来源。
- 设备名称、创建者和在线状态对已接受成员可见。详情、运行状态、课表、操作记录、回执分别受 `view_details`、`view_telemetry`、`view_calendar`、`view_operations`、`view_receipts` 控制。没有操作记录权限时只能查询本人仍有操作权限的任务。设备改名需要 `rename_device`。分组管理、配对、删除设备和共享管理仅限创建者。
- 运维权限标识与 `operation.action` 一致，调课操作同时允许查看当前课表。截屏需要 `screen` 且只能由发起会话读取。权限失效后立即关闭对应截屏并清理图片，尚未下发的对应任务标记为 `failed`，已领取任务继续处理。完整可选权限见 [ShareEdit](../contracts/ShareEdit.schema.json)。
- 发布需要 `publish_profile` 或 `publish_display`，两类内容一起发布需要两项权限。包含 `automaticUpdates` 的配置还要求 `update_app`，版本字段 `requires_update_permission` 标示此要求。恢复历史发布还需 `rollback`。成员只能使用自己的草稿和发布正文。创建者可在设备详情的 `publications` 查看最近 50 条分配的发布人、发布时间、类型、代次和结果。
- 失去设备访问权后，自己的历史版本仍可读取，发布详情隐藏该设备的实时结果。已提交的分配保留，设备凭证只能下载实际分配给该设备的版本。设备删除时清理单台共享，删除分组时仅清理该组共享。

## 插件市场

- `GET /plugin-market/catalog` 公开返回已上架插件，支持 `q` 按名称或插件 ID 搜索，以及 `page`／`page_size` 分页。每个插件展示最近上架且可下载的 Release 标签（`release_version`）、仓库所有者（`author`），以及图标字段（内置图标名 `icon` 或自定义图标路径 `icon_path`）。
- `GET /plugin-market/catalog/{plugin_id}` 返回插件说明、图标字段（`icon`／`icon_path`）、权限和可用的 `releases`。每条 Release 的 `version` 为 GitHub 标签，`package_version` 用于客户端安装校验。`versions` 为旧客户端保留按包内版本下载的列表。
- `GET /plugin-market/catalog/{plugin_id}/releases/{object_id}/icon` 公开返回已上架插件自定义图片图标归一化后的 PNG 字节（仅当清单 `icon` 为包内图片路径时可用）。
- `GET /plugin-market/catalog/{plugin_id}/releases/{object_id}/download` 通过服务端流式反代实时转发指定发布记录的 `.ctxpkg`（校验大小与 SHA-256，不在本地保存包体）。旧客户端可继续访问 `/plugin-market/catalog/{plugin_id}/versions/{version}/download`。下架或源附件缺失／变更的版本返回 404／409。
- `POST /plugin-market/submissions` 需要登录和 CSRF。请求只需 `repository`（`owner/name`）。服务选择 GitHub 最新正式 Release 中第一个已上传的 `.ctxpkg`，校验清单（含 `icon`／`sidebarIcon`）、图标图片与摘要后立即上架。首次发布返回 201，同一账号重复提交同一附件时返回原记录和 200；同一插件和仓库已由其他账号发布时返回 409。
- `GET /plugin-market/submissions` 需要登录，普通用户只列出本账号发布的插件版本，由 `PLUGIN_MARKET_ADMIN_ID` 指定的市场管理员可列出全部投稿记录；支持分页。状态为 `approved`（已上架）或 `withdrawn`（已下架）。投稿中的自定义图片图标可通过 `GET /plugin-market/submissions/{object_id}/icon` 读取。
- `POST /plugin-market/submissions/{object_id}/unlist` 需要登录和 CSRF，仅允许记录发布者或市场管理员操作。可选填写 `reason`，将对应版本从目录和下载接口下架。
- `POST /plugin-market/submissions/{object_id}/publish` 需要登录和 CSRF，仅允许记录发布者或市场管理员操作。重新校验 GitHub Release 附件后重新上架。
- `DELETE /plugin-market/submissions/{object_id}` 需要登录和 CSRF，仅允许记录发布者或市场管理员删除记录及对应版本条目。

## 资源与草稿

`POST /resources` 或 `/resources/import`：

```json
{"name":"高一课表","kind":"profile","content":{"version":1,"profile":{"name":"高一","subjects":[],"timeLines":[],"schedules":[]}}}
```

返回 `resource` 和 `warnings`，新草稿修订为 1。`POST /resources/validate` 接受 `kind` 和 `content`，只校验和规范化，不保存。前端使用它保证非法输入不会进入课表渲染：导入文件先校验，网页在线编辑在保存前也会校验一次，`PATCH` 仍执行同一套规范化。

`PATCH /resources/{id}` 必须带当前 `revision`；可更新 `name`、`content`、`archived`。任何成功更新都会增加修订号。过期修订返回 409，不覆盖现有草稿。

列表默认只显示未归档资源，`archived=true` 查询归档内容。归档不删除历史发布。`GET /resources/{id}/preview?date=2026-10-26` 按已保存档案预览指定日期；可用 `schedule_id` 明确选择课表，日期特殊安排仍拥有最高优先级。

## 预览、发布与回滚

先 `POST /releases/preview`：

```json
{"resources":[{"id":"32位资源ID","revision":1}],"device_ids":["32位设备ID"],"group_ids":[],"note":"下周课表"}
```

一次最多包含一个 `profile` 和一个 `display_config`。服务端校验资源归属、修订、目标权限和撤销状态，将分组展开去重，并返回实际设备名单、规范化内容和 `preview_token`。没有目标或超过 1000 台设备会被拒绝。

随后以相同请求体 `POST /releases`，携带：

```text
X-CSRF-Token: 当前会话token
Idempotency-Key: 本次操作生成并保留的随机ID，最多64字符
X-Preview-Token: 预览返回值
```

如果草稿或分组成员变化，要求重新预览。同一幂等键、相同请求体返回原发布结果；同一键用于不同请求返回 409。请求超时后应保留并复用原幂等键，避免重复发布。

发布按 ID 顺序锁定发布人及所有目标创建者的账号，再按设备 ID 顺序锁定目标。在同一事务中生成不可变版本、固定目标分配和设备当前目标。成员变化、配对和发布遵循相同锁顺序。任何失败整体回滚，双资源发布不会出现只更新其中一个服务端目标的情况。

`GET /releases/{id}` 返回每个目标的最新尝试结果，`superseded` 标记设备是否已有后续目标。离线不会抹掉历史结果。

回滚先请求 `POST /releases/{id}/rollback/preview`，再请求 `/rollback`，请求体为 `device_ids`、`group_ids`、`note`，头部要求与正常发布相同。历史字节被原样复制到新发布；分配代次继续增加。

包含展示配置 v4、v5 或 v6 的发布和回滚会在预览中排除未声明相应能力的设备。v5 或 v6 包含自动更新设置时要求设备同时声明 v4。只有兼容设备可从设备接口下载该版本。全局提醒与自动更新设置采用展示配置的发布回执。

## 远程应用更新

使用现有设备操作接口，以 `{"action":"update_app"}` 预览并提交。更新记录可通过 `GET /devices/{id}/operations` 查看，也可用 `GET /devices/{id}/operations/{operation_id}` 查询指定设备上的任务。两者都要求设备访问权限并按操作记录权限过滤。任务能力和回执要求见 [设备协议](DEVICE_PROTOCOL.md)。

## 分页、筛选与限流

列表使用 `page` 和 `page_size`，默认 1／20，每页最多 100。返回 `items`、`total`、`page` 和 `page_size`。

- 设备：`q`、`group_id`、`revoked=false`。

`POST /api/v1/devices/{id}/revoke` 撤销连接并永久删除设备、关联配对码、发布分配与回执、遥测、运维、截屏及设备审计记录。成功返回 `{"data":{}}`，后续查询旧设备返回 404，使用旧凭证认证返回 401。发布内容仍可用于回滚，发布详情仅列出仍有分配记录的设备。管理端可通过教室列表的「显示旧版撤销记录」找到旧版遗留设备，再从设备详情删除。
- 资源：`q`、`kind`、`archived=true|false`。
- 发布：`device_id`。

数据库保存共享的固定窗口限流桶，失败请求的计数不会因业务事务回滚而丢失。注册每 IP 10 分钟 5 次；登录每 IP 5 分钟 30 次、每用户名 5 分钟 15 次；配对每 IP 每分钟 10 次、每个码 10 分钟 10 次。429 包含 `Retry-After`。敏感临时记录通过 `cleanup` 清理。

## 可运行的管理请求示例

下面示例适用于已通过网页注册的测试账号：

```python
import requests

api = "http://127.0.0.1:5000/api/v1"
session = requests.Session()
csrf = session.get(api + "/auth/csrf").json()["data"]["csrf_token"]
response = session.post(api + "/auth/login", headers={"X-CSRF-Token": csrf},
                        json={"username": "teacher", "password": "your-test-password"})
response.raise_for_status()
csrf = response.json()["data"]["csrf_token"]
response = session.post(api + "/pairing-codes", headers={"X-CSRF-Token": csrf},
                        json={"name": "一班教室", "group_id": None})
response.raise_for_status()
print(response.json()["data"]["code"])
```

账号隔离、会话失效、下载归属、幂等请求和事务失败场景均有后端回归测试。

## 自动化发布与单台执行

- `POST /releases/preview` 与正式发布接受 `rules_mode`。常规发布可选 `preserve`、`replace` 或 `clear`。网页默认保留。接口省略该参数时，有规则则替换，无规则则在常规发布时保留。全量发布不支持保留。
- 发布和回滚预览的 `risks` 列出规则名称与敏感动作类别，高风险规则正文在预览中隐藏。除档案发布权限外还需 `publish_risky`。正式提交时提供同一次预览令牌与 `X-Confirm-Risk: yes`，回滚还需 `rollback`。
- `GET /devices/{id}/operations` 对有 `run_rule` 权限的用户返回 `rules`。向该设备的操作预览提交 `{"action":"run_rule","rule_id":"规则ID"}`，再按已有流程提交操作。高风险规则还需 `publish_risky` 和 `confirm_risk: true`。仅执行设备已有规则，不接受临时动作正文。
