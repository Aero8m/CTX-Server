<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { all, del, get, patch, post, request } from '../api'
import { formatTime, type Device, type Group, type Page } from '../types'
import { groupLabel } from '../sharing'
import {
  DISPLAY_MODE_OPTIONS,
  EDGE_VOICE_OPTIONS,
  SOUND_OPTIONS,
  WEEKDAY_OPTIONS,
  browserTimezone,
  browserUtcOffset,
  cloneReminderConfig,
  defaultDeviceReminderConfig,
  formatWeekdays,
  reminderDeliveryStatusLabel,
  reminderDeliveryTagType,
  reminderSendModeLabel,
  summarizeReminderConfig,
  timezoneOptions,
} from '../reminderAudio'
import type {
  DeviceReminderConfig,
  DeviceReminderSettingsApplyView,
  DeviceReminderSettingsView,
  RemoteReminderPreferencesView,
  RemoteReminderPreview,
  RemoteReminderRequest,
  RemoteReminderScheduleView,
  RemoteReminderView,
} from '../wire'

const open = defineModel<boolean>({ required: true })
const props = defineProps<{
  deviceId: string
  deviceName: string
  online: boolean
}>()

type TabName = 'send' | 'settings' | 'schedules' | 'history'
const tab = ref<TabName>('send')
const busy = ref(false)
const error = ref('')

// Device independent settings
const settingsData = ref<DeviceReminderSettingsView>()
const settingsForm = ref<DeviceReminderConfig>(defaultDeviceReminderConfig())
const savedSettingsJson = ref('')
const settingsLoading = ref(false)
const settingsDirty = computed(() => JSON.stringify(settingsForm.value) !== savedSettingsJson.value)

// Copy settings modal
const copyOpen = ref(false)
const copyTargetsLoaded = ref(false)
const copyDeviceIds = ref<string[]>([])
const copyGroupIds = ref<string[]>([])
const copyBusy = ref(false)
const availableDevices = ref<Device[]>([])
const availableGroups = ref<Group[]>([])

// Send form state
const title = ref('')
const message = ref('')
const ttsText = ref('')
const ttlMinutes = ref(15)
const sendMode = ref<'immediate' | 'once' | 'recurring'>('immediate')
const scheduledAt = ref('')
const timeOfDay = ref('08:00:00')
const weekdays = ref<number[]>([1, 2, 3, 4, 5])
const endDate = ref('')
const timezone = ref(browserTimezone())
const extraOpen = ref<string[]>([])
const extraDeviceIds = ref<string[]>([])
const extraGroupIds = ref<string[]>([])
const editingScheduleId = ref<string | null>(null)
const tzList = computed(() => timezoneOptions())

// Preview state inside the dialog
const preview = ref<RemoteReminderPreview>()
const pendingRequest = ref<RemoteReminderRequest>()
const requestId = ref('')

// Schedules & history lists
const schedules = ref<RemoteReminderScheduleView[]>([])
const schedulesLoading = ref(false)
const history = ref<RemoteReminderView[]>([])
const historyTotal = ref(0)
const historyPage = ref(1)
const historyLoading = ref(false)

const otherDevices = computed(() => availableDevices.value.filter((item) => item.id !== props.deviceId))
const isLegacy = computed(() => settingsData.value ? !settingsData.value.remote_reminders_supported : false)
const summaryText = computed(() => summarizeReminderConfig(settingsForm.value))
const canPreview = computed(() => {
  if (!message.value.trim()) return false
  if (sendMode.value === 'once' && !scheduledAt.value) return false
  if (sendMode.value === 'recurring' && (!timeOfDay.value || !weekdays.value.length)) return false
  return true
})

async function loadSettings() {
  settingsLoading.value = true
  try {
    const data = await get<DeviceReminderSettingsView>(`/devices/${props.deviceId}/reminder-settings`, {
      background: true,
    })
    settingsData.value = data
    const next = cloneReminderConfig(data.config)
    settingsForm.value = next
    savedSettingsJson.value = JSON.stringify(next)
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : '无法加载设备提醒设置'
  } finally {
    settingsLoading.value = false
  }
}

