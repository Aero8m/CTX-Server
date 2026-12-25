# 设备协议与 Qt 接入

设备同步采用 **HTTPS 轮询**，课表 `profile` 与展示配置 `display_config` 为两条独立通道。仓库内的 [`backend/ctx_server/simulator.py`](../backend/ctx_server/simulator.py) 是可运行的协议参考，但不能替代 Qt 客户端自身的原子保存验证。

## 交互概览

```mermaid
sequenceDiagram
    participant D as 设备 / Qt 客户端
    participant S as CTX-Server
    D->>S: POST /api/v1/device/pair (配对码 + claim_id + device_secret)
    S-->>D: 201 {device_id, name}
    loop 每 20~30 秒
        D->>S: POST /api/v1/device/sync (Bearer 凭证 + supported_formats + applied)
        S-->>D: 各通道目标与 download_url
        opt 有新代次且兼容
            D->>S: GET /api/v1/versions/{id}/content
            S-->>D: 原始 UTF-8 JSON 字节
            Note over D: 校验 SHA-256 → 校验/原子保存 → 记录待发回执
            D->>S: POST /api/v1/device/receipts (result + attempt)
            S-->>D: 回执确认
        end
    end
```

## 配对与凭证

### 首次配对

管理员在网页生成 **12 字符配对码**（有效期 10 分钟，明文仅返回一次）。设备必须先生成 32 字节密码学随机秘密与独立 `claim_id`，**原子写入私有状态后**再发起配对请求：

```python
import secrets

claim = {
    "code": "ABCDEFGH2345",
    "claim_id": secrets.token_hex(16),
    "device_secret": secrets.token_urlsafe(32),
    "client_version": "ClassTopLand-Next/版本号",
}
# POST /api/v1/device/pair（JSON 请求体为 claim）
```

- 成功返回 `201` 和 `{ data: { device_id, name } }`。
- 请求或响应丢失时，用相同的 `code`、`claim_id`、`device_secret` 重试：有效期内会返回同一设备，不会签发新凭证；换 `claim_id` 或换秘密会返回 `409`。
- 配对码过期或撤销后无法重试领取，需要重新生成；已成功取得的凭证不受影响。
- 服务端仅保存秘密摘要。**秘密不得出现在 URL、日志、导出档案或可分享配置中**。
- 撤销设备会删除该设备及关联记录，旧凭证随后返回 `401`；如需再次连接，须用新配对码重新配对为新设备。

### 重新配对现有设备

在「教室设备 → 教室详情 → 重新配对」可为已有设备生成专用配对码（`POST /api/v1/devices/{device_id}/pairing-code`）。返回的 `target_device_id` 标明目标设备，`device_id` 在成功领取后填充。

- 设备仍调用 `POST /api/v1/device/pair` 并提交新秘密；成功后沿用原设备 ID、名称、分组、共享关系、发布代次与历史回执，同时撤销旧凭证并等待重新上线。
- 签发新专用码会使此前尚未使用的专用码失效；同码同请求可重试，换秘密或 `claim_id` 返回 `409`。
- Qt 端会先持久化待用凭证，收到成功响应后再切换。返回原设备 ID 时保留本机已应用代次和待发回执；若本机已解绑、重装或切换了目标设备，则重新同步当前目标，并取服务端 `attempt` 与本机记录的较大值加 `1` 作为新尝试序号。

## 同步轮询

携带 `Authorization: Bearer <device_secret>` 调用 `POST /api/v1/device/sync`：

```json
{
  "client_version": "ClassTopLand-Next/0.1.0",
  "supported_formats": { "profile": [1], "display_config": [1] },
  "applied": {}
}
```

> `applied` 可按通道上报 `{ generation, version_id }`，但**不会**替代应用回执；服务端仅凭成功回执推进已应用状态。

响应示例：

