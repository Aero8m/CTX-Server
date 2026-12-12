# 设备协议与 Qt 接入

首版采用 HTTPS 轮询，课表 `profile` 和展示配置 `display_config` 为两个独立通道。模拟设备 `backend/ctx_server/simulator.py` 是可运行的协议参考，不代替 Qt 的真实原子保存验证。

## 配对与凭证

管理员在网页生成 12 字符配对码，有效期 10 分钟，明文只返回一次。设备应先生成 32 字节密码学随机秘密和独立请求 ID，将它们原子写入设备私有状态，再发起配对：

```python
import secrets

claim = {
    "code": "ABCDEFGH2345",
    "claim_id": secrets.token_hex(16),
    "device_secret": secrets.token_urlsafe(32),
    "client_version": "ClassTopLand-Next/版本号",
}
# POST /api/v1/device/pair，JSON 请求体为 claim
```

返回 `{data: {device_id, name}}`，HTTP 201。请求丢失或响应丢失时，使用相同 `code`、`claim_id`、`device_secret` 重试；有效期内返回同一设备，不产生新凭证。换请求 ID 或换秘密再次领取会返回 409。码已过期或撤销时不能重试领取，应重新取得配对码；已成功取得的凭证仍可直接认证。

服务端仅保存秘密摘要。秘密不能出现在 URL、日志、导出档案或主配置的可分享部分中。撤销设备连接会删除设备及其关联记录，原凭证认证返回 401。再次连接需要使用新配对码新增设备。

在「教室设备 → 设备详情 → 重新配对」可为现有设备生成专用码。管理端使用 `POST /api/v1/devices/{device_id}/pairing-code`，返回的 `target_device_id` 表示目标设备，`device_id` 在成功领取后填写。普通配对码用于新增设备。

设备仍使用 `POST /api/v1/device/pair` 兑换，提交新秘密。成功时沿用原设备 ID、名称、分组、发布代次及回执，撤销旧凭证，并等待客户端重新上报在线状态。签发新专用码时，原来尚未使用的专用码会失效。同一码的相同请求可以重试，换秘密或请求 ID 会报告冲突。

Qt 会先保存待用凭证，收到成功响应后再切换。如果返回原设备 ID，保留本机已应用代次和待发送回执。如果本机已解绑、重装或绑定到不同记录，重新同步当前目标；新回执的尝试序号取服务端 `attempt` 与本机记录的较大值再加一。

## 同步

携带 `Authorization: Bearer <device_secret>`，请求 `POST /api/v1/device/sync`：

```json
{
  "client_version":"ClassTopLand-Next/0.1.0",
  "supported_formats":{"profile":[1],"display_config":[1]},
  "applied":{}
}
```

`applied` 可按通道上报 `{generation, version_id}`，但不会替代应用回执，服务端不会仅凭同步上报推进已应用状态。返回示例：

```json
{
  "data": {
    "device_id":"设备ID",
    "server_time":"2026-10-25T01:00:00Z",
    "sync_after_seconds":25,
    "channels": {
      "profile": {
        "kind":"profile",
        "generation":1,
        "assignment_id":"分配ID",
        "target_version_id":"版本ID",
        "applied_version_id":null,
        "applied_generation":0,
        "attempt":0,
        "status":"pending",
        "reason":"",
        "version_id":"版本ID",
        "sha256":"原始UTF-8字节的SHA-256",
        "format_version":1,
        "compatible":true,
        "download_url":"/api/v1/versions/版本ID/content"
      },
      "display_config":null
    }
  }
}
```

未分配的通道为 `null`。格式不兼容时 `compatible=false`、`download_url=null`、原因 `unsupported_format`；不修改本地内容。下次同步应采用服务端的 20～30 秒随机间隔。

服务端接收同步时更新时间；90 秒内为在线，否则为离线。客户端时间不用于决定在线状态。网络失败使用指数退避，建议最长 120 秒；恢复连接后回到服务端正常间隔。

## 下载、应用与回执

共享只改变网页账号的访问权限。设备继续使用原有 ID、密钥和两条独立的同步通道。下载接口核对设备与版本的分配记录，允许下载共享成员已向该设备发布的版本。取消共享不会撤销既有分配或中断离线设备后续的下载和回执。重新配对同一设备保留共享关系。

1. 按通道比较本地持久化的分配代次，已经成功应用的同一代次不重复覆盖本地数据。
2. 下载 URL 必须属于已配置的 HTTPS 服务，不跟随携带凭证的跨源重定向。
3. 校验响应原始字节的 SHA-256，再解析 JSON 和检查格式版本。不要用重新格式化的 JSON 校验摘要。
4. 对课表档案检查本地编辑会话，各通道通过对应管理器保存。展示配置以新发布的受管设置为准。
5. 保存成功后持久化已应用标记和待发回执，再提交回执。下载成功不能视为应用成功。

