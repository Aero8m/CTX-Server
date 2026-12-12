<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { all, request } from '../api'
import type { Device, Group, MarketSelection } from '../types'
import { groupLabel } from '../sharing'
import { operationStatusLabel } from '../types'
import type { OperationPreview, OperationRequest, OperationView } from '../wire'
import MarketReleasePicker from './MarketReleasePicker.vue'

const open = defineModel<boolean>({ required: true })
defineProps<{ groups: Group[] }>()
const actionLabels = {
  notify: '发送通知',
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
const message = ref('')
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

watch(open, (value) => {
  if (!value) {
    group.value = ''
    targets.value = []
    prepared.value = undefined
    error.value = ''
    message.value = ''
    pluginSelection.value = undefined
  }
})

async function withTargets<T>(items: T[], act: (item: T) => Promise<void>) {
  for (let index = 0; index < items.length; index += 6)
    await Promise.all(items.slice(index, index + 6).map(act))
}

async function preview() {
  busy.value = true
  error.value = ''
  try {
    const body: OperationRequest = {
      action: action.value,
      ...(action.value === 'notify' ? { message: message.value.trim() } : {}),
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

async function submit() {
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
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <el-form v-if="!prepared" label-position="top" :disabled="busy">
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
      <el-form-item v-if="choices.length && action === 'notify'" label="通知内容">
        <el-input v-model="message" type="textarea" maxlength="1000" />
      </el-form-item>
      <el-form-item v-if="choices.length && action === 'install_plugin'" label="市场发布">
        <MarketReleasePicker v-model="pluginSelection" />
      </el-form-item>
    </el-form>
    <template v-else>
      <h3>{{ actionLabels[action] }}</h3>
      <p v-if="action === 'notify'">{{ prepared.message }}</p>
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
      <el-button v-if="activeTasks.length" :disabled="busy" @click="refreshResults">刷新任务结果</el-button>
      <el-button
        v-if="!prepared"
        type="primary"
        :loading="busy"
        :disabled="
          !group ||
          !choices.length ||
          (action === 'notify' && !message.trim()) ||
          (action === 'install_plugin' && !pluginSelection)
        "
        @click="preview"
        >核对目标</el-button
      >
      <el-button v-else type="primary" :disabled="!canSubmit" :loading="busy" @click="submit"
        >提交可用目标</el-button
      >
    </template>
  </el-dialog>
</template>