```json
{
  "data": {
    "device_id": "设备ID",
    "server_time": "2026-10-25T01:00:00Z",
    "sync_after_seconds": 25,
    "channels": {
      "profile": {
        "kind": "profile",
        "generation": 1,
        "assignment_id": "分配ID",
        "target_version_id": "版本ID",
        "applied_version_id": null,
        "applied_generation": 0,
        "attempt": 0,
        "status": "pending",
        "reason": "",
        "version_id": "版本ID",
        "sha256": "原始UTF-8字节的SHA-256",
        "format_version": 1,
        "compatible": true,
        "download_url": "/api/v1/versions/版本ID/content"
      },
      "display_config": null
    }
  }
}
```

- 未分配通道为 `null`；格式不兼容时返回 `compatible: false`、`download_url: null`、`reason: "unsupported_format"`，设备不得改动本地内容。
- 正常轮询采用服务端返回的 `sync_after_seconds`（20～30 秒随机间隔）。
- 在线判断以服务端接收同步的时间为准：**90 秒内**为在线，否则为离线（不使用客户端时间）。
- 网络失败时使用指数退避，建议上限 `120` 秒；恢复后回到服务端间隔。

## 下载、应用与回执

设备共享只影响管理端账号权限，设备仍使用原 ID、凭证和双通道同步。下载接口校验设备与版本的分配关系；取消共享不会撤销已有分配，离线设备恢复后仍可继续下载和回执；重新配对保留共享关系。

处理步骤：

1. 按通道比对本地持久化的分配代次，已成功应用的同一代次不再重复覆盖。
2. 校验 `download_url` 属于已配置的 HTTPS 服务，禁止携带凭证跟随跨源重定向。
3. 直接对**响应原始字节**计算 SHA-256 并与 `sha256` 核对，之后再解析 JSON 和校验格式版本（切勿对重新格式化后的 JSON 计算摘要）。
4. 课表档案先检查是否存在本地编辑会话，再经由对应管理器原子保存；展示配置以新发布的受管字段为准。
5. 磁盘保存成功后，先持久化已应用标记和待发回执，再提交回执（**下载成功不等于应用成功**）。

提交回执 `POST /api/v1/device/receipts`：

```json
{
  "assignment_id": "分配ID",
  "kind": "profile",
  "generation": 1,
  "version_id": "版本ID",
  "attempt": 1,
  "result": "applied",
  "reason": ""
}
```

| 字段／取值 | 说明 |
| --- | --- |
| `result` | `applied`（成功）、`failed`（失败）、`blocked`（阻塞） |
| 建议 `reason` | `local_edit`、`checksum_mismatch`、`validation_failed`、`save_failed`、`window_rules_apply_failed` 等，可附简短说明；旧客户端可能上报 `plugin_layout_conflict` |
| `attempt` | 每个分配从 `1` 开始递增，并在尝试前持久化 |

去重与乱序规则：

- 相同分配、相同 `attempt`、相同内容重试会返回原回执；篡改同一序号的结果返回 `409`。先阻塞后成功必须递增 `attempt`。
- 迟到回执仍保留历史；服务端只用更高 `attempt` 更新目标状态，只用不低于已成功代次的成功回执推进已应用标记。
- 回滚即使内容与旧版本完全一致，也会产生新的分配代次，设备必须按新代次应用并回执。

## Qt 客户端应用边界

### 课表档案（`profile`）

- 复用 `ProfileExchange::decode`、档案校验与 `ProfileManager` 的候选提交及原子保存流程。
- 云端档案作为独立的受管理档案保存；凭证与同步状态放在私有文件中，禁止使用远端档案名直接拼接本地路径。
- 存在未保存的档案编辑时上报 `blocked/local_edit`，不强制关闭、不静默丢弃；待用户保存或放弃后再尝试。
- 全量 `v1/v3` 替换云端档案；常规 `v2/v4` 保留仍匹配的本地日期安排，缺省规则字段时保留本地自动化。
- 应用后仍允许本机手动选择、调休与过期安排清理；这些本地操作不会触发同一代次重应用，直到下一个新分配到来。

### 展示配置（`display_config`）