async function loadPreferences() {
  try {
    const data = await get<RemoteReminderPreferencesView>('/reminders/preferences', { background: true })
    const prefs = data.preferences
    if (!prefs) return
    if (!title.value && prefs.title) title.value = prefs.title
    if (!message.value && prefs.message) message.value = prefs.message
    if (!ttsText.value && prefs.tts_text) ttsText.value = prefs.tts_text
    if (prefs.ttl_minutes) ttlMinutes.value = prefs.ttl_minutes
    if (prefs.timezone) timezone.value = prefs.timezone
    if (prefs.time_of_day) timeOfDay.value = prefs.time_of_day
    if (prefs.weekdays?.length) weekdays.value = [...prefs.weekdays]
    if (prefs.send_mode && prefs.send_mode !== 'once') sendMode.value = prefs.send_mode
  } catch {
    /* Preferences are optional convenience defaults. */
  }
}

async function loadTargetOptions() {
  if (copyTargetsLoaded.value) return
  try {
    const [devices, groups] = await Promise.all([
      all<Device>('/devices?revoked=false', { background: true }),
      all<Group>('/groups', { background: true }),
    ])
    availableDevices.value = devices.filter((device) => device.permissions.includes('notify'))
    availableGroups.value = groups
    copyTargetsLoaded.value = true
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : '无法加载目标设备列表'
  }
}

async function loadSchedules() {
  schedulesLoading.value = true
  try {
    const data = await get<Page<RemoteReminderScheduleView>>(
      `/reminders/schedules?device_id=${props.deviceId}&page_size=50`,
      { background: true },
    )
    schedules.value = data.items
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : '无法加载周期计划'
  } finally {
    schedulesLoading.value = false
  }
}

async function loadHistory() {
  historyLoading.value = true
  try {
    const data = await get<Page<RemoteReminderView>>(
      `/reminders?device_id=${props.deviceId}&page=${historyPage.value}&page_size=10`,
      { background: true },
    )
    history.value = data.items
    historyTotal.value = data.total
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : '无法加载发送记录'
  } finally {
    historyLoading.value = false
  }
}

watch(open, async (value) => {
  error.value = ''
  preview.value = undefined
  pendingRequest.value = undefined
  editingScheduleId.value = null
  if (value) {
    tab.value = 'send'
    await Promise.all([loadSettings(), loadPreferences()])
  } else {
    copyOpen.value = false
  }
})

watch(extraOpen, (values) => {
  if (values.length) void loadTargetOptions()
})

watch(tab, (next) => {
  error.value = ''
  if (next === 'schedules') void loadSchedules()
  if (next === 'history') void loadHistory()
})

async function confirmDiscardSettings(): Promise<boolean> {
  if (!settingsDirty.value) return true
  try {
    await ElMessageBox.confirm('「提醒设置」有未保存的修改，是否放弃这些修改？', '未保存的设置', {
      type: 'warning',
      confirmButtonText: '放弃修改',
      cancelButtonText: '继续编辑',
    })
    settingsForm.value = JSON.parse(savedSettingsJson.value) as DeviceReminderConfig
    return true
  } catch {
    return false
  }
}

async function beforeTabLeave(_active: string | number, old: string | number): Promise<boolean> {
  if (old === 'settings' && settingsDirty.value) return confirmDiscardSettings()
  return true
}

async function handleClose(done: () => void) {
  if (busy.value) return
  if (await confirmDiscardSettings()) done()
}

function goSettings() {
  preview.value = undefined
  tab.value = 'settings'
}

function resetSettingsToDefault() {
  settingsForm.value = defaultDeviceReminderConfig()
}

async function saveDeviceSettings() {
  busy.value = true
  error.value = ''
  try {
    const saved = await request<DeviceReminderSettingsView>(`/devices/${props.deviceId}/reminder-settings`, {
      method: 'PUT',
      body: JSON.stringify(settingsForm.value),
    })
    settingsData.value = saved
    const normalized = cloneReminderConfig(saved.config)
    settingsForm.value = normalized
    savedSettingsJson.value = JSON.stringify(normalized)
    ElMessage.success('已保存此设备的提醒设置')
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : '保存设置失败'
  } finally {
    busy.value = false
  }
}

async function openCopyModal() {
  copyDeviceIds.value = []
  copyGroupIds.value = []
  await loadTargetOptions()
  copyOpen.value = true
}

