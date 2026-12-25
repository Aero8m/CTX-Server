# 数据格式

## 版本号对照

项目中有几套相互独立的版本号，查阅或排查时请勿混淆：

| 位置 | 字段与取值 | 说明 |
| --- | --- | --- |
| HTTP API 路径 | `/api/v1/...` | 接口协议版本，独立于所有内容格式版本 |
| 原生档案 JSON 根节点 | `version: 1` | Qt `ProfileExchange` 原生导入／导出格式 |
| 客户端本地主配置 | `version: 2` | Qt `MainConfig.json`，服务端**不会**整体下发 |
| 云端 `profile` 通道 | `format_version: 1 / 2 / 3 / 4` | `1/3` 为全量（`3` 含自动化）；`2/4` 为常规课表（`4` 含自动化） |
| 云端 `display_config` 通道 | `schema_version: 1 / 2 / 4 / 5 / 6` | CTX 白名单展示配置载荷；历史 `v3` 仅保留查看与下载 |

## 原生 JSON 档案

最小示例见 [`examples/profiles/minimal.json`](../examples/profiles/minimal.json)，完整 Schema 见 [`contracts/NativeProfile.schema.json`](../contracts/NativeProfile.schema.json)。服务端采用严格类型检查并拒绝未知字段；管理端新建、编辑和保存前均复用同一套校验与规范化，不会改动 `version`。

### 字段与语义规则

- `profile.name`：非空名称。
- `subjects`：包含 `name`、`simplifiedName`、`teacher`，科目名称不能重复。网页编辑时先维护科目表，再编排周课表、临时调课与指定科目提醒；导入旧档案遇到未登记科目时，可通过「补齐缺失科目」保留已有课程。
- `timeLines`：命名时间线及 `timePoints`。
- `schedules`：周课表列表，每张包含稳定 `id`、`name`、`mode`（`all`／`odd`／`even`）与 `daySchedules`（星期 `1`～`7`，周一为 `1`）。
- 课程时间：`startTime`、`endTime` 为 `HH:mm:ss`，开始必须早于结束；同一天或时间线内禁止重叠，允许相邻。
- `semesterStartDate`：可选，有效 `YYYY-MM-DD`；该日期所在周的周一作为第 1 周起点。
- `activeWeekScheduleId`：默认空字符串，表示自动匹配。
- `dateOverrides`（日期特殊安排）：缺失时补空列表。每条含 `date`、`sourceWeekScheduleId`、`sourceWeekday`、`sourceClasses` 和 `classes`；日期不可重复，来源日须存在且来源快照与常规来源课程一致（忽略列表顺序）。过期记录允许导入，应用时由客户端按当地日期清理。

> **规范化行为**　周课表 ID 缺失、为空或重复时，按 Qt 加载规则生成稳定 ID；无唯一匹配的手动选择会被清空并返回警告。规范化结果保存于草稿，后续保存／发布不再重新生成 ID。其余错误引用不作静默修复。

### 容量边界

| 项目 | 上限 |
| --- | --- |
| 周课表数量 | 100 |
| 时间线数量 | 100 |
| 科目数量 | 1000 |
| 每个日课表节次 | 1000 |
| 日期特殊安排条数 | 1000 |
| 提醒／自动化规则条数 | 1000 |
| 单次请求体总大小 | 2 MiB |

### 日期预览优先级

按以下顺序匹配指定日期的课表：

1. 有效的日期特殊安排
2. 请求显式指定的 `schedule_id`，或档案内的手动选择
3. 按星期与单双周自动匹配

多张周课表同时匹配时返回冲突说明，不会任选第一张；未设置学期开始日期而自动匹配到单双周课表时，会提示补充日期（手动选择不受影响）。

### 自动化与提醒规则

> 规则字段**缺省**与**显式空数组 `[]`** 含义不同，校验时不能自动补空。

原生档案 JSON 保持 `version: 1`，只接受 `profile.automationRules` 和旧字段 `profile.reminderRules` 中的**一种**：

- **旧版提醒规则（`reminderRules`）**：保留 Qt 数字枚举：`course` 为 `0` 不限／`1` 科目／`2` 节次；`timing` 为 `0` 固定／`1` 上课／`2` 下课。时间为 `HH:mm:ss`，偏移范围 `-1439`～`1439` 分钟；旧版固定时刻提醒不能使用课程占位符。缺失科目的规则允许保留（由客户端暂停触发）。旧提醒在逻辑上等价于课表触发加单个通知动作。
- **自动化规则（`automationRules`）**：`automation` 示例：

