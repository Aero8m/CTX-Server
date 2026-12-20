# 数据格式

## 三种不同版本号

| 位置 | 首版格式 | 含义 |
|---|---|---|
| 原生档案根节点 | `version: 1` | Qt `ProfileExchange` 原生 JSON |
| 本地主配置 | `version: 2` | Qt `MainConfig.json`，服务端不整体下发 |
| 云端展示配置 | `schema_version: 1 / 2 / 4 / 5 / 6` | CTX 白名单配置载荷 |

不要用主配置的 v2 标识原生档案或云端配置。HTTP API 的 `/v1/` 则是接口版本，独立于上述内容版本。

## 原生 JSON 档案

最小示例位于 `examples/profiles/minimal.json`，完整类型和边界见 `contracts/NativeProfile.schema.json`。服务端使用严格的类型及未知字段拒绝策略，并检查格式外的语义约束。管理端可以在网页中直接新建和编辑这些字段；保存前会复用同一套校验与规范化，网页不会修改 `version` 或生成新的格式版本。

- `profile.name` 为非空名称。
- `subjects` 包含 `name`、`simplifiedName`、`teacher`，科目名称不能重复。网页编辑先维护科目表，再选择已有科目编排周课表、临时调课和指定科目提醒；保存前检查科目引用。导入旧档案遇到未登记的科目时，可以通过「补齐缺失科目」保留已有课程后继续编辑。
- `timeLines` 包含命名时间线及 `timePoints`。
- `schedules` 为周课表，每张有稳定 `id`、`name`、`mode` 和 `daySchedules`。模式为 `all`／`odd`／`even`；星期为 1～7，周一为 1。
- 课程的 `startTime`、`endTime` 为 `HH:mm:ss`，开始早于结束，同一天或时间线内不能重叠，允许相邻时段。
- `semesterStartDate` 可省略，若提供则为有效 `YYYY-MM-DD`；该日期所在周的周一为第 1 周起点。
- `activeWeekScheduleId` 默认空字符串，表示自动匹配。
- 缺少 `dateOverrides` 时补空列表。规则字段缺省和显式空数组含义不同，不能自动补空。

周课表 ID 缺失、为空或重复时按 Qt 加载规则生成稳定 ID；无唯一匹配的手动选择会被清空并返回警告。规范化结果保存在草稿中，之后的保存／发布不会继续生成新 ID。其他错误引用不静默修复。

日期特殊安排包含 `date`、`sourceWeekScheduleId`、`sourceWeekday`、`sourceClasses` 和 `classes`。日期不能重复，来源日必须存在，来源快照必须与常规来源课程一致，比较忽略课程列表顺序。过期日期记录可以导入，实际应用时由客户端按当地日期清理。

档案提醒规则保留 Qt 的数字枚举：`course` 为 0 不限／1 科目／2 节次；`timing` 为 0 固定／1 上课／2 下课。时间为 `HH:mm:ss`，偏移范围为 -1439～1439 分钟；旧版固定时刻提醒不能使用课程占位符。缺失科目的规则允许保留，由客户端暂停触发，符合本地规则维护语义。

服务端有明确容量边界：最多 100 张周课表、100 条时间线、1000 科目、每个日课表最多 1000 节、1000 条日期安排和提醒规则；请求总大小仍不得超过 2 MiB。

日期预览优先级为：有效日期特殊安排 → 明确选择或档案手动选择 → 按星期和单双周自动匹配。多个周课表同时匹配时返回冲突说明，不任选第一张。未设置学期日期时，自动匹配到单双周课表会要求补充日期；手动选择可直接使用。

## 云端展示配置

示例位于 `examples/display/default.json`，结构见 `contracts/DisplayConfig.schema.json`：

