<script setup lang="ts">
import { riskLabels } from '../automation'
import { computed, ref, watch } from 'vue'
import { Calendar, Camera, Download, Grid, Operation, SwitchButton, VideoPlay } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { get, post } from '../api'
import { operationActionLabels, type MarketSelection } from '../types'
import { scheduleActions, type Permission } from '../sharing'
import { weekdayName } from '../profile'
import type {
  DatePoint,
  DatePreviewView,
  OperationRequest,
  OperationPreview,
  DeviceOperationsView,
} from '../wire'
import DeviceScreen from './DeviceScreen.vue'
import MarketReleasePicker from './MarketReleasePicker.vue'

const props = defineProps<{
  deviceId: string
  permissions: Permission[]
  data: DeviceOperationsView
  online: boolean
  revoked: boolean
}>()
const emit = defineEmits<{ refresh: [] }>()
const panelTitles = {
  automation: '执行自动化',
  schedule: '临时调课',
  remote: '远程操作',
  screen: '设备截屏',
  update: '应用更新',
  plugin: '远程安装插件',
  power: 'Windows 电源',
}
const can = (p: Permission) => props.permissions.includes(p)
const scheduleOptions = computed(() => scheduleActions.filter(can))
const telemetry = computed(() => props.data.telemetry)
const updateInProgress = computed(() =>
  props.data.operations.some(
    (task) => task.action === 'update_app' && (task.status === 'pending' || task.status === 'updating'),
  ),
)
const timetable = computed(() => telemetry.value?.calendar?.profile)
const path = computed(() => `/devices/${props.deviceId}`)
const today = computed(() => {
  try {
    return new Intl.DateTimeFormat('sv-SE', { timeZone: telemetry.value?.timezone || undefined }).format(
      new Date(),
    )
  } catch {
    return new Intl.DateTimeFormat('sv-SE').format(new Date())
  }
})
const first = ref<DatePoint>({ date: '', week_id: '' })
const second = ref<DatePoint>({ date: '', week_id: '' })
const action = ref<OperationRequest['action']>(scheduleOptions.value[0] ?? 'restore')
const sourceWeek = ref('')
const weekday = ref<number>()
const subject = ref('')
const message = ref('')
const pluginSelection = ref<MarketSelection>()
const firstDay = ref<DatePreviewView>()
const secondDay = ref<DatePreviewView>()
const preview = ref<OperationPreview>()
const confirmRisk = ref(false)
const request = ref<OperationRequest>()
const requestId = ref('')
const busy = ref(false)
const panel = ref<keyof typeof panelTitles>('schedule')
const panelOpen = ref(false)
const error = ref('')
const dateError = ref('')
const calendarBusy = ref(false)
const operatedDays = computed(() => (action.value === 'swap' ? [first, second] : [first]))
const selectedSource = computed(() => timetable.value?.schedules.find((week) => week.id === sourceWeek.value))
const courses = (index: number) => (index ? secondDay.value : firstDay.value)?.classes ?? []
const dateResult = (index: number) => (index ? secondDay.value : firstDay.value)
const showSchedule = computed(
  () => panelOpen.value && panel.value === 'schedule' && !props.revoked && !!timetable.value,
)

function resetPreview() {
  preview.value = undefined
  error.value = ''
}

function openPanel(section: keyof typeof panelTitles) {
  resetPreview()
  pluginSelection.value = undefined
  panel.value = section
  panelOpen.value = true
}

function closePanel(done: () => void) {
  if (!busy.value) done()
}

watch(
  today,
  (date) => {
    if (!first.value.date) first.value.date = date
    if (!second.value.date) second.value.date = date
  },
  { immediate: true },
)

watch(sourceWeek, () => {
  weekday.value = undefined
})
watch(
  [first, second, action, sourceWeek, weekday, subject, message],
  () => {
    preview.value = undefined
  },
  { deep: true },
)

