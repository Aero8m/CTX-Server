import type { DisplayConfig, Component, ReminderConfig } from './wire'

export function defaultReminder(): Required<Omit<ReminderConfig, 'audio'>> {
  return {
    enable: true,
    classStarted: true,
    classEnded: true,
    startingSoon: true,
    advanceMinutes: 2,
    startedText: '{科目} 已经上课，请回到座位',
    endedText: '{科目} 已经下课，请做好下节课上课准备',
    soonText: '{科目} 即将上课，请做好上课准备',
  }
}

export function isPluginComponent(typeId: string) {
  return !typeId.startsWith('builtin/')
}

export function validPluginComponent(typeId: string) {
  const [plugin, component, extra] = typeId.split('/')
  return (
    extra === undefined &&
    !!plugin &&
    !!component &&
    plugin.length <= 128 &&
    /^[a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*)+$/.test(plugin) &&
    !plugin.split('.').some((part) => /^(con|prn|aux|nul|com[0-9]|lpt[0-9])$/.test(part)) &&
    /^[a-zA-Z][a-zA-Z0-9_-]{0,63}$/.test(component)
  )
}

export const componentLabels: Record<string, string> = {
  'builtin/date': '日期',
  'builtin/courseView': '课程查看',
  'builtin/countdown': '倒计时',
  'builtin/textTip': '文本提示',
}
export function makeComponent(typeId: Component['typeId']): Component {
  return {
    typeId,
    instanceId: crypto.randomUUID(),
    enabled: true,
    settings: {},
    ...(typeId === 'builtin/textTip' ? { text: '欢迎来到课堂' } : {}),
    ...(typeId === 'builtin/courseView' ? { courseSpacing: 28 } : {}),
  }
}
export function defaultDisplay(): DisplayConfig {
  return {
    schema_version: 1,
    courseBarConfig: {
      enable: true,
      height: 49,
      componentSpacing: 14,
      components: ['builtin/date', 'builtin/courseView', 'builtin/countdown'].map((type) =>
        makeComponent(type as Component['typeId']),
      ),
    },
    appearanceConfig: { themeColor: '#1191d3', themeMode: 'system', windowEffect: 'mica' },
    desktopCountdownConfig: {
      enable: false,
      targetDateTime: '',
      labelTag: '',
      englishTag: '',
      showMilliseconds: true,
      useLegacyPlacement: true,
      rightMargin: 24,
      bottomMargin: 24,
      scalePercent: 100,
    },
  }
}
export function displayFormat(config: DisplayConfig): NonNullable<DisplayConfig['schema_version']> {
  if (config.reminderConfig?.audio) return 6
  if (
    config.reminderConfig ||
    config.courseBarConfig.components.some((item) => isPluginComponent(item.typeId))
  )
    return 5
  if (config.automaticUpdates != null) return 4
  return config.windowInterceptionConfig || config.pluginConfig ? 2 : 1
}
export function prepareDisplay(value?: unknown): DisplayConfig {
  const defaults = defaultDisplay()
  const content = value ? (JSON.parse(JSON.stringify(value)) as DisplayConfig) : defaults
  // Unmanaged sections must be omitted, including in downloaded drafts.
  if (!content.windowInterceptionConfig) delete content.windowInterceptionConfig
  if (!content.pluginConfig) delete content.pluginConfig
  if (content.automaticUpdates == null) delete content.automaticUpdates
  if (content.reminderConfig) content.reminderConfig = { ...defaultReminder(), ...content.reminderConfig }
  const version = content.schema_version ?? 1
  const requiredVersion = displayFormat(content)
  return {
    ...content,
    schema_version: version >= 5 ? requiredVersion : version > requiredVersion ? version : requiredVersion,
    courseBarConfig: {
      ...defaults.courseBarConfig,
      ...content.courseBarConfig,
      components: content.courseBarConfig.components.map((item) => ({ enabled: true, ...item })),
    },
    appearanceConfig: { ...defaults.appearanceConfig, ...content.appearanceConfig },
    desktopCountdownConfig: { ...defaults.desktopCountdownConfig, ...content.desktopCountdownConfig },
  }
}
export function moveComponent(config: DisplayConfig, index: number, direction: -1 | 1) {
  const rows = config.courseBarConfig.components
  const next = index + direction
  if (next >= 0 && next < rows.length) [rows[index], rows[next]] = [rows[next], rows[index]]
}