async function applyToOthers() {
  if (!copyDeviceIds.value.length && !copyGroupIds.value.length) return
  copyBusy.value = true
  try {
    const result = await post<DeviceReminderSettingsApplyView>('/reminders/settings/apply', {
      config: settingsForm.value,
      device_ids: copyDeviceIds.value,
      group_ids: copyGroupIds.value,
    })
    ElMessage.success(`已复制到 ${result.updated_count} 台设备`)
    copyOpen.value = false
  } catch (reason) {
    ElMessage.error(reason instanceof Error ? reason.message : '批量应用失败')
  } finally {
    copyBusy.value = false
  }
}

function buildSendRequest(): RemoteReminderRequest {
  const deviceIds = [...new Set([props.deviceId, ...extraDeviceIds.value])]
  const base: RemoteReminderRequest = {
    title: title.value.trim(),
    message: message.value.trim(),
    tts_text: ttsText.value.trim(),
    ttl_minutes: ttlMinutes.value,
    send_mode: sendMode.value,
    device_ids: deviceIds,
    group_ids: [...extraGroupIds.value],
  }
  if (sendMode.value === 'once') {
    base.schedule = {
      timezone: timezone.value,
      utc_offset: browserUtcOffset(),
      scheduled_at: scheduledAt.value,
    }
  } else if (sendMode.value === 'recurring') {
    const sortedDays = [...weekdays.value].sort((a, b) => a - b)
    base.schedule = {
      timezone: timezone.value,
      utc_offset: browserUtcOffset(),
      time_of_day: timeOfDay.value,
      weekdays: sortedDays as [number, ...number[]],
      ...(endDate.value ? { end_date: endDate.value } : {}),
    }
  }
  return base
}

async function saveEditedSchedule() {
  if (!editingScheduleId.value) return
  busy.value = true
  error.value = ''
  try {
    await patch(`/reminders/schedules/${editingScheduleId.value}`, {
      title: title.value.trim(),
      message: message.value.trim(),
      tts_text: ttsText.value.trim(),
      ttl_minutes: ttlMinutes.value,
      schedule: {
        timezone: timezone.value,
        utc_offset: browserUtcOffset(),
        time_of_day: timeOfDay.value,
        weekdays: [...weekdays.value].sort((a, b) => a - b),
        end_date: endDate.value || null,
      },
    })
    ElMessage.success('周期计划已更新')
    editingScheduleId.value = null
    tab.value = 'schedules'
    await loadSchedules()
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : '更新周期计划失败'
  } finally {
    busy.value = false
  }
}

async function preparePreview() {
  if (editingScheduleId.value) {
    await saveEditedSchedule()
    return
  }
  busy.value = true
  error.value = ''
  try {
    const payload = buildSendRequest()
    pendingRequest.value = payload
    preview.value = await post<RemoteReminderPreview>('/reminders/preview', payload)
    requestId.value = crypto.randomUUID().replaceAll('-', '')
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : '预览失败'
  } finally {
    busy.value = false
  }
}

async function submitSend() {
  if (!preview.value || !pendingRequest.value) return
  busy.value = true
  error.value = ''
  try {
    const endpoint = pendingRequest.value.send_mode === 'recurring' ? '/reminders/schedules' : '/reminders'
    await post(endpoint, {
      request_id: requestId.value,
      preview_token: preview.value.preview_token,
      reminder: pendingRequest.value,
    })
    ElMessage.success(
      pendingRequest.value.send_mode === 'recurring'
        ? '周期提醒已创建'
        : pendingRequest.value.send_mode === 'once'
          ? '定时提醒已创建'
          : '提醒已提交',
    )
    preview.value = undefined
    pendingRequest.value = undefined
    tab.value = sendMode.value === 'recurring' ? 'schedules' : 'history'
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : '提交失败'
  } finally {
    busy.value = false
  }
}

function editScheduleItem(item: RemoteReminderScheduleView) {
  editingScheduleId.value = item.id
  title.value = item.title
  message.value = item.message
  ttsText.value = item.tts_text
  ttlMinutes.value = item.ttl_minutes
  sendMode.value = 'recurring'
  timezone.value = item.timezone
  timeOfDay.value = item.time_of_day
  weekdays.value = [...item.weekdays]
  endDate.value = item.end_date || ''
  tab.value = 'send'
}