watch(
  [
    () => first.value.date,
    () => first.value.week_id,
    () => second.value.date,
    () => second.value.week_id,
    () => props.data.reported_at,
    action,
    showSchedule,
  ],
  async (_, previous, onCleanup) => {
    if (!showSchedule.value) return
    const controller = new AbortController()
    onCleanup(() => controller.abort())
    if (previous?.[0] !== first.value.date || previous?.[1] !== first.value.week_id)
      first.value.period = undefined
    if (previous?.[2] !== second.value.date || previous?.[3] !== second.value.week_id)
      second.value.period = undefined
    calendarBusy.value = true
    dateError.value = ''
    const fetchDay = (point: DatePoint) =>
      point.date
        ? get<DatePreviewView>(
            `${path.value}/calendar?${new URLSearchParams({
              date: point.date,
              schedule_id: point.week_id ?? '',
            })}`,
            { signal: controller.signal, reportError: false },
          )
        : Promise.resolve(undefined)
    try {
      const [a, b] = await Promise.all([
        fetchDay(first.value),
        action.value === 'swap' ? fetchDay(second.value) : Promise.resolve(undefined),
      ])
      if (!controller.signal.aborted) [firstDay.value, secondDay.value] = [a, b]
    } catch (reason) {
      if (!controller.signal.aborted)
        dateError.value = reason instanceof Error ? reason.message : '课表加载失败'
    } finally {
      if (!controller.signal.aborted) calendarBusy.value = false
    }
  },
)

async function prepare(operation: OperationRequest) {
  busy.value = true
  resetPreview()
  try {
    request.value = operation
    confirmRisk.value = false
    preview.value = await post<OperationPreview>(`${path.value}/operations/preview`, operation)
    requestId.value = crypto.randomUUID().replaceAll('-', '')
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : '预览失败'
  } finally {
    busy.value = false
  }
}

function previewSchedule() {
  return prepare({
    action: action.value,
    first: { ...first.value },
    ...(action.value === 'swap' ? { second: { ...second.value } } : {}),
    ...(action.value === 'reschedule'
      ? { source_week: sourceWeek.value, source_weekday: weekday.value }
      : {}),
    ...(action.value === 'substitute' ? { subject: subject.value } : {}),
  })
}

