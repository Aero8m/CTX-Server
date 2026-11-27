<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { post, request } from '../api'
import type { MonitorInfo, ScreenView } from '../wire'

const props = defineProps<{
  deviceId: string
  monitors: MonitorInfo[]
  online: boolean
  available: boolean
}>()
const monitor = ref('')
const canvas = ref<HTMLCanvasElement>()
const issue = ref('')
const pending = ref(false)
const hasImage = ref(false)
let requests: AbortController | undefined
let session = ''
let timeout: ReturnType<typeof setTimeout> | undefined
let resultTimer: ReturnType<typeof setTimeout> | undefined
let epoch = 0
const reasons: Record<string, string> = {
  desktop_unavailable: '教室当前没有可截屏的桌面（可能已锁屏或注销）',
  monitor_unavailable: '教室显示器已断开',
  capture_failed: '设备未能截取显示器画面',
  upload_failed: '设备无法上传截图',
  session_expired: '截屏请求已超时，请重试',
  device_revoked: '设备纳管已撤销',
  device_repaired: '设备已重新配对，请重新截屏',
}

watch(
  () => props.monitors,
  (screens) => {
    if (!screens.some((item) => item.name === monitor.value))
      monitor.value = (screens.find((item) => item.primary) ?? screens[0])?.name ?? ''
  },
  { immediate: true },
)

function closeRemote(id: string) {
  if (id)
    void request(`/screen/${id}/stop`, {
      method: 'POST',
      keepalive: true,
      background: true,
      reportError: false,
    }).catch(() => {})
}

function finish() {
  epoch += 1
  clearTimeout(timeout)
  clearTimeout(resultTimer)
  requests?.abort()
  requests = undefined
  closeRemote(session)
  session = ''
  pending.value = false
}

watch(
  () => props.online,
  (online) => {
    if (!online && pending.value) {
      issue.value = '教室设备已离线'
      finish()
    }
  },
)

async function loadScreenshot(id: string, generation: number) {
  try {
    const response = await fetch(`/api/v1/screen/${id}/frame`, {
      cache: 'no-store',
      credentials: 'same-origin',
      signal: requests?.signal,
    })
    if (epoch !== generation) return
    if (response.status === 204) {
      resultTimer = setTimeout(() => loadScreenshot(id, generation), 500)
      return
    }
    if (!response.ok) {
      if (response.status === 401) window.dispatchEvent(new Event('ctx-session-expired'))
      const result = await response.json().catch(() => null)
      throw new Error(reasons[result?.error?.code] ?? result?.error?.message ?? '无法读取教室截图')
    }
    const image = await createImageBitmap(await response.blob())
    try {
      if (epoch !== generation) return
      const target = canvas.value
      const context = target?.getContext('2d')
      if (!target || !context) throw new Error('无法显示教室截图')
      target.width = image.width
      target.height = image.height
      context.drawImage(image, 0, 0)
      hasImage.value = true
      finish()
    } finally {
      image.close()
    }
  } catch (reason) {
    if (epoch !== generation) return
    issue.value = reason instanceof Error ? reason.message : '无法读取教室截图'
    finish()
  }
}

async function open() {
  if (pending.value || !props.online || !props.available || !monitor.value) return
  const generation = ++epoch
  pending.value = true
  hasImage.value = false
  issue.value = ''
  timeout = setTimeout(() => {
    issue.value = reasons.session_expired
    finish()
  }, 35000)
  try {
    const result = await post<ScreenView>(`/devices/${props.deviceId}/screen`, { monitor: monitor.value })
    if (epoch !== generation) {
      closeRemote(result.id)
      return
    }
    session = result.id
    requests = new AbortController()
    void loadScreenshot(session, generation)
  } catch (reason) {
    if (epoch !== generation) return
    issue.value = reason instanceof Error ? reason.message : '无法请求设备截屏'
    finish()
  }
}

function stopWhenHidden() {
  if (document.hidden && pending.value) finish()
}

onMounted(() => document.addEventListener('visibilitychange', stopWhenHidden))
onBeforeUnmount(() => {
  document.removeEventListener('visibilitychange', stopWhenHidden)
  finish()
})
</script>

<template>
  <div>
    <div class="table-actions">
      <el-select
        v-if="monitors.length > 1"
        v-model="monitor"
        aria-label="截屏显示器"
        :disabled="pending || !online"
        style="width: min(240px, 100%)"
      >
        <el-option v-for="item in monitors" :key="item.name" :label="item.name" :value="item.name" />
      </el-select>
      <el-button :loading="pending" :disabled="!available || !online || !monitor" @click="open">
        查看当前截屏
      </el-button>
    </div>
    <p v-if="pending" role="status">正在等待教室设备截屏</p>
    <p v-else-if="!online" class="form-hint">设备离线，上线后可请求截屏。</p>
    <p v-else-if="!available" class="form-hint">支持截屏的 Windows 客户端上线后可用。</p>
    <el-alert v-if="issue" :title="issue" type="warning" :closable="false" />
    <canvas
      v-show="hasImage"
      ref="canvas"
      role="img"
      aria-label="教室截屏"
      style="display: block; max-width: 100%; height: auto; margin-top: 16px"
    />
  </div>
</template>