- 映射到本机主配置 `v2`，通过 `ConfigManager` 的候选校验、提交和原子保存更新，**不要**整体覆盖 `MainConfig.json`。
- 仅更新白名单字段，保留档案路径、UIAccess、插件授权与目标屏幕；未下发提醒分区时保留全局提醒；`v1` 保留窗口规则与插件偏好，`v2` 仅在明确携带对应分区时管理。
- 每次新发布完整替换课程条布局（含移除插件组件）。
- `v2` 窗口规则完整替换并在保存后重载；重载失败上报 `failed` + `window_rules_apply_failed`，不推进已应用标记以便重试。插件偏好按 ID 合并并在下次启动生效，不得修改本地授权。
- 通过 `supported_formats.display_config` 协商版本，旧设备不得静默忽略未知字段。
- 倒计时目标为无时区本地时间，按设备本地时区解释。
- 课表与展示配置完全独立，一条失败不得阻塞另一条。

### 崩溃恢复

内容文件与状态文件通常无法在同一文件系统事务中提交，因此建议维护独立应用日志：**记录待应用分配 → 原子写入内容 → 原子写入已应用标记与待发回执 → 发送回执**。

- 启动恢复时：内容已落盘但标记未提交，可幂等重做保存；标记已提交但回执未确认，仅补发原回执。
- 磁盘保存失败时，不得改动内存中的正式状态或已应用代次。

## 远程运维、更新与截屏

新版客户端通过 `POST /api/v1/device/operations/poll` 上报 Build、当前生效档案的课表、时区、显示器和插件状态，并领取一条待执行任务。

### 1. 直接调课与电源控制

- **直接调课**：针对当前生效档案（含本地档案）。任务包含档案标识及逐日修改前后快照；客户端重新核对来源与课程，复用本机调课逻辑。跨日任务一次性保存两天，重启恢复时按磁盘与预期结果判断是否已写入。
- **通知、应用重启与档案切换**：与临时调课和 Windows 电源操作共用 Qt 设备凭证。
- **Windows 电源操作**：服务端在同步响应中声明 `qt_power` 后，支持的客户端才上报 `power_control` 与可选的 `boot_id`。运行客户端的系统账户须拥有「关闭系统」权限；有未保存编辑时返回阻塞。关机仅显示系统是否接受请求；系统重启需客户端带新 `boot_id` 重新上线确认，取不到标识或未及时回连时保留未确认结果。

### 2. 应用远程更新（`update_app`）

- 同步响应含 `qt_update: true` 时，支持的客户端在任务轮询中上报 `software_update`（含正整数 `build_number`、布尔值 `automatic_updates`、以及本次进程随机生成的 32 位小写十六进制 `instance_id`）。
- 管理员在设备详情或「分组运维」发起，要求最近 90 秒内同时有同步与更新能力上报，且设备无未结束的更新任务。
- 领取后使用现有更新源选包：无更高 Build 时回报 `up_to_date`（`target_build` 填清单值）；发现更高 Build 时持久化任务，回报 `updating` 与 `target_build`，收到状态仍为 `updating` 的确认后再开始更新（须在提交后 **2 分钟** 内确认）。
- 校验安装包后重发同一条 `updating` 回执确认仍可执行，再启动安装。安装后新进程先轮询上报新的 `instance_id` 与 Build，再回报 `applied`（Build 须达到目标）；遇未保存内容、授权取消或安装失败回报 `failed`。开始后 **30 分钟** 内未确认则记为超时未确认。
- 自动更新开关随展示配置 `v4`（或携带 `v4` 协商能力的 `v5`/`v6`）下发，手动远程更新不受该开关限制。Qt 端适用范围为具备 Autobuild 能力的 Windows x64 安装版，亦可使用模拟设备验证协议。

### 3. 全局提醒、插件组件与静默安装