```json
{
  "schema_version":1,
  "courseBarConfig": {
    "enable":true,"height":49,"componentSpacing":14,
    "components":[{"typeId":"builtin/date","instanceId":"date-main","enabled":true,"settings":{}}]
  },
  "appearanceConfig":{"themeColor":"#1191d3","themeMode":"system","windowEffect":"mica"},
  "desktopCountdownConfig":{"enable":false,"targetDateTime":"","labelTag":"","englishTag":"","showMilliseconds":true,"useLegacyPlacement":true,"rightMargin":24,"bottomMargin":24,"scalePercent":100}
}
```

`appearanceConfig`、`desktopCountdownConfig` 及内部可选字段使用固定默认值。课程条组件列表必须明确提供，每次新发布会替换整个布局，包括设备上的插件组件。空列表表示移除所有课程条组件。

| 字段 | 规则 |
|---|---|
| 课程条高度 | 整数 1～1000 |
| 组件间距、课程间距 | 整数 0～100 |
| 组件列表 | 最多 32 项，`instanceId` 非空且唯一 |
| `typeId` | 内置组件为 `builtin/date`、`builtin/courseView`、`builtin/countdown`、`builtin/textTip`。v5 还支持 `插件ID/组件ID` |
| `settings` | 内置组件使用空对象。v5 的插件组件使用实例级 JSON 对象，字段由插件定义 |
| `text` | 仅文本提示组件，最多 1000 字符 |
| `courseSpacing` | 仅课程查看组件 |
| 主题色 | `#rrggbb` |
| 主题模式 | `system`、`light`、`dark` |
| 窗口效果 | `normal`、`elaMica`、`mica`、`micaAlt`、`acrylic`、`dwmBlur` |
| 倒计时目标 | `YYYY-MM-DDTHH:mm:ss`，无时区；开启时必填 |
| 标题 | 中英文各最多 100 字符 |
| 边距 | 整数 0～10000，原版布局保留但不使用 |
| 缩放 | 整数 50～200 |

设备当前档案、增强置顶、倒计时目标屏幕、插件授权与插件私有设置由 Qt 本机管理。

### v2：窗口拦截与插件启用偏好

“我的配置”通过 `/display` 列表进入 `/display/new` 或 `/display/:id/edit` 编辑。新增分区的“由此配置管理”默认关闭，关闭时字段省略，设备保留本地值。只管理原有分区的新配置使用 v1；启用新增分区时使用 v2。v1 禁止携带以下字段（包括 null）。

```json
{
  "windowInterceptionConfig": {
    "rules": [{"exePath":"C:/Apps/example.exe","className":"ExampleWindow","titleContains":"","enabled":true}]
  },
  "pluginConfig": {"plugins":{"org.example.clock":{"enabled":true}}}
}
```

以上字段添加到原有展示配置顶层，同时设置 `schema_version: 2`。两者均可省略，不能设为 null。

- `rules` 最多 256 条，完整替换设备规则；空数组清空规则。程序路径与窗口类名必填，长度分别不超过 32768、256；标题条件可空，最多 1000 字符。保存后重新应用，恢复本次隐藏且不再匹配任何启用规则的窗口。仅 Windows 支持。
- `plugins` 最多 256 项，ID 遵循客户端清单规则，长度不超过 128。每项仅接收布尔字段 `enabled`；只合并列出的 ID，不重置其他插件。移除条目仅停止管理，停用必须明确下发 false。
- 插件偏好在下次启动生效，保留本地授权、批准版本、故障及恢复模式；未安装或未授权的插件不会因发布自动运行。专属参数仍在客户端编辑。
- 发布的 `format_version` 与内容 `schema_version` 一致。新客户端支持 `[1,2]`，只支持 v1 的设备收到 v2 时报告 `unsupported_format`。历史发布及回滚内容保持原始字节和版本。

### v4 自动更新

- v4 支持 v2 的配置分区，并允许在顶层提供布尔字段 `automaticUpdates`。`true` 开启，`false` 关闭。省略表示保留本机当前值，显式 `null` 无效。
- 「我的配置 → 自动更新」中，先勾选「由此配置管理自动更新」，再设置开关。每次应用带该字段的新发布或回滚时，设备保存并应用该值。本地后续修改持续生效，直到下一次应用包含该字段的发布。
- v4 发布和回滚预览只纳入已声明支持该格式的设备。兼容设备离线时，可在下次同步应用。旧展示配置 v3 仍仅供查看和下载历史内容。

