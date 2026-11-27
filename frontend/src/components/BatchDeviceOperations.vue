<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { all, request } from '../api'
import type { Device, Group } from '../types'
import { operationStatusLabel } from '../types'
import type { OperationPreview, OperationRequest, OperationView } from '../wire'

const open = defineModel<boolean>({ required: true })
defineProps<{ groups: Group[] }>()
const actionLabels = {
  notify: '发送通知',
  restart_app: '重启应用',
  shutdown_system: '关闭 Windows',
  restart_system: '重启 Windows',
  update_app: '远程更新',
}
const action = ref<keyof typeof actionLabels>('notify')
const group = ref('')
const message = ref('')
const busy = ref(false)
const error = ref('')
const prepared = ref<OperationRequest>()
type Target = { device: Device; reply?: OperationPreview; id: string; issue?: string; task?: OperationView }
const targets = ref<Target[]>([])
const canSubmit = computed(() => targets.value.some((target) => target.reply && !target.task))
const activeUpdates = computed(() =>
  targets.value.filter(
    ({ task }) => task?.action === 'update_app' && (task.status === 'pending' || task.status === 'updating'),
  ),
)

watch(open, (value) => {
  if (!value) {
    targets.value = []
    prepared.value = undefined
    error.value = ''
    message.value = ''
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
    }
    const devices = await all<Device>(`/devices?revoked=false&group_id=${encodeURIComponent(group.value)}`)
    if (!devices.length) throw new Error('该分组没有已连接的设备')
    if (devices.length > 1000) throw new Error('每次最多选择 1000 台设备')
    targets.value = devices.map((device) => ({ device, id: crypto.randomUUID().replaceAll('-', '') }))
    prepared.value = body
    await withTargets(targets.value, async (target) => {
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
    await withTargets(activeUpdates.value, async (target) => {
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
          <el-option v-for="item in groups" :key="item.id" :value="item.id" :label="item.name" />
        </el-select>
      </el-form-item>
      <el-form-item label="操作">
        <el-select v-model="action">
          <el-option v-for="(label, value) in actionLabels" :key="value" :value="value" :label="label" />
        </el-select>
      </el-form-item>
      <el-form-item v-if="action === 'notify'" label="通知内容">
        <el-input v-model="message" type="textarea" maxlength="1000" />
      </el-form-item>
    </el-form>
    <template v-else>
      <h3>{{ actionLabels[action] }}</h3>
      <p v-if="action === 'notify'">{{ prepared.message }}</p>
      <p v-if="action === 'update_app'">
        设备发现新版本后会尝试安装并重启应用。Windows 可能要求在设备上授权。
      </p>
      <el-table :data="targets" max-height="360">
        <el-table-column label="设备">
          <template #default="{ row }">
            <router-link
              v-if="row.task?.action === 'update_app'"
              :to="`/devices/${row.device.id}`"
              class="text-link"
            >{{ row.device.name }}</router-link>
            <span v-else>{{ row.device.name }}</span>
          </template>
        </el-table-column>
        <el-table-column label="结果">
          <template #default="{ row }">
            <template v-if="row.task?.action === 'update_app'">
              {{ operationStatusLabel(row.task) }}
              <span v-if="row.task.target_build"> · Build {{ row.task.installed_build ?? row.task.target_build }}</span>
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
      <el-button v-if="activeUpdates.length" :disabled="busy" @click="refreshResults">刷新更新结果</el-button>
      <el-button
        v-if="!prepared"
        type="primary"
        :loading="busy"
        :disabled="!group || (action === 'notify' && !message.trim())"
        @click="preview"
        >核对目标</el-button
      >
      <el-button v-else type="primary" :disabled="!canSubmit" :loading="busy" @click="submit"
        >提交可用目标</el-button
      >
    </template>
  </el-dialog>
</template>
