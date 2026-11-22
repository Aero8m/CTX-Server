<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { get, post } from '../api'
import { formatTime } from '../types'
import { weekdayName } from '../profile'
import type {
  DatePoint,
  DatePreviewView,
  OperationRequest,
  OperationPreview,
  DeviceOperationsView,
} from '../wire'
import DeviceScreen from './DeviceScreen.vue'

const props = defineProps<{
  deviceId: string
  data: DeviceOperationsView
  online: boolean
  revoked: boolean
}>()
const emit = defineEmits<{ refresh: [] }>()
const actions: Record<OperationRequest['action'], string> = {
  reschedule: '调休',
  clear: '当天置空',
  swap: '换课',
  substitute: '代课',
  restore: '恢复',
  notify: '发送教室通知',
  restart_app: '重启应用',
  activate_cloud: '切换到云端档案',
  shutdown_system: '关闭 Windows',
  restart_system: '重启 Windows',
}
const statuses: Record<string, string> = {
  pending: '待同步',
  blocked: '暂时阻塞',
  applied: '已生效',
  conflict: '冲突',
  expired: '已过期',
  failed: '执行失败',
  accepted: 'Windows 已接受请求',
  restarting: '等待重启签到',
}
const telemetry = computed(() => props.data.telemetry)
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
const action = ref<OperationRequest['action']>('reschedule')
const sourceWeek = ref('')
const weekday = ref<number>()
const subject = ref('')
const message = ref('')
const firstDay = ref<DatePreviewView>()
const secondDay = ref<DatePreviewView>()
const preview = ref<OperationPreview>()
const request = ref<OperationRequest>()
const requestId = ref('')
const busy = ref(false)
const error = ref('')
const dateError = ref('')
const calendarBusy = ref(false)
const operatedDays = computed(() => (action.value === 'swap' ? [first, second] : [first]))
const selectedSource = computed(() => timetable.value?.schedules.find((week) => week.id === sourceWeek.value))
const courses = (index: number) => (index ? secondDay.value : firstDay.value)?.classes ?? []
const dateResult = (index: number) => (index ? secondDay.value : firstDay.value)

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
  () => [
    first.value.date,
    first.value.week_id,
    second.value.date,
    second.value.week_id,
    props.data.reported_at,
    action.value,
  ],
  async (_, previous, onCleanup) => {
    if (!timetable.value) return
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
  { immediate: true },
)

async function prepare(operation: OperationRequest) {
  busy.value = true
  error.value = ''
  preview.value = undefined
  try {
    request.value = operation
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
      operation: request.value,
    })
    preview.value = undefined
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
  <section class="panel">
    <h2>设备运行状态</h2>
    <p v-if="telemetry?.build?.id">
      Build {{ telemetry.build.id }} · {{ telemetry.build.type }}
      <span v-if="telemetry.build.built_at"> · {{ formatTime(telemetry.build.built_at) }}</span>
    </p>
    <p v-if="telemetry?.build?.commit" class="id-text">{{ telemetry.build.commit }}</p>
    <p v-if="data.reported_at">客户端最后上报 {{ formatTime(data.reported_at) }}</p>
    <p v-if="telemetry?.monitors?.length">
      显示器 {{ telemetry.monitors.map((screen) => screen.name).join('、') }}
    </p>
    <p v-if="telemetry?.plugins?.length">
      插件
      {{
        telemetry.plugins
          .map((plugin) => `${plugin.id}（${plugin.running ? '运行中' : '未运行'}）`)
          .join('、')
      }}
    </p>
    <p v-if="!telemetry">等待新版客户端上报运行状态。</p>
  </section>
  <section v-if="!revoked && timetable" class="panel">
    <h2>临时调课</h2>
    <p>{{ timetable.name }} · {{ telemetry?.cloud_profile_active ? '云端档案' : '本地档案' }}</p>
    <p v-if="!online" class="form-hint">设备离线，当前显示最后一次上报的课表。教室重新联网后会核对并执行。</p>
    <el-alert v-if="dateError" :title="dateError" type="error" :closable="false" />
    <el-form label-position="top" :disabled="busy">
      <el-form-item label="操作">
        <el-select v-model="action" aria-label="调课操作">
          <el-option
            v-for="item in ['reschedule', 'clear', 'swap', 'substitute', 'restore'] as const"
            :key="item"
            :value="item"
            :label="actions[item]"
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
          <el-option v-for="week in timetable.schedules" :key="week.id" :value="week.id" :label="week.name" />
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
          <el-option v-for="week in timetable.schedules" :key="week.id" :value="week.id" :label="week.name" />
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
      <el-button :disabled="calendarBusy" @click="previewSchedule">预览调课</el-button>
    </el-form>
  </section>
  <section v-if="!revoked && telemetry" class="panel">
    <h2>远程操作</h2>
    <el-input v-model="message" maxlength="1000" aria-label="教室通知" placeholder="输入教室通知" />
    <el-button :disabled="busy || !message.trim()" @click="prepare({ action: 'notify', message })"
      >准备发送通知</el-button
    >
    <el-button :disabled="busy" @click="prepare({ action: 'restart_app' })">准备重启应用</el-button>
    <el-button
      :disabled="busy || telemetry.cloud_profile_active"
      @click="prepare({ action: 'activate_cloud' })"
      >切换到云端档案</el-button
    >
  </section>
  <section v-if="!revoked" class="panel">
    <h2>Windows 电源</h2>
    <el-button :disabled="busy || !data.power_available" @click="prepare({ action: 'shutdown_system' })">
      准备关机
    </el-button>
    <el-button :disabled="busy || !data.power_available" @click="prepare({ action: 'restart_system' })">
      准备重启 Windows
    </el-button>
    <p v-if="!data.power_available" class="form-hint">支持电源操作的 Windows 客户端上线后可用。</p>
  </section>
  <DeviceScreen
    v-if="!revoked"
    :device-id="deviceId"
    :monitors="telemetry?.monitors ?? []"
    :online="online"
    :available="data.screen_available"
  />
  <section v-if="preview && request" class="panel">
    <h2>确认{{ actions[request.action] }}</h2>
    <p v-if="request.action === 'notify'">{{ request.message }}</p>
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
    <el-button type="primary" :loading="busy" @click="submit">
      {{ preview.changes.length ? '保存到设备' : '提交操作' }}
    </el-button>
    <el-button :disabled="busy" @click="preview = undefined">取消</el-button>
  </section>
  <el-alert v-if="error" :title="error" type="error" :closable="false" role="alert" />
  <section v-if="data.operations.length" class="panel">
    <h2>近期操作</h2>
    <el-table :data="data.operations">
      <el-table-column label="操作">
        <template #default="{ row }">{{ actions[row.action as OperationRequest['action']] }}</template>
      </el-table-column>
      <el-table-column label="日期">
        <template #default="{ row }">{{ row.dates.join('、') }}</template>
      </el-table-column>
      <el-table-column label="状态">
        <template #default="{ row }">{{ statuses[row.status] }}</template>
      </el-table-column>
      <el-table-column prop="reason" label="设备报告" />
      <el-table-column label="更新时间">
        <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
      </el-table-column>
    </el-table>
  </section>
</template>