async function submit() {
  if (!preview.value || !request.value) return
  busy.value = true
  error.value = ''
  try {
    await post(`${path.value}/operations`, {
      request_id: requestId.value,
      preview_token: preview.value.preview_token,
      confirm_risk: confirmRisk.value,
      operation: request.value,
    })
    panelOpen.value = false
    ElMessage.success('已提交，等待设备回执')
    emit('refresh')
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : '提交失败'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <el-button
    v-if="!revoked && can('view_calendar')"
    :disabled="!timetable"
    :icon="Calendar"
    aria-haspopup="dialog"
    @click="openPanel('schedule')"
  >
    {{ scheduleOptions.length ? panelTitles.schedule : '查看课表' }}
  </el-button>
  <el-button
    v-if="!revoked && (can('notify') || can('restart_app') || can('activate_cloud'))"
    :disabled="!telemetry"
    :icon="Operation"
    aria-haspopup="dialog"
    @click="openPanel('remote')"
  >
    {{ panelTitles.remote }}
  </el-button>
  <template v-if="!revoked">
    <el-button
      v-if="can('run_rule')"
      :disabled="!online"
      :icon="VideoPlay"
      aria-haspopup="dialog"
      @click="openPanel('automation')"
    >
      {{ panelTitles.automation }}
    </el-button>
    <el-button v-if="can('screen')" :icon="Camera" aria-haspopup="dialog" @click="openPanel('screen')">
      {{ panelTitles.screen }}
    </el-button>
    <el-button v-if="can('update_app')" :icon="Download" aria-haspopup="dialog" @click="openPanel('update')">
      {{ panelTitles.update }}
    </el-button>
    <el-button v-if="can('install_plugin')" :icon="Grid" aria-haspopup="dialog" @click="openPanel('plugin')">
      {{ panelTitles.plugin }}
    </el-button>
    <el-button
      v-if="can('shutdown_system') || can('restart_system')"
      :icon="SwitchButton"
      aria-haspopup="dialog"
      @click="openPanel('power')"
    >
      {{ panelTitles.power }}
    </el-button>
  </template>
  <el-dialog
    v-model="panelOpen"
    :title="
      preview && request && !revoked
        ? `确认${operationActionLabels[request.action]}`
        : panel === 'schedule' && !scheduleOptions.length
          ? '查看课表'
          : panelTitles[panel]
    "
    :width="panel === 'screen' ? '900px' : '640px'"
    :before-close="closePanel"
    :close-on-click-modal="false"
    append-to-body
    destroy-on-close
  >
    <el-alert v-if="error" :title="error" type="error" :closable="false" role="alert" />
    <template v-if="preview && request && !revoked">
      <template v-if="preview.rule">
        <h3>{{ preview.rule.name }}</h3>
        <p>仅在当前设备执行一次，操作会立即生效。</p>
        <el-checkbox v-if="preview.rule.risks.length" v-model="confirmRisk">
          已确认高风险动作 {{ riskLabels(preview.rule.risks) }}
        </el-checkbox>
      </template>
      <p v-if="request.action === 'notify'" class="notice-message">{{ request.message }}</p>
      <p v-if="request.action === 'update_app'">
        设备会从 Autobuild 检查更新。有新版本时会下载、校验并尝试安装，安装后重启应用。Windows
        可能要求在设备上授权。
      </p>
      <p v-if="request.action === 'install_plugin'">
        设备将静默安装 {{ request.plugin?.plugin_id }} · {{ pluginSelection?.release.version }}。
      </p>
      <div v-for="change in preview.changes" :key="change.date" class="preview-week">
        <h3>{{ change.date }}</h3>
        <p v-for="(version, index) in [change.before, change.after]" :key="index">
          {{ index ? '修改后' : '修改前' }} ·
          {{
            version.classes.map((course) => `${course.startTime.slice(0, 5)} ${course.subject}`).join('、') ||
            '当天无课程'
          }}
        </p>
      </div>
    </template>
    <template v-else-if="panel === 'automation' && !revoked">
      <p class="form-hint">仅显示当前云端档案中已启用且与发布版本一致的规则。</p>
      <el-empty v-if="!data.rules?.length" description="暂无可执行规则，请确认设备已同步并启用云端档案" />
      <div v-for="rule in data.rules" :key="rule.id" class="client-setting-row">
        <span
          >{{ rule.name }} <small v-if="rule.risks.length">高风险 · {{ riskLabels(rule.risks) }}</small></span
        >
        <el-button
          :disabled="busy || !online || (!!rule.risks.length && !can('publish_risky'))"
          @click="prepare({ action: 'run_rule', rule_id: rule.id })"
          >预览执行</el-button
        >
      </div>
    </template>
    <template v-else-if="panel === 'plugin' && !revoked">
      <p v-if="!data.plugin_install_available" class="form-hint">
        {{
          online ? '请在设备的集控设置中开启市场静默安装，并等待设备同步。' : '设备上线后可核对静默安装授权。'
        }}
      </p>
      <template v-else>
        <MarketReleasePicker v-model="pluginSelection" />
        <el-button
          :disabled="busy || !pluginSelection"
          @click="
            pluginSelection &&
            prepare({
              action: 'install_plugin',
              plugin: { plugin_id: pluginSelection.pluginId, release_id: pluginSelection.release.id },
            })
          "
          >核对安装任务</el-button
        >
      </template>
    </template>
    <template v-else-if="panel === 'update' && !revoked">
      <p v-if="telemetry?.software_update">
        Build {{ telemetry.software_update.build_number }} · 自动更新
        {{ telemetry.software_update.automatic_updates ? '开启' : '关闭' }}
      </p>
      <p v-if="!data.update_available" class="form-hint">
        {{ online ? '等待设备上报远程更新能力。' : '设备离线，上线后可发起远程更新。' }}
      </p>
      <p v-else-if="updateInProgress" class="form-hint">设备已有未完成的更新任务。</p>
      <el-button
        :disabled="busy || !data.update_available || updateInProgress"
        @click="prepare({ action: 'update_app' })"
      >
        准备远程更新
      </el-button>
    </template>
    <template v-else-if="panel === 'schedule' && !revoked && timetable">
      <p>{{ timetable.name }} · {{ telemetry?.cloud_profile_active ? '云端档案' : '本地档案' }}</p>
      <p v-if="!online" class="form-hint">
        设备离线，当前显示最后一次上报的课表。教室重新联网后会核对并执行。
      </p>
      <el-alert v-if="dateError" :title="dateError" type="error" :closable="false" />
      <el-form class="schedule-form" label-position="top" :disabled="busy" @submit.prevent>
        <el-form-item v-if="scheduleOptions.length" label="操作">
          <el-select v-model="action" aria-label="调课操作">
            <el-option
              v-for="item in scheduleOptions"
              :key="item"
              :value="item"
              :label="operationActionLabels[item]"
            />
          </el-select>
        </el-form-item>
        <el-form-item
          v-for="(point, index) in operatedDays"
          :key="index"
          :label="index ? '第二个日期与节次' : '目标日期与课表'"
        >
          <el-date-picker v-model="point.value.date" value-format="YYYY-MM-DD" :clearable="false" />
          <el-select v-model="point.value.week_id" aria-label="来源周课表">
            <el-option value="" label="按日期自动匹配" />
            <el-option
              v-for="week in timetable.schedules"
              :key="week.id"
              :value="week.id"
              :label="week.name"
            />
          </el-select>
          <el-select
            v-if="action === 'swap' || action === 'substitute'"
            v-model="point.value.period"
            aria-label="节次"
          >
            <el-option
              v-for="(course, i) in courses(index)"
              :key="i"
              :value="i"
              :label="`${String(course.startTime).slice(0, 5)} ${course.subject}`"
            />
          </el-select>
          <p class="form-hint">
            {{
              dateResult(index)?.error ||
              courses(index)
                .map((course) => `${String(course.startTime).slice(0, 5)} ${course.subject}`)
                .join('、') ||
              '当天无课程'
            }}
          </p>
        </el-form-item>
        <el-form-item v-if="action === 'reschedule'" label="采用哪一天的课表">
          <el-select v-model="sourceWeek" aria-label="调休来源周课表">
            <el-option
              v-for="week in timetable.schedules"
              :key="week.id"
              :value="week.id"
              :label="week.name"
            />
          </el-select>
          <el-select v-model="weekday" aria-label="调休来源星期">
            <el-option
              v-for="day in selectedSource?.daySchedules"
              :key="day.enableDay"
              :value="day.enableDay"
              :label="weekdayName(day.enableDay)"
            />
          </el-select>
        </el-form-item>
        <el-form-item v-if="action === 'substitute'" label="代课科目">
          <el-select v-model="subject" filterable>
            <el-option
              v-for="item in timetable.subjects"
              :key="item.name"
              :value="item.name"
              :label="item.name"
            />
          </el-select>
        </el-form-item>
        <el-button v-if="scheduleOptions.length" :disabled="calendarBusy" @click="previewSchedule"
          >预览调课</el-button
        >
      </el-form>
    </template>
    <template v-else-if="panel === 'remote' && !revoked && telemetry">
      <el-form label-position="top" @submit.prevent>
        <el-form-item v-if="can('notify')" label="教室通知">
          <el-input
            v-model="message"
            maxlength="1000"
            aria-label="教室通知"
            placeholder="输入教室通知"
            :disabled="busy"
          />
        </el-form-item>
      </el-form>
      <div class="table-actions">
        <el-button
          v-if="can('notify')"
          :disabled="busy || !message.trim()"
          @click="prepare({ action: 'notify', message })"
        >
          准备发送通知
        </el-button>
        <el-button v-if="can('restart_app')" :disabled="busy" @click="prepare({ action: 'restart_app' })"
          >准备重启应用</el-button
        >
        <el-button
          v-if="can('activate_cloud')"
          :disabled="busy || telemetry.cloud_profile_active"
          @click="prepare({ action: 'activate_cloud' })"
        >
          切换到云端档案
        </el-button>
      </div>
    </template>
    <template v-else-if="panel === 'power' && !revoked">
      <div class="table-actions">
        <el-button
          v-if="can('shutdown_system')"
          :disabled="busy || !data.power_available"
          @click="prepare({ action: 'shutdown_system' })"
        >
          准备关机
        </el-button>
        <el-button
          v-if="can('restart_system')"
          :disabled="busy || !data.power_available"
          @click="prepare({ action: 'restart_system' })"
        >
          准备重启 Windows
        </el-button>
      </div>
      <p v-if="!data.power_available" class="form-hint">支持电源操作的 Windows 客户端上线后可用。</p>
    </template>
    <DeviceScreen
      v-else-if="panel === 'screen' && panelOpen && !revoked"
      :device-id="deviceId"
      :monitors="telemetry?.monitors ?? []"
      :online="online"
      :available="data.screen_available"
    />
    <p v-else-if="revoked">连接已撤销，无法执行此操作。</p>

    <template v-if="preview && request && !revoked" #footer>
      <el-button :disabled="busy" @click="resetPreview">返回</el-button>
      <el-button
        type="primary"
        :loading="busy"
        :disabled="!!preview.rule?.risks.length && !confirmRisk"
        @click="submit"
      >
        {{ preview.changes.length ? '保存到设备' : '提交操作' }}
      </el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.el-alert {
  margin-bottom: 12px;
}
.schedule-form :deep(.el-form-item__content) {
  gap: 8px;
}
.schedule-form .form-hint {
  width: 100%;
  margin: 0;
}
.notice-message {
  overflow-wrap: anywhere;
  white-space: pre-wrap;
}
</style>