- 支持全局提醒与插件组件的客户端须声明 `supported_formats.display_config` 含 `5`（携带 `automaticUpdates` 时同时声明 `4`）。存在未保存的全局提醒文案时回报 `blocked/local_edit`。
- 同步响应含 `qt_plugin_install: true` 时，开启静默安装的客户端在任务轮询中上报 `plugin_install_grant`（32 位小写十六进制授权标识）。撤回或重新配对后旧标识失效。
- 管理员预览／提交 `{"action":"install_plugin","plugin":{"plugin_id":"org.example.clock","release_id":"…"}}`（有效期 **10 分钟**），设备须在最近 90 秒内同步并上报授权。
- 安装事务前，客户端携带设备凭证调用 `POST /api/v1/device/operations/{id}/authorize-plugin-install`（正文 `{"grant":"…"}`）再次核验，随后持久化进度并提交回执：相同包可重复确认，已有其他包报 `conflict`，本地操作暂忙报 `blocked`。

### 4. 自动化规则单台执行（`run_rule`）

- 新版 Qt 声明档案格式 `1～4`、展示配置含 `6`（携带 `automaticUpdates` 时同时声明 `4`）。
- 云端档案生效时上报 `rule_session` 与 `rule_hashes`（已启用规则经按键排序、紧凑 UTF-8 JSON 后的 SHA-256），**不上报规则正文**。服务端从已应用版本匹配规则（若更新保留了规则，则追溯上次下发版本）。
- `run_rule` 任务包含规则 ID、档案 ID、连接标识和规则摘要，只领取一次；执行前重新核对连接与本地规则。客户端停止、轮询失败或间隔超过 **60 秒** 时更新连接标识；未领取任务 **70 秒** 后过期。
- 执行启动报 `running`，完成／冲突／失败分别报 `applied`、`conflict`、`failed`；领取后 **15 分钟** 无最终回执则记为结果未知，避免自动重跑。

### 5. 实时截屏

- 管理员在设备详情点击「查看当前截屏」（多屏可先选显示器）。支持的 Windows 客户端通过 `qt_screen_snapshots` 协商能力，并在运行状态中上报 `screen_snapshots`。
- 客户端使用 Windows Graphics Capture 采集单张 JPEG（保持原始宽高比，上限 `1920×1080`、`2 MiB`），上传前关闭采集并保留 Windows 原生采集标识。
- 服务端每个请求只接收第一张图片，网页读取后立即结束请求并清理临时文件。图片保存在 Flask worker 共享的系统临时目录（Compose 默认 `/tmp` 内存盘），MySQL 仅存请求记录与审计。**部署多个 API 容器时须共享同一临时目录**。
- 每个请求有效期 **30 秒**；等待期间离开页面或切出标签会取消请求。锁屏、注销或撤销纳管会报告失败，断线残留文件由下次检查或 `flask cleanup` 清理。

### 6. 独立远程提醒（`qt_remote_reminders`）

- 同步响应含 `qt_remote_reminders: true` 时，新版客户端在 `operations/poll` 遥测中上报 `remote_reminders: true`，并由 `CloudRemoteReminder` 按服务端返回的 `poll_after_seconds`（5～10 秒随机）独立轮询 `POST /api/v1/device/reminders/poll`。
- 服务端按设备独立配置（`device_reminder_settings`）在投递载荷中固化并下发 `display_mode`（`course_bar` / `tray` / `both` / `fullscreen`）、`duration_seconds`（1～300）及 `audio`（内置提示音 `bell` / `soft` / `double`、Edge 在线语音或系统语音参数）；客户端无需本地重复保存远程提醒设置。
- 客户端收到提醒后先播放提示音，同时并行查 `SpeechCache` 或合成 Edge TTS（6 秒超时，离线或失败自动回退系统 SAPI 并在回执 `reason` 中注明 `tts_fallback`）。全屏提醒为置顶无边框纯文本浮层，手动点击「知道了」或按 `Esc` 同步关闭并停止该条音频，倒计时自动关闭不截断正在播报的语音。
- 完成后通过 `POST /api/v1/device/reminders/{delivery_id}/result` 提交幂等回执（`applied` / `failed` / `expired`）。未声明 `remote_reminders` 能力的旧版客户端由服务端自动降级为纯文本 `DeviceOperation(action="notify")` 并双向同步状态。