请求 `POST /api/v1/device/receipts`：

```json
{
  "assignment_id":"分配ID",
  "kind":"profile",
  "generation":1,
  "version_id":"版本ID",
  "attempt":1,
  "result":"applied",
  "reason":""
}
```

结果为 `applied`、`failed` 或 `blocked`。建议使用可识别原因 `local_edit`、`checksum_mismatch`、`validation_failed`、`save_failed`，必要时附简短说明。旧客户端可能上报 `plugin_layout_conflict`，升级后会重试原分配。

每个分配的尝试序号从 1 递增，在尝试前持久化。相同分配、相同尝试、相同内容重试返回原回执；更改同一序号的结果会返回 409。先阻塞后成功必须使用下一尝试序号。

迟到回执保留历史。服务端只让更高尝试更新当前目标状态，只让不低于已记录成功代次的成功回执推进已应用标记。新目标不会被旧回执替换。回滚内容即使与旧版本相同，也有新的分配代次，必须按新代次应用和回执。

## Qt 应用边界

### 档案

- 使用 `ProfileExchange::decode`、档案校验和 `ProfileManager` 的候选提交及原子保存流程。
- 云端档案作为一个专用受管理档案，凭证和云端状态放独立私有文件，不使用远端档案名称直接拼接本地路径。
- 检查档案编辑会话：存在未保存更改时上报 `blocked/local_edit`，不强制关闭、不静默丢弃。用户完成保存或放弃后再尝试。
- 新分配完整替换云端管理的档案，包含 `activeWeekScheduleId`、`dateOverrides`、`reminderRules`，覆盖之前已保存的本地修改。
- 应用后仍允许客户端进行手动选择、调休和过期安排清理。这些本地改变不使同一分配重新应用；下一新分配才覆盖。
- 日期特殊安排的来源验证、当前日期清理继续按客户端现有语义执行；服务端不可变版本不跟随日期自动修改。

### 展示配置

- 将云端配置映射到本机主配置 v2，调用 `ConfigManager` 的候选校验、提交和原子保存，不直接覆盖整个 `MainConfig.json`。
- 只更新允许字段，保留档案路径、UIAccess、插件授权、屏幕选择和全局提醒。v1 保留窗口规则与插件偏好；v2 仅在明确携带对应分区时管理它们。
- 每次新发布完整替换课程条布局，包括移除设备上的插件组件。同一代次已应用后不再重复覆盖。
- v2 窗口规则完整替换，原子保存后重载；重载失败以 `failed` 回执和 `window_rules_apply_failed` 原因返回，不推进已应用标记，可重试。插件偏好按 ID 合并，下次启动生效，不能修改本地授权。
- 配置格式支持 `[1,2]`，分配格式必须与内容版本一致；旧设备不兼容 v2，不可静默忽略新增字段。
- 倒计时目标是无时区的本地时间，按设备本地时区解释。
- 格式与字段映射见 `FORMATS.md`；课表和展示配置独立应用，一条失败不能阻塞另一条。

### 崩溃恢复

内容文件与状态文件通常不能作为一个文件系统事务提交，应设置独立应用日志：记录待应用分配，原子保存内容，再原子保存应用标记及待发回执，最后发送。

启动时恢复日志：内容已落盘但标记未提交时，可重复执行相同分配的幂等保存；标记已提交而回执未确认时，只补发原回执。磁盘保存失败不得修改内存中的正式已保存状态或云端已应用代次。

模拟设备执行“内容原子写入 → 状态与待发回执原子写入 → 发回执”的流程，并对回执丢失、文件保存失败、阻塞、离线和重启提供测试。

## 设备直改和运维

新版客户端在 `POST /api/v1/device/operations/poll` 上报 Build、当前生效档案的课表、时区、显示器和插件状态，再领取一条设备任务。管理端从设备详情预览和提交，离线时可使用最后一次上报的课表。

- 直接调课针对当前生效档案，包括本地档案。任务包含档案标识及逐日的修改前后快照。设备重新核对来源和课程，复用本机调课逻辑。跨日任务一次保存两个日期。重启恢复时按磁盘和预期结果判断是否已经写入。
- 执行进度、冲突和失败通过管理端和日志呈现。管理员主动发送的通知在教室端显示。
- 通知、应用重启、档案切换、临时调课和 Windows 电源操作共用 Qt 设备凭证。服务端在同步响应中声明 `qt_power` 后，支持的客户端才上报 `power_control` 和可选的 `boot_id`。
- Windows 客户端在线时可发起关机或重启。运行客户端的系统账户须拥有「关闭系统」权限。有未保存的编辑时，客户端返回阻塞结果。
- Windows 关机显示系统是否接受请求。系统重启由重新上线的 Qt 客户端带新启动标识确认。启动标识取不到或客户端未及时回连时，管理端显示系统已接受请求并保留未确认结果。应用重启仍由新 Qt 进程回执确认。

