<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { all, get, request } from '../api'
import type { Device, Group, MarketSelection } from '../types'
import { groupLabel } from '../sharing'
import { operationStatusLabel } from '../types'
import {
  WEEKDAY_OPTIONS,
  browserTimezone,
  browserUtcOffset,
  summarizeReminderConfig,
  timezoneOptions,
} from '../reminderAudio'
import type {
  OperationPreview,
  OperationRequest,
  OperationView,
  RemoteReminderPreferencesView,
  RemoteReminderPreview,
  RemoteReminderRequest,
} from '../wire'
import MarketReleasePicker from './MarketReleasePicker.vue'

const open = defineModel<boolean>({ required: true })
defineProps<{ groups: Group[] }>()
const actionLabels = {
  notify: '发送提醒',
  restart_app: '重启应用',
  shutdown_system: '关闭 Windows',
  restart_system: '重启 Windows',
  update_app: '远程更新',
  install_plugin: '远程安装插件',
}
const action = ref<keyof typeof actionLabels>('notify')
const group = ref('')
const choices = ref<(keyof typeof actionLabels)[]>([])
watch(group, async (id, _, onCleanup) => {
  choices.value = []
  error.value = ''
  if (!id) return
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  try {
    const devices = await all<Device>('/devices?revoked=false&group_id=' + id, {
      signal: controller.signal,
      reportError: false,
    })
    if (controller.signal.aborted) return
    choices.value = (Object.keys(actionLabels) as (keyof typeof actionLabels)[]).filter((key) =>
      devices.some((device) => device.permissions.includes(key)),
    )
    if (!choices.value.length) error.value = '分组内没有可运维的教室，或你没有相关权限。'
    else action.value = choices.value[0]
  } catch (reason) {
    if (!controller.signal.aborted)
      error.value = reason instanceof Error ? reason.message : '无法加载设备权限'
  }
})

// Reminder form state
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
const tzList = computed(() => timezoneOptions())
const reminderPreview = ref<RemoteReminderPreview>()
const reminderPrepared = ref<RemoteReminderRequest>()
const reminderRequestId = ref('')
const reminderSubmitted = ref(false)

const pluginSelection = ref<MarketSelection>()
const busy = ref(false)
const error = ref('')
const prepared = ref<OperationRequest>()
type Target = { device: Device; reply?: OperationPreview; id: string; issue?: string; task?: OperationView }
const targets = ref<Target[]>([])
const canSubmit = computed(() => targets.value.some((target) => target.reply && !target.task))
const activeTasks = computed(() =>
  targets.value.filter(
    ({ task }) =>
      task &&
      ((task.action === 'update_app' && (task.status === 'pending' || task.status === 'updating')) ||
        (task.action === 'install_plugin' && (task.status === 'pending' || task.status === 'blocked'))),
  ),
)
const previewDisabled = computed(() => {
  if (!group.value || !choices.value.length) return true
  if (action.value === 'notify') {
    if (!message.value.trim()) return true
    if (sendMode.value === 'once' && !scheduledAt.value) return true
    if (sendMode.value === 'recurring' && (!timeOfDay.value || !weekdays.value.length)) return true
  }
  if (action.value === 'install_plugin' && !pluginSelection.value) return true
  return false
})

watch(open, async (value) => {
  if (!value) {
    group.value = ''
    targets.value = []
    prepared.value = undefined
    reminderPreview.value = undefined
    reminderPrepared.value = undefined
    reminderSubmitted.value = false
    error.value = ''
    title.value = ''
    message.value = ''
    ttsText.value = ''
    scheduledAt.value = ''
    endDate.value = ''
    sendMode.value = 'immediate'
    pluginSelection.value = undefined
    return
  }
  try {
    const data = await get<RemoteReminderPreferencesView>('/reminders/preferences', { background: true })
    const prefs = data.preferences
    if (!prefs) return
    if (prefs.title) title.value = prefs.title
    if (prefs.message) message.value = prefs.message
    if (prefs.tts_text) ttsText.value = prefs.tts_text
    if (prefs.ttl_minutes) ttlMinutes.value = prefs.ttl_minutes
    if (prefs.timezone) timezone.value = prefs.timezone
    if (prefs.time_of_day) timeOfDay.value = prefs.time_of_day
    if (prefs.weekdays?.length) weekdays.value = [...prefs.weekdays]
  } catch {
    /* Optional preference hydration. */
  }
})