async function toggleSchedule(item: RemoteReminderScheduleView, enabled: boolean) {
  try {
    await patch(`/reminders/schedules/${item.id}`, { enabled })
    await loadSchedules()
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : '切换状态失败'
  }
}

async function removeSchedule(item: RemoteReminderScheduleView) {
  try {
    await ElMessageBox.confirm('删除后不再触发后续提醒，历史发送记录会保留。', '删除周期计划', {
      type: 'warning',
    })
  } catch {
    return
  }
  try {
    await del(`/reminders/schedules/${item.id}`)
    ElMessage.success('已删除周期计划')
    await loadSchedules()
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : '删除失败'
  }
}

function reuseReminder(item: RemoteReminderView) {
  editingScheduleId.value = null
  title.value = item.title
  message.value = item.message
  ttsText.value = item.tts_text
  sendMode.value = 'immediate'
  preview.value = undefined
  tab.value = 'send'
}

async function cancelReminderItem(item: RemoteReminderView) {
  try {
    await post(`/reminders/${item.id}/cancel?device_id=${props.deviceId}`)
    ElMessage.success('已取消尚未下发的提醒')
    await loadHistory()
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : '取消失败'
  }
}

function currentDeviceDelivery(item: RemoteReminderView) {
  return item.deliveries?.find((delivery) => delivery.device_id === props.deviceId)
}
</script>