### 应用远程更新

- 同步响应带有 `qt_update: true` 时，支持更新的设备可在任务轮询中发送 `software_update`，包含正整数 `build_number`、布尔值 `automatic_updates`，以及本次应用进程的 32 位小写十六进制 `instance_id`。进程重启时重新生成标识。服务器只向本次轮询声明能力的设备下发 `update_app`。
- `update_app` 由管理员在设备详情或「分组运维」发起，无需附带版本、下载地址或安装参数。提交要求设备同步和更新能力上报均在最近 90 秒内，并且设备没有未结束的更新任务。使用现有任务预览、提交、轮询和回执接口。
- 领取任务后，客户端使用现有更新源选择构建。没有更高 Build 时回报 `up_to_date`，并在 `target_build` 填清单中的 Build。发现更高 Build 时，持久化任务并发送 `updating` 与 `target_build`，收到状态仍为 `updating` 的确认后再开始更新。该回执须在提交后 2 分钟内确认。
- 支持远程更新的 Qt 客户端在校验安装包后重发同一条 `updating` 回执，确认任务仍可执行后才启动安装。安装后，新进程先轮询并上报更换后的 `instance_id` 与当前 Build，再回报 `applied`。当前 Build 须达到目标。遇到未保存内容、授权取消或安装失败时回报 `failed` 和原因。开始后 30 分钟内未确认结果则记为超时未确认。客户端可重发相同回执。已过期任务的回执返回过期状态。
- 支持自动更新配置的设备通过 `supported_formats.display_config` 声明 v4。自动更新开关随展示配置的发布与回滚生效，设备回报 `automatic_updates` 表示实际值。手动远程更新独立于该开关。Qt 端支持范围为具备 Autobuild 更新能力的 Windows x64 安装版。也可用 Python 模拟设备验证集控协议。

### 全局提醒、课程条插件组件与静默安装

- 支持全局提醒和插件组件的客户端声明 `supported_formats.display_config` 含 5。v5 含 `automaticUpdates` 时设备还须声明 v4。存在未保存的全局提醒文案时，设备对含提醒分区的分配回报 `blocked/local_edit`，编辑结束后重试。
- 同步响应包含 `qt_plugin_install: true` 时，设备可以在任务轮询中上报 `plugin_install_grant`。这是本机开启静默安装时生成的 32 位小写十六进制授权标识。撤回或重新配对后旧标识停止使用，服务端只向仍上报任务原授权标识的设备派发安装。
- 管理员通过现有任务接口预览、提交 `{"action":"install_plugin","plugin":{"plugin_id":"org.example.clock","release_id":"…"}}`。设备同步及授权上报须在最近 90 秒内。任务有效期为 10 分钟，预览固定设备、授权标识及市场包元数据。设备按 `plugin_package` 的发布路径、版本、大小及 SHA-256 下载并校验。
- 设备在安装事务前用设备凭证调用 `POST /api/v1/device/operations/{id}/authorize-plugin-install`，正文为 `{"grant":"…"}`。服务端再次检查任务、授权和市场发布。设备持久化安装进度并发送原有任务回执。相同包可重复确认，已有其他包时回报 `conflict`，本地插件操作暂忙时回报 `blocked`。

## 设备截屏

管理员在设备详情点击「查看当前截屏」。有多台显示器时，可先选择要查看的显示器。支持截屏的 Windows 客户端通过 `qt_screen_snapshots` 协商功能，并在运行状态中上报 `screen_snapshots`。设备领取请求后使用 Windows Graphics Capture 采集一张图片，并在上传前关闭采集，保留 Windows 原生采集标识。JPEG 保持屏幕原始宽高比，最高 1920×1080、2 MiB。

服务端只接收每个请求的第一张截图，收到后设备无法再次领取同一请求。网页等待结果并显示静态图片，读到后结束请求并清理服务端图片。截图文件临时保存在 Flask worker 共享的系统临时目录，Compose 内默认为 `/tmp` 内存盘，MySQL 只存请求及审计。部署多个 API 容器时，截屏相关请求须访问同一个共享临时目录。

每个请求有效期为 30 秒。等待期间离开页面或切出浏览器标签会取消请求。设备锁屏、注销或撤销纳管时会报告失败。断线时由下一次请求检查或 `flask cleanup` 清理临时图片。旧版 Windows 客户端升级后才能请求截屏。
