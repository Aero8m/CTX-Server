import type { DeviceReminderConfig, RemoteReminderDeliveryView, RemoteReminderView } from './wire'

export const DISPLAY_MODE_OPTIONS = [
  { value: 'course_bar', label: '课程条' },
  { value: 'tray', label: '系统托盘' },
  { value: 'both', label: '两者同时' },
  { value: 'fullscreen', label: '全屏提醒' },
] as const

export const SOUND_OPTIONS = [
  { value: 'bell', label: '铃声 (bell)' },
  { value: 'soft', label: '柔和 (soft)' },
  { value: 'double', label: '双响 (double)' },
] as const

export const EDGE_VOICE_OPTIONS = [
  { value: 'zh-CN-XiaoxiaoNeural', label: '晓晓 (zh-CN-XiaoxiaoNeural)' },
  { value: 'zh-CN-XiaoyiNeural', label: '晓伊 (zh-CN-XiaoyiNeural)' },
  { value: 'zh-CN-YunxiNeural', label: '云希 (zh-CN-YunxiNeural)' },
  { value: 'zh-CN-YunjianNeural', label: '云健 (zh-CN-YunjianNeural)' },
  { value: 'zh-CN-YunyangNeural', label: '云扬 (zh-CN-YunyangNeural)' },
] as const

export const EDGE_VOICE_IDS = EDGE_VOICE_OPTIONS.map((item) => item.value)

export const WEEKDAY_OPTIONS = [
  { value: 1, label: '一' },
  { value: 2, label: '二' },
  { value: 3, label: '三' },
  { value: 4, label: '四' },
  { value: 5, label: '五' },
  { value: 6, label: '六' },
  { value: 7, label: '日' },
]

export function browserTimezone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
  } catch {
    return 'UTC'
  }
}

export function browserUtcOffset(): number {
  return -new Date().getTimezoneOffset() * 60
}

export function timezoneOptions(): string[] {
  const local = browserTimezone()
  const base = ['Asia/Shanghai', 'Asia/Hong_Kong', 'Asia/Taipei', 'Asia/Tokyo', 'Asia/Singapore', 'UTC']
  return base.includes(local) ? base : [local, ...base]
}

export function defaultDeviceReminderConfig(): DeviceReminderConfig {
  return {
    display_mode: 'course_bar',
    duration_seconds: 8,
    audio: {
      soundEnabled: false,
      sound: 'bell',
      soundVolume: 80,
      ttsEnabled: false,
      ttsVolume: 80,
      edgeEnabled: true,
      edgeVoice: 'zh-CN-XiaoxiaoNeural',
      voice: '',
      rate: 0,
      pitch: 0,
    },
  }
}

export function cloneReminderConfig(value?: DeviceReminderConfig): DeviceReminderConfig {
  const defaults = defaultDeviceReminderConfig()
  return {
    display_mode: value?.display_mode ?? defaults.display_mode,
    duration_seconds: value?.duration_seconds ?? defaults.duration_seconds,
    audio: {
      ...defaults.audio,
      ...value?.audio,
    },
  }
}

export function displayModeLabel(mode?: string): string {
  return DISPLAY_MODE_OPTIONS.find((item) => item.value === mode)?.label || mode || '课程条'
}

export function soundLabel(sound?: string): string {
  return SOUND_OPTIONS.find((item) => item.value === sound)?.label.split(' ')[0] || sound || '铃声'
}

export function edgeVoiceShortLabel(voice?: string): string {
  return EDGE_VOICE_OPTIONS.find((item) => item.value === voice)?.label.split(' ')[0] || voice || '晓晓'
}

export function summarizeReminderConfig(config?: DeviceReminderConfig): string {
  const c = cloneReminderConfig(config)
  const audio = c.audio!
  const parts = [`${displayModeLabel(c.display_mode)} · ${c.duration_seconds}秒`]
  if (audio.soundEnabled) parts.push(`${soundLabel(audio.sound)}(${audio.soundVolume}%)`)
  if (audio.ttsEnabled) {
    const engine = audio.edgeEnabled
      ? `${edgeVoiceShortLabel(audio.edgeVoice)} TTS`
      : audio.voice
        ? `系统语音:${audio.voice}`
        : '系统语音'
    parts.push(`${engine}(${audio.ttsVolume}%)`)
  }
  if (!audio.soundEnabled && !audio.ttsEnabled) parts.push('静音')
  return parts.join(' · ')
}

export function reminderSendModeLabel(mode: RemoteReminderView['send_mode']): string {
  return { immediate: '立即', once: '定时', recurring: '周期' }[mode] || mode
}

export function reminderDeliveryStatusLabel(status: RemoteReminderDeliveryView['status']): string {
  return (
    {
      pending: '待发送',
      delivered: '已下发',
      applied: '已生效',
      expired: '已过期',
      failed: '失败',
      canceled: '已取消',
    }[status] || status
  )
}

export function reminderDeliveryTagType(
  status: RemoteReminderDeliveryView['status'],
): 'success' | 'warning' | 'danger' | 'info' | 'primary' {
  if (status === 'applied') return 'success'
  if (status === 'delivered') return 'primary'
  if (status === 'pending') return 'info'
  if (status === 'failed') return 'danger'
  return 'warning'
}

export function formatWeekdays(days: number[]): string {
  const sorted = [...days].sort((a, b) => a - b)
  if (sorted.join(',') === '1,2,3,4,5') return '工作日'
  if (sorted.join(',') === '1,2,3,4,5,6,7') return '每天'
  return sorted
    .map((day) => '周' + (WEEKDAY_OPTIONS.find((item) => item.value === day)?.label ?? day))
    .join('、')
}