```json
{
  "version": 1,
  "event": "schedule",
  "steps": [{ "type": "notify", "a": "下一节是{科目}，请带好水", "c": "5" }]
}
```

每条规则至少包含 1 个动作，最多 **512** 项、嵌套最多 **12** 层。分支包含 `tests`、`steps` 和 `else`；循环次数 `1`～`100`，等待秒数 `1`～`86400`。插件参数随档案保留；导入自定义音频动作时，可选择改用系统铃声、移除或取消导入。

### 云端课表通道版本（v1～v4）

| `format_version` | 模式 | 内容特点 |
| --- | --- | --- |
| `1` | 全量发布 | 替换整个云端档案，仅含旧提醒兼容规则 |
| `2` | 常规发布（`regular_profile: true`） | 省略 `dateOverrides`，设备保留来源仍匹配的本地临时安排，失效日期随回执报告 |
| `3` | 全量发布 | 支持完整自动化规则，覆盖整个云端档案 |
| `4` | 常规发布（`regular_profile: true`） | 省略 `dateOverrides` 且支持自动化规则；省略规则表示保留，空数组清空，非空整体替换 |

旧草稿与历史版本的原始字节始终保留。常规发布及基于历史档案的常规恢复均会在预览中排除不支持对应格式（或尚未上报格式）的设备。设备详情页下发的临时调课使用独立运维任务，不走发布通道。

## 云端展示配置

基础示例见 [`examples/display/default.json`](../examples/display/default.json)，完整 Schema 见 [`contracts/DisplayConfig.schema.json`](../contracts/DisplayConfig.schema.json)：

```json
{
  "schema_version": 1,
  "courseBarConfig": {
    "enable": true,
    "height": 49,
    "componentSpacing": 14,
    "components": [
      { "typeId": "builtin/date", "instanceId": "date-main", "enabled": true, "settings": {} }
    ]
  },
  "appearanceConfig": { "themeColor": "#1191d3", "themeMode": "system", "windowEffect": "mica" },
  "desktopCountdownConfig": {
    "enable": false,
    "targetDateTime": "",
    "labelTag": "",
    "englishTag": "",
    "showMilliseconds": true,
    "useLegacyPlacement": true,
    "rightMargin": 24,
    "bottomMargin": 24,
    "scalePercent": 100
  }
}
```

`appearanceConfig`、`desktopCountdownConfig` 及其内部可选字段均有固定默认值。**课程条组件列表必须明确提供**：每次新发布都会完整替换设备布局（含插件组件），空数组表示移除全部组件。

### 基础字段约束（v1 起）

| 字段 | 约束／默认值 |
| --- | --- |
| 课程条高度 | 整数 `1`～`1000` |
| 组件间距、课程间距 | 整数 `0`～`100`（`courseSpacing` 仅课程查看组件） |
| 组件列表 | 最多 `32` 项，`instanceId` 非空且唯一 |
| `typeId` | 内置：`builtin/date`、`builtin/courseView`、`builtin/countdown`、`builtin/textTip`；v5 起支持 `插件ID/组件ID` |
| `settings` | 内置组件为空对象 `{}`；v5 插件组件为实例级 JSON 对象 |
| `text` | 仅文本提示组件，最多 `1000` 字符 |
| 主题色 | `#rrggbb` |
| 主题模式 | `system`、`light`、`dark` |
| 窗口效果 | `normal`、`elaMica`、`mica`、`micaAlt`、`acrylic`、`dwmBlur` |
| 倒计时目标 | `YYYY-MM-DDTHH:mm:ss`（无时区，按设备本地时区解释；开启时必填） |
| 倒计时标题 | 中英文各最多 `100` 字符 |
| 边距 | 整数 `0`～`10000`（原版布局保留但不使用） |
| 缩放 | 整数 `50`～`200` |

> 设备当前档案路径、增强置顶、倒计时目标屏幕、插件授权与插件私有参数始终由 Qt 客户端本地管理，不会通过展示配置覆盖。

### 版本扩展总览

| `schema_version` | 新增能力 | 协商要求 |
| --- | --- | --- |
| `1` | 课程条、外观、桌面倒计时 | 禁止携带 v2 及以上字段（包括 `null`） |
| `2` | `windowInterceptionConfig`、`pluginConfig` | 字段可选，不能设为 `null` |
| `3` | （已停用） | 仅保留历史查看和下载 |
| `4` | 顶层布尔字段 `automaticUpdates` | 可含 v2 分区；省略保留设备值，不能设为 `null` |
| `5` | `reminderConfig`、课程条插件组件 | 可含 v2 分区及 `automaticUpdates`；携带 `automaticUpdates` 时设备须同时声明 `v4` 与 `v5` |
| `6` | `reminderConfig.audio`（内置提示音与语音参数） | 携带 `automaticUpdates` 时设备须同时声明 `v4` 与 `v6` |