### v5 全局提醒和插件组件

- `reminderConfig` 可省略，省略时保留设备当前值。包含分区的发布与回滚会应用全套设置。分区内省略的字段取 Qt 默认值，显式 `null` 无效。
- `enable`、`classStarted`、`classEnded`、`startingSoon` 默认为 `true`。`advanceMinutes` 默认为 2，接受 1～1439 的整数。三种提醒文案 `startedText`、`endedText`、`soonText` 必须含非空白文本，支持 `{科目}`、`{节次}`。总开关关闭后，自动化仍可执行其他动作，文字提醒会被跳过。用户可在设备应用后继续编辑，设备在下一次包含该分区的发布或回滚时再次覆盖。
- 插件组件示例为 `{"typeId":"org.example.clock/display","instanceId":"clock-main","enabled":true,"settings":{"label":"值日"}}`。组件按 `instanceId` 保存参数和位置，插件或组件暂不可用时保留该项，运行时跳过渲染。
- v5 可包含 v2 的分区和 `automaticUpdates`。v5 携带 `automaticUpdates` 时，目标需要同时声明 v4 和 v5。

## 常规课表 v2 和 v4

- 原生档案仍为 JSON v1，包含局部日期安排。浏览器发布使用 `regular_profile: true`，把发布副本转为 `profile` v2 或 v4 并省略 `dateOverrides`，旧草稿和历史版本原始字节继续保留。v2 设备更新云端档案时保留来源仍匹配的临时安排，失效日期随回执报告。设备页下发的临时调课使用独立任务。
- 常规课表 v2 和 v4 的发布预览排除不支持该格式或尚未报告格式的目标。发布以及从历史档案生成的常规课表恢复均以确认的兼容名单为准。

## 内容摘要

发布内容使用固定键排序、无多余空白的 UTF-8 JSON，禁止非有限数值。摘要对应保存在发布版本中的精确字节。MySQL 中使用文本保存原始发布内容，避免数据库 JSON 重排改变下载字节；草稿仍使用 JSON 列。

草稿、历史版本和设备本地保存文件并非同一对象。设备可使用原生格式重新序列化，但云端版本标记应单独保存，不能通过比对本地文件字节来判断是否需要重复应用。

## 自动化与新版档案

原生 JSON 保持 v1。只接受 `profile.automationRules` 和旧字段 `profile.reminderRules` 中的一种。旧提醒转为课表触发、单个通知动作，保留课程与时间条件。以下是规则的 `automation` 示例。

```json
{"version":1,"event":"schedule","steps":[{"type":"notify","a":"下一节是{科目}，请带好水","c":"5"}]}
```

每条规则至少有一个动作，最多 512 项、嵌套 12 层。分支包含 `tests`、`steps` 和 `else`，循环次数为 1～100，等待秒数为 1～86400。插件参数随档案保留。导入自定义音频动作时可选择改用系统铃声、移除或取消导入。

云端全量 v3 和常规 v4 支持自动化。能无损表示为旧版提醒的规则可使用 v1/v2。常规发布省略规则表示保留，空数组表示清空，非空数组整体替换。全量版本会覆盖整个云端档案。

## 展示配置 v6

`reminderConfig.audio` 仅传内置声音和语音参数。省略时保留本地声音。三个分区 `started`、`ended`、`soon` 分别管理 `soundEnabled`、`sound`（bell、soft、double）、`ttsEnabled` 和 `ttsText`。两个开关默认关闭，朗读模板为空时使用提醒原文。

提示音和语音音量默认 80，范围 0～100。语速和音调默认 0，范围 -1～1。系统语音使用设备安装的音色，Edge 在线语音由客户端合成。服务器不接收自定义音频文件。