<template>
  <el-dialog
    v-model="open"
    width="min(720px, 95vw)"
    :before-close="handleClose"
    :close-on-click-modal="false"
    append-to-body
    destroy-on-close
  >
    <template #header>
      <div class="reminder-dialog-header">
        <strong>发送提醒 · {{ deviceName }}</strong>
        <el-tag :type="online ? 'success' : 'info'" size="small">{{ online ? '在线' : '离线' }}</el-tag>
        <el-tag v-if="settingsData" :type="isLegacy ? 'warning' : 'primary'" size="small">
          {{ isLegacy ? '旧版自动降级' : '新版完整' }}
        </el-tag>
      </div>
    </template>

    <el-alert v-if="error" :title="error" type="error" :closable="false" class="mb-12" role="alert" />

    <template v-if="preview && pendingRequest">
      <div class="preview-summary">
        <p v-if="pendingRequest.title"><strong>{{ pendingRequest.title }}</strong></p>
        <p class="notice-text">{{ pendingRequest.message }}</p>
        <p v-if="pendingRequest.tts_text" class="form-hint">独立朗读：{{ pendingRequest.tts_text }}</p>
        <p class="form-hint">
          模式：{{ reminderSendModeLabel(pendingRequest.send_mode ?? 'immediate') }}
          · 计划时间：{{ formatTime(preview.available_at) }}
          <span v-if="preview.expires_at"> · 有效期至 {{ formatTime(preview.expires_at) }}</span>
        </p>
      </div>

      <template v-if="preview.devices.length">
        <h4>完整模式设备（{{ preview.devices.length }}）</h4>
        <div v-for="device in preview.devices" :key="device.id" class="preview-device-row">
          <div>
            <strong>{{ device.name }}</strong>
            <el-tag v-if="!device.online" size="small" type="info" class="ml-6">离线待同步</el-tag>
          </div>
          <span class="muted">{{ summarizeReminderConfig(device.config) }}</span>
        </div>
      </template>

      <template v-if="preview.downgraded.length">
        <h4>旧版自动降级（{{ preview.downgraded.length }}）</h4>
        <div v-for="device in preview.downgraded" :key="device.id" class="preview-device-row downgraded">
          <div>
            <strong>{{ device.name }}</strong>
            <el-tag v-if="!device.legacy_ready" size="small" type="warning" class="ml-6">未上报状态</el-tag>
          </div>
          <span class="muted">{{ device.reason }}</span>
        </div>
      </template>
    </template>

    <el-tabs v-else v-model="tab" :before-leave="beforeTabLeave">
      <el-tab-pane label="发送提醒" name="send">
        <div v-if="editingScheduleId" class="summary-strip warning mb-12">
          <span>正在编辑周期计划</span>
          <el-button link type="primary" @click="editingScheduleId = null">取消编辑</el-button>
        </div>

        <div v-if="isLegacy" class="summary-strip warning mb-12">
          <span>旧版客户端将自动降级为纯文本托盘通知</span>
          <el-button link type="primary" @click="goSettings">预置升级后配置</el-button>
        </div>
        <div v-else class="summary-strip mb-12">
          <span>当前生效：{{ summaryText }}</span>
          <el-button link type="primary" @click="goSettings">调整设置</el-button>
        </div>

        <el-form label-position="top" :disabled="busy" @submit.prevent>
          <el-form-item label="标题（选填）">
            <el-input v-model="title" maxlength="100" placeholder="例如：放学提醒" />
          </el-form-item>
          <el-form-item label="提醒正文" required>
            <el-input
              v-model="message"
              type="textarea"
              :rows="3"
              maxlength="1000"
              show-word-limit
              placeholder="输入要发送到教室的提醒内容"
            />
          </el-form-item>
          <el-form-item label="朗读文本（选填，留空则朗读提醒正文；仅对已开启 TTS 的设备生效）">
            <el-input v-model="ttsText" maxlength="1000" placeholder="留空朗读正文" />
          </el-form-item>

          <el-form-item label="发送时机">
            <el-radio-group v-model="sendMode" :disabled="!!editingScheduleId">
              <el-radio value="immediate">立即发送</el-radio>
              <el-radio value="once">定时单次</el-radio>
              <el-radio value="recurring">周期重复</el-radio>
            </el-radio-group>
          </el-form-item>

          <div class="schedule-box">
            <template v-if="sendMode === 'once'">
              <div class="two-col">
                <el-form-item label="发送日期时间">
                  <el-date-picker
                    v-model="scheduledAt"
                    type="datetime"
                    value-format="YYYY-MM-DDTHH:mm:ss"
                    placeholder="选择发送时间"
                    style="width: 100%"
                  />
                </el-form-item>
                <el-form-item label="时区">
                  <el-select v-model="timezone" filterable allow-create style="width: 100%">
                    <el-option v-for="tz in tzList" :key="tz" :label="tz" :value="tz" />
                  </el-select>
                </el-form-item>
              </div>
            </template>

            <template v-if="sendMode === 'recurring'">
              <el-form-item label="重复星期">
                <el-checkbox-group v-model="weekdays">
                  <el-checkbox-button v-for="day in WEEKDAY_OPTIONS" :key="day.value" :value="day.value">
                    {{ day.label }}
                  </el-checkbox-button>
                </el-checkbox-group>
              </el-form-item>
              <div class="two-col">
                <el-form-item label="触发时刻">
                  <el-time-picker
                    v-model="timeOfDay"
                    value-format="HH:mm:ss"
                    placeholder="选择时刻"
                    style="width: 100%"
                  />
                </el-form-item>
                <el-form-item label="时区">
                  <el-select v-model="timezone" filterable allow-create style="width: 100%">
                    <el-option v-for="tz in tzList" :key="tz" :label="tz" :value="tz" />
                  </el-select>
                </el-form-item>
              </div>
              <el-form-item label="结束日期（可选，含当日）">
                <el-date-picker
                  v-model="endDate"
                  type="date"
                  value-format="YYYY-MM-DD"
                  clearable
                  placeholder="不限"
                />
              </el-form-item>
            </template>

            <el-form-item label="有效期（分钟）" class="mb-0">
              <el-input-number v-model="ttlMinutes" :min="1" :max="1440" :precision="0" />
            </el-form-item>
          </div>

          <el-collapse v-if="!editingScheduleId" v-model="extraOpen" class="mt-12">
            <el-collapse-item name="extra" title="同时发送到其他教室或分组（可选，默认仅当前设备）">
              <div class="two-col">
                <el-form-item label="附加教室">
                  <el-select v-model="extraDeviceIds" multiple filterable clearable style="width: 100%">
                    <el-option
                      v-for="device in otherDevices"
                      :key="device.id"
                      :value="device.id"
                      :label="device.name"
                    />
                  </el-select>
                </el-form-item>
                <el-form-item label="附加分组">
                  <el-select v-model="extraGroupIds" multiple filterable clearable style="width: 100%">
                    <el-option
                      v-for="group in availableGroups"
                      :key="group.id"
                      :value="group.id"
                      :label="groupLabel(group)"
                    />
                  </el-select>
                </el-form-item>
              </div>
            </el-collapse-item>
          </el-collapse>
        </el-form>
      </el-tab-pane>

      <el-tab-pane name="settings">
        <template #label>
          提醒设置<span v-if="settingsDirty" class="dirty-dot" aria-label="有未保存修改" />
        </template>

        <el-alert
          v-if="isLegacy"
          type="warning"
          :closable="false"
          class="mb-12"
          title="当前为旧版客户端，设置已提前保存，升级后自动生效；目前发送将自动降级为纯文本托盘通知。"
        />
        <p class="form-hint mt-0">
          仅作用于「{{ deviceName }}」，独立保存；每次发送与周期触发时自动生效。
        </p>

        <el-form v-loading="settingsLoading" label-position="top" :disabled="busy" @submit.prevent>
          <el-divider content-position="left">展示方式</el-divider>
          <el-form-item label="展示位置">
            <el-radio-group v-model="settingsForm.display_mode">
              <el-radio-button
                v-for="item in DISPLAY_MODE_OPTIONS"
                :key="item.value"
                :value="item.value"
              >
                {{ item.label }}
              </el-radio-button>
            </el-radio-group>
          </el-form-item>
          <el-form-item label="停留时长（秒）">
            <el-input-number
              v-model="settingsForm.duration_seconds"
              :min="1"
              :max="300"
              :precision="0"
            />
            <span
              v-if="settingsForm.display_mode === 'fullscreen' && (settingsForm.duration_seconds ?? 0) < 10"
              class="form-hint ml-8"
            >
              全屏提醒建议 10 秒以上
            </span>
          </el-form-item>

          <template v-if="settingsForm.audio">
            <el-divider content-position="left">提示音</el-divider>
            <div class="switch-row">
              <span>播放提示音</span>
              <el-switch v-model="settingsForm.audio.soundEnabled" />
            </div>
            <div v-if="settingsForm.audio.soundEnabled" class="two-col mt-8">
              <el-form-item label="提示音">
                <el-select v-model="settingsForm.audio.sound" style="width: 100%">
                  <el-option
                    v-for="item in SOUND_OPTIONS"
                    :key="item.value"
                    :label="item.label"
                    :value="item.value"
                  />
                </el-select>
              </el-form-item>
              <el-form-item :label="`提示音音量（${settingsForm.audio.soundVolume ?? 80}%）`">
                <el-slider v-model="settingsForm.audio.soundVolume" :min="0" :max="100" />
              </el-form-item>
            </div>

            <el-divider content-position="left">语音播报（TTS）</el-divider>
            <div class="switch-row">
              <span>语音播报</span>
              <el-switch v-model="settingsForm.audio.ttsEnabled" />
            </div>
            <template v-if="settingsForm.audio.ttsEnabled">
              <el-form-item label="播报引擎" class="mt-8">
                <el-radio-group v-model="settingsForm.audio.edgeEnabled">
                  <el-radio :value="true">Edge 在线语音</el-radio>
                  <el-radio :value="false">系统语音</el-radio>
                </el-radio-group>
              </el-form-item>
              <el-form-item v-if="settingsForm.audio.edgeEnabled" label="在线音色">
                <el-select v-model="settingsForm.audio.edgeVoice" style="width: 100%">
                  <el-option
                    v-for="item in EDGE_VOICE_OPTIONS"
                    :key="item.value"
                    :label="item.label"
                    :value="item.value"
                  />
                </el-select>
              </el-form-item>
              <el-form-item v-else label="系统语音名称（留空使用系统默认）">
                <el-input v-model="settingsForm.audio.voice" maxlength="1000" placeholder="留空使用默认" />
              </el-form-item>
              <el-form-item :label="`语音音量（${settingsForm.audio.ttsVolume ?? 80}%）`">
                <el-slider v-model="settingsForm.audio.ttsVolume" :min="0" :max="100" />
              </el-form-item>
              <div class="two-col">
                <el-form-item label="语速（-1～1）">
                  <el-input-number v-model="settingsForm.audio.rate" :min="-1" :max="1" :step="0.1" />
                </el-form-item>
                <el-form-item label="音调（-1～1）">
                  <el-input-number v-model="settingsForm.audio.pitch" :min="-1" :max="1" :step="0.1" />
                </el-form-item>
              </div>
              <p class="form-hint mt-0">Edge TTS 离线或合成超时时自动回退系统语音播报。</p>
            </template>
          </template>
        </el-form>
      </el-tab-pane>

      <el-tab-pane label="周期计划" name="schedules">
        <div v-loading="schedulesLoading">
          <el-empty v-if="!schedules.length" description="暂无涉及此设备的周期提醒" :image-size="60" />
          <article v-for="item in schedules" :key="item.id" class="list-card">
            <div class="list-card-head">
              <div>
                <strong>{{ item.title || item.message.slice(0, 32) }}</strong>
                <span class="muted ml-8">
                  {{ formatWeekdays(item.weekdays) }} {{ item.time_of_day.slice(0, 5) }} ({{ item.timezone }})
                </span>
              </div>
              <el-switch
                :model-value="item.enabled"
                @change="toggleSchedule(item, !!$event)"
              />
            </div>
            <p class="notice-text mt-4 mb-4">{{ item.message }}</p>
            <div class="list-card-foot">
              <span class="form-hint">
                共 {{ item.target_count }} 台设备 · 下次：{{ item.next_run_at ? formatTime(item.next_run_at) : '已结束' }}
                <span v-if="item.end_date"> · 截止 {{ item.end_date }}</span>
              </span>
              <div class="table-actions">
                <el-button link type="primary" @click="editScheduleItem(item)">编辑</el-button>
                <el-button link type="danger" @click="removeSchedule(item)">删除</el-button>
              </div>
            </div>
          </article>
        </div>
      </el-tab-pane>

      <el-tab-pane label="发送记录" name="history">
        <div v-loading="historyLoading">
          <el-empty v-if="!history.length" description="暂无发送到此设备的提醒记录" :image-size="60" />
          <article v-for="item in history" :key="item.id" class="list-card">
            <div class="list-card-head">
              <div class="head-tags">
                <el-tag size="small" type="info">{{ reminderSendModeLabel(item.send_mode) }}</el-tag>
                <strong>{{ item.title || item.message.slice(0, 30) }}</strong>
                <template v-if="currentDeviceDelivery(item)">
                  <el-tag
                    size="small"
                    :type="reminderDeliveryTagType(currentDeviceDelivery(item)!.status)"
                  >
                    {{ reminderDeliveryStatusLabel(currentDeviceDelivery(item)!.status) }}
                  </el-tag>
                  <el-tag
                    v-if="currentDeviceDelivery(item)!.mode === 'legacy'"
                    size="small"
                    type="warning"
                  >
                    已降级
                  </el-tag>
                </template>
              </div>
              <span class="muted">{{ formatTime(item.created_at) }}</span>
            </div>
            <p class="notice-text mt-4 mb-4">{{ item.message }}</p>
            <p v-if="currentDeviceDelivery(item)" class="form-hint mt-0 mb-4">
              快照：{{ summarizeReminderConfig(currentDeviceDelivery(item)!.settings_snapshot) }}
              <span v-if="currentDeviceDelivery(item)!.reason">
                · {{ currentDeviceDelivery(item)!.reason }}
              </span>
            </p>
            <div class="list-card-foot">
              <span class="form-hint">
                生效 {{ item.counts.applied ?? 0 }} · 待处理
                {{ (item.counts.pending ?? 0) + (item.counts.delivered ?? 0) }} ·
                失败/过期 {{ (item.counts.failed ?? 0) + (item.counts.expired ?? 0) }}
              </span>
              <div class="table-actions">
                <el-button
                  v-if="currentDeviceDelivery(item)?.status === 'pending' && !currentDeviceDelivery(item)?.dispatched_at"
                  link
                  type="danger"
                  @click="cancelReminderItem(item)"
                >
                  取消未下发
                </el-button>
                <el-button link type="primary" @click="reuseReminder(item)">复用重发</el-button>
              </div>
            </div>
          </article>
          <el-pagination
            v-if="historyTotal > 10"
            v-model:current-page="historyPage"
            :total="historyTotal"
            :page-size="10"
            layout="prev,pager,next,total"
            @current-change="loadHistory"
          />
        </div>
      </el-tab-pane>
    </el-tabs>

    <template #footer>
      <template v-if="preview && pendingRequest">
        <el-button :disabled="busy" @click="preview = undefined">返回修改</el-button>
        <el-button type="primary" :loading="busy" @click="submitSend">确认发送</el-button>
      </template>
      <template v-else-if="tab === 'send'">
        <el-button :disabled="busy" @click="handleClose(() => (open = false))">取消</el-button>
        <el-button type="primary" :loading="busy" :disabled="!canPreview" @click="preparePreview">
          {{ editingScheduleId ? '保存周期计划' : '预览发送' }}
        </el-button>
      </template>
      <template v-else-if="tab === 'settings'">
        <el-button :disabled="busy" @click="resetSettingsToDefault">恢复默认</el-button>
        <el-button :disabled="busy" @click="openCopyModal">应用到其他设备…</el-button>
        <el-button
          type="primary"
          :loading="busy"
          :disabled="!settingsDirty"
          @click="saveDeviceSettings"
        >
          保存设置
        </el-button>
      </template>
      <template v-else>
        <el-button @click="handleClose(() => (open = false))">关闭</el-button>
      </template>
    </template>
  </el-dialog>

  <el-dialog
    v-model="copyOpen"
    title="应用提醒设置到其他设备"
    width="min(500px, 95vw)"
    append-to-body
    :close-on-click-modal="!copyBusy"
  >
    <p class="form-hint mt-0">将当前表单中的展示、提示音和 TTS 设置复制到目标设备；复制后各设备仍保持独立可改。</p>
    <el-form label-position="top">
      <el-form-item label="目标教室">
        <el-select v-model="copyDeviceIds" multiple filterable clearable style="width: 100%">
          <el-option
            v-for="device in otherDevices"
            :key="device.id"
            :value="device.id"
            :label="device.name"
          />
        </el-select>
      </el-form-item>
      <el-form-item label="目标分组">
        <el-select v-model="copyGroupIds" multiple filterable clearable style="width: 100%">
          <el-option
            v-for="group in availableGroups"
            :key="group.id"
            :value="group.id"
            :label="groupLabel(group)"
          />
        </el-select>
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button :disabled="copyBusy" @click="copyOpen = false">取消</el-button>
      <el-button
        type="primary"
        :loading="copyBusy"
        :disabled="!copyDeviceIds.length && !copyGroupIds.length"
        @click="applyToOthers"
      >
        确认复制
      </el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.reminder-dialog-header {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.summary-strip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 14px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
  font-size: 13px;
}
.summary-strip.warning {
  background: var(--el-color-warning-light-9);
  color: var(--el-color-warning-dark-2);
}
.schedule-box {
  padding: 12px 14px;
  border-radius: 8px;
  border: 1px solid var(--el-border-color-lighter);
}
.two-col {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 16px;
}
.switch-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.dirty-dot {
  display: inline-block;
  width: 6px;
  height: 6px;
  margin-left: 4px;
  border-radius: 50%;
  background: var(--el-color-warning);
  vertical-align: middle;
}
.preview-summary {
  padding: 12px 14px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
  margin-bottom: 12px;
}
.preview-device-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 6px 12px;
  padding: 8px 10px;
  border-bottom: 1px solid var(--el-border-color-lighter);
  font-size: 13px;
}
.preview-device-row.downgraded {
  background: var(--el-color-warning-light-9);
}
.list-card {
  padding: 12px 14px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  margin-bottom: 10px;
}
.list-card-head,
.list-card-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
}
.head-tags {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}
.notice-text {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.mb-0 { margin-bottom: 0; }
.mb-4 { margin-bottom: 4px; }
.mb-12 { margin-bottom: 12px; }
.mt-0 { margin-top: 0; }
.mt-4 { margin-top: 4px; }
.mt-8 { margin-top: 8px; }
.mt-12 { margin-top: 12px; }
.ml-6 { margin-left: 6px; }
.ml-8 { margin-left: 8px; }
@media (max-width: 600px) {
  .two-col {
    grid-template-columns: minmax(0, 1fr);
  }
  .summary-strip {
    flex-wrap: wrap;
    gap: 6px 10px;
    padding: 8px 10px;
  }
  .schedule-box,
  .preview-summary,
  .list-card {
    padding: 10px;
  }
}
</style>