发布的 `format_version` 始终与内容 `schema_version` 一致。编辑页中新增分区的「由此配置管理」默认关闭；关闭时字段会被省略，设备继续保留本地值。

### v2：窗口拦截与插件启用偏好

在展示配置顶层添加以下可选字段，并将 `schema_version` 设为 `2`：

```json
{
  "windowInterceptionConfig": {
    "rules": [
      { "exePath": "C:/Apps/example.exe", "className": "ExampleWindow", "titleContains": "", "enabled": true }
    ]
  },
  "pluginConfig": {
    "plugins": {
      "org.example.clock": { "enabled": true }
    }
  }
}
```

- `windowInterceptionConfig.rules`：最多 `256` 条，**完整替换**设备规则（空数组清空）。`exePath` 与 `className` 必填，长度上限分别为 `32768` 与 `256`；`titleContains` 可空，上限 `1000`。仅 Windows 支持；保存后重载，并恢复不再匹配任何启用规则的已隐藏窗口。
- `pluginConfig.plugins`：最多 `256` 项，插件 ID 遵循客户端清单规则（上限 `128`），每项仅接收布尔字段 `enabled`。**按 ID 合并**，不重置未列出的插件；移除条目仅停止管理，停用须明确下发 `false`。偏好在客户端下次启动时生效，不改变本地授权、批准版本、故障或恢复模式。

### v4：自动更新开关

- 顶层可选布尔字段 `automaticUpdates`：`true` 开启、`false` 关闭、省略保留本机值、显式 `null` 无效。
- 每次应用包含该字段的新发布或回滚时会更新本机设置；用户之后的本地修改会一直保留，直到下一次包含该字段的发布到达。

### v5：全局提醒与课程条插件组件

- `reminderConfig`：省略时保留设备值；包含时应用整套设置（分区内省略的字段取 Qt 默认值，显式 `null` 无效）。
  - `enable`、`classStarted`、`classEnded`、`startingSoon`：默认 `true`。
  - `advanceMinutes`：默认 `2`，范围整数 `1`～`1439`。
  - `startedText`、`endedText`、`soonText`：必须含非空白文本，支持 `{科目}`、`{节次}` 占位符。
  - 总开关关闭后仅跳过文字提醒，自动化仍可执行其他动作。
- 插件组件示例：

```json
{
  "typeId": "org.example.clock/display",
  "instanceId": "clock-main",
  "enabled": true,
  "settings": { "label": "值日" }
}
```

组件按 `instanceId` 保存位置与参数；插件或组件暂不可用时保留该项并跳过渲染。

### v6：内置提示音与语音参数

- 在 `reminderConfig.audio` 中仅下发内置声音与语音参数（省略时保留本机设置；服务端不接收自定义音频文件）。
- 三个子分区 `started`、`ended`、`soon` 分别包含：`soundEnabled`（默认 `false`）、`sound`（`bell`、`soft`、`double`）、`ttsEnabled`（默认 `false`）、`ttsText`（留空则使用对应提醒原文）。
- 提示音与语音音量默认 `80`（范围 `0`～`100`）；语速与音调默认 `0`（范围 `-1`～`1`）。系统语音使用本机已安装音色，Edge 在线语音由客户端合成。
- 独立远程提醒的设备设置（`device_reminder_settings.audio`）复用同一套内置提示音与语音参数枚举和取值范围，不含 `customFile` 与 `ttsText`（独立朗读文本随每次发送填写，留空朗读正文）。

## 内容摘要与存储

发布内容在入库前会序列化为**键名固定排序、无多余空白的 UTF-8 JSON**，并禁止非有限数值；`sha256` 摘要严格对应这串原始字节。

- **发布版本**：MySQL 使用文本列保存原始发布字节，避免数据库 `JSON` 类型重排键序导致摘要变化。
- **可编辑草稿**：仍使用 `JSON` 列保存。

因此，草稿、不可变发布版本和设备本地保存文件并非同一字节对象。设备可以用自身原生格式重新序列化保存，但必须单独持久化云端版本与代次标记，**不要**通过比对本地文件字节来判断是否需要重复应用。