async function withTargets<T>(items: T[], act: (item: T) => Promise<void>) {
  for (let index = 0; index < items.length; index += 6)
    await Promise.all(items.slice(index, index + 6).map(act))
}

async function previewReminder() {
  const payload: RemoteReminderRequest = {
    title: title.value.trim(),
    message: message.value.trim(),
    tts_text: ttsText.value.trim(),
    ttl_minutes: ttlMinutes.value,
    send_mode: sendMode.value,
    group_ids: [group.value],
  }
  if (sendMode.value === 'once') {
    payload.schedule = {
      timezone: timezone.value,
      utc_offset: browserUtcOffset(),
      scheduled_at: scheduledAt.value,
    }
  } else if (sendMode.value === 'recurring') {
    const sortedDays = [...weekdays.value].sort((a, b) => a - b)
    payload.schedule = {
      timezone: timezone.value,
      utc_offset: browserUtcOffset(),
      time_of_day: timeOfDay.value,
      weekdays: sortedDays as [number, ...number[]],
      ...(endDate.value ? { end_date: endDate.value } : {}),
    }
  }
  reminderPreview.value = await request<RemoteReminderPreview>('/reminders/preview', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
  reminderPrepared.value = payload
  reminderRequestId.value = crypto.randomUUID().replaceAll('-', '')
  reminderSubmitted.value = false
}

async function preview() {
  busy.value = true
  error.value = ''
  try {
    if (action.value === 'notify') {
      await previewReminder()
      return
    }
    const body: OperationRequest = {
      action: action.value,
      ...(action.value === 'install_plugin' && pluginSelection.value
        ? {
            plugin: {
              plugin_id: pluginSelection.value.pluginId,
              release_id: pluginSelection.value.release.id,
            },
          }
        : {}),
    }
    const devices = await all<Device>(`/devices?revoked=false&group_id=${encodeURIComponent(group.value)}`)
    if (!devices.length) throw new Error('该分组没有已连接的设备')
    if (devices.length > 1000) throw new Error('每次最多选择 1000 台设备')
    targets.value = devices.map((device) => ({ device, id: crypto.randomUUID().replaceAll('-', '') }))
    prepared.value = body
    await withTargets(targets.value, async (target) => {
      if (!target.device.permissions.includes(body.action)) {
        target.issue = '没有此操作权限'
        return
      }
      try {
        target.reply = await request<OperationPreview>(`/devices/${target.device.id}/operations/preview`, {
          method: 'POST',
          body: JSON.stringify(body),
          background: true,
        })
      } catch (reason) {
        target.issue = reason instanceof Error ? reason.message : '无法预览'
      }
    })
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : '无法加载组内设备'
  } finally {
    busy.value = false
  }
}

async function submitReminder() {
  if (!reminderPreview.value || !reminderPrepared.value) return
  busy.value = true
  error.value = ''
  try {
    const endpoint = reminderPrepared.value.send_mode === 'recurring' ? '/reminders/schedules' : '/reminders'
    await request(endpoint, {
      method: 'POST',
      body: JSON.stringify({
        request_id: reminderRequestId.value,
        preview_token: reminderPreview.value.preview_token,
        reminder: reminderPrepared.value,
      }),
    })
    reminderSubmitted.value = true
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : '提交失败'
  } finally {
    busy.value = false
  }
}

async function submit() {
  if (reminderPrepared.value) {
    await submitReminder()
    return
  }
  if (!prepared.value) return
  busy.value = true
  try {
    await withTargets(
      targets.value.filter((item) => item.reply && !item.task),
      async (target) => {
        try {
          target.task = await request<OperationView>(`/devices/${target.device.id}/operations`, {
            method: 'POST',
            background: true,
            body: JSON.stringify({
              request_id: target.id,
              preview_token: target.reply?.preview_token,
              operation: prepared.value,
            }),
          })
          target.issue = undefined
        } catch (reason) {
          target.issue = reason instanceof Error ? reason.message : '提交失败'
        }
      },
    )
  } finally {
    busy.value = false
  }
}

async function refreshResults() {
  busy.value = true
  try {
    await withTargets(activeTasks.value, async (target) => {
      if (!target.task) return
      try {
        target.task = await request<OperationView>(
          `/devices/${target.device.id}/operations/${target.task.id}`,
          { background: true },
        )
        target.issue = undefined
      } catch (reason) {
        target.issue = reason instanceof Error ? reason.message : '无法刷新设备结果'
      }
    })
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <el-dialog
    v-model="open"
    title="分组运维"
    width="min(680px, 95vw)"
    :close-on-click-modal="!busy"
    :close-on-press-escape="!busy"
    :show-close="!busy"
  >
    <el-alert v-if="error" :title="error" type="error" :closable="false" class="mb-12" />
    <el-form v-if="!prepared && !reminderPrepared" label-position="top" :disabled="busy">
      <el-form-item label="教室分组">
        <el-select v-model="group">
          <el-option v-for="item in groups" :key="item.id" :value="item.id" :label="groupLabel(item)" />
        </el-select>
      </el-form-item>
      <el-form-item v-if="choices.length" label="操作">
        <el-select v-model="action">
          <el-option v-for="value in choices" :key="value" :value="value" :label="actionLabels[value]" />
        </el-select>
      </el-form-item>
      <template v-if="choices.length && action === 'notify'">
        <p class="form-hint">群发时会按组内每台设备各自保存的提醒设置下发；旧版客户端自动降级为纯文本托盘通知。</p>
        <el-form-item label="标题（选填）">
          <el-input v-model="title" maxlength="100" />
        </el-form-item>
        <el-form-item label="提醒正文">
          <el-input v-model="message" type="textarea" maxlength="1000" show-word-limit />
        </el-form-item>
        <el-form-item label="朗读文本（选填，留空朗读正文）">
          <el-input v-model="ttsText" maxlength="1000" />
        </el-form-item>
        <el-form-item label="发送时机">
          <el-radio-group v-model="sendMode">
            <el-radio value="immediate">立即发送</el-radio>
            <el-radio value="once">定时单次</el-radio>
            <el-radio value="recurring">周期重复</el-radio>
          </el-radio-group>
        </el-form-item>
        <template v-if="sendMode === 'once'">
          <el-form-item label="发送日期时间">
            <el-date-picker
              v-model="scheduledAt"
              type="datetime"
              value-format="YYYY-MM-DDTHH:mm:ss"
              placeholder="选择时间"
            />
          </el-form-item>
          <el-form-item label="时区">
            <el-select v-model="timezone" filterable allow-create>
              <el-option v-for="tz in tzList" :key="tz" :label="tz" :value="tz" />
            </el-select>
          </el-form-item>
        </template>
        <template v-if="sendMode === 'recurring'">
          <el-form-item label="重复星期">
            <el-checkbox-group v-model="weekdays">
              <el-checkbox-button v-for="day in WEEKDAY_OPTIONS" :key="day.value" :value="day.value">
                {{ day.label }}
              </el-checkbox-button>
            </el-checkbox-group>
          </el-form-item>
          <el-form-item label="触发时刻">
            <el-time-picker v-model="timeOfDay" value-format="HH:mm:ss" />
          </el-form-item>
          <el-form-item label="时区">
            <el-select v-model="timezone" filterable allow-create>
              <el-option v-for="tz in tzList" :key="tz" :label="tz" :value="tz" />
            </el-select>
          </el-form-item>
          <el-form-item label="结束日期（可选）">
            <el-date-picker v-model="endDate" type="date" value-format="YYYY-MM-DD" clearable />
          </el-form-item>
        </template>
        <el-form-item label="有效期（分钟）">
          <el-input-number v-model="ttlMinutes" :min="1" :max="1440" :precision="0" />
        </el-form-item>
      </template>
      <el-form-item v-if="choices.length && action === 'install_plugin'" label="市场发布">
        <MarketReleasePicker v-model="pluginSelection" />
      </el-form-item>
    </el-form>
    <template v-else-if="reminderPrepared && reminderPreview">
      <h3>发送提醒</h3>
      <p v-if="reminderPrepared.title"><strong>{{ reminderPrepared.title }}</strong></p>
      <p style="white-space: pre-wrap; overflow-wrap: anywhere">{{ reminderPrepared.message }}</p>
      <el-alert
        v-if="reminderSubmitted"
        type="success"
        :closable="false"
        class="mb-12"
        title="已提交，可在各教室详情的「发送提醒 → 发送记录／周期计划」中查看状态。"
      />
      <el-table
        :data="[
          ...reminderPreview.devices.map((d) => ({
            name: d.name,
            mode: '完整模式',
            detail: summarizeReminderConfig(d.config),
          })),
          ...reminderPreview.downgraded.map((d) => ({
            name: d.name,
            mode: '自动降级',
            detail: d.reason,
          })),
        ]"
        max-height="320"
      >
        <el-table-column prop="name" label="设备" min-width="140" />
        <el-table-column prop="mode" label="模式" width="100" />
        <el-table-column prop="detail" label="生效配置／说明" min-width="220" />
      </el-table>
    </template>
    <template v-else-if="prepared">
      <h3>{{ actionLabels[action] }}</h3>
      <p v-if="action === 'update_app'">
        设备发现新版本后会尝试安装并重启应用。Windows 可能要求在设备上授权。
      </p>
      <p v-if="action === 'install_plugin'">
        {{ prepared.plugin?.plugin_id }} · {{ pluginSelection?.release.version }}
      </p>
      <el-table :data="targets" max-height="360">
        <el-table-column label="设备">
          <template #default="{ row }">
            <router-link
              v-if="row.task?.action === 'update_app' || row.task?.action === 'install_plugin'"
              :to="`/devices/${row.device.id}`"
              class="text-link"
              >{{ row.device.name }}</router-link
            >
            <span v-else>{{ row.device.name }}</span>
          </template>
        </el-table-column>
        <el-table-column label="结果">
          <template #default="{ row }">
            <template v-if="row.task?.action === 'update_app' || row.task?.action === 'install_plugin'">
              {{ operationStatusLabel(row.task) }}
              <span v-if="row.task.target_build">
                · Build {{ row.task.installed_build ?? row.task.target_build }}</span
              >
              <div v-if="row.task.reason">{{ row.task.reason }}</div>
              <div v-if="row.issue">{{ row.issue }}</div>
            </template>
            <template v-else>
              {{ row.task ? '已提交，待设备回执' : row.issue || (row.reply ? '待确认' : '正在检查') }}
            </template>
          </template>
        </el-table-column>
      </el-table>
    </template>
    <template #footer>
      <el-button :disabled="busy" @click="open = false">关闭</el-button>
      <el-button
        v-if="reminderPrepared && !reminderSubmitted"
        :disabled="busy"
        @click="reminderPrepared = undefined; reminderPreview = undefined"
      >
        返回修改
      </el-button>
      <el-button v-if="activeTasks.length" :disabled="busy" @click="refreshResults">刷新任务结果</el-button>
      <el-button
        v-if="!prepared && !reminderPrepared"
        type="primary"
        :loading="busy"
        :disabled="previewDisabled"
        @click="preview"
      >
        核对目标
      </el-button>
      <el-button
        v-else-if="reminderPrepared && !reminderSubmitted"
        type="primary"
        :loading="busy"
        @click="submit"
      >
        确认提交
      </el-button>
      <el-button
        v-else-if="prepared"
        type="primary"
        :disabled="!canSubmit"
        :loading="busy"
        @click="submit"
      >
        提交可用目标
      </el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.mb-12 {
  margin-bottom: 12px;
}
</style>
