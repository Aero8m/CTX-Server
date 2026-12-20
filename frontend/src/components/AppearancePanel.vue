<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { Brush, Check, Monitor, Moon, Sunny } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { request } from '../api'
import { defaultAppearance } from '../theme'
import type { Account } from '../types'
import type { ConsoleAppearance } from '../wire'

const props = defineProps<{ account: Account }>()
const presets = [
  ['天蓝', '#1191d3'],
  ['靛蓝', '#4059cd'],
  ['紫罗兰', '#8653c6'],
  ['玫红', '#c42b78'],
  ['珊瑚红', '#d54442'],
  ['橙色', '#e87918'],
  ['草绿', '#39843c'],
  ['青绿', '#008477'],
]
const modes = [
  { value: 'light', label: '浅色', icon: Sunny },
  { value: 'dark', label: '深色', icon: Moon },
  { value: 'system', label: '跟随系统', icon: Monitor },
] as const
const open = ref(false)
const appearance = computed(() => props.account.appearance ?? defaultAppearance)
const hex = ref(appearance.value.color)
const valid = computed(() => /^#[0-9a-f]{6}$/i.test(hex.value))
const status = ref<'idle' | 'pending' | 'saved' | 'error'>('idle')
const controller = new AbortController()
let timer: number | undefined
let saving = false

function preview(change: Partial<ConsoleAppearance>) {
  const next = { ...appearance.value, ...change }
  if (change.color) hex.value = next.color
  props.account.appearance = next
  status.value = 'pending'
  window.clearTimeout(timer)
  timer = window.setTimeout(save, 320)
}
function inputHex(value: string) {
  hex.value = value
  if (valid.value) preview({ color: value.toLowerCase() })
}

// Serialize writes so an older response cannot overwrite a newer choice.
async function save() {
  if (saving || status.value !== 'pending') return
  saving = true
  const snapshot = appearance.value
  try {
    await request('/auth/appearance', {
      method: 'POST',
      body: JSON.stringify(snapshot),
      background: true,
      keepalive: true,
      signal: controller.signal,
    })
    if (snapshot === appearance.value) status.value = 'saved'
  } catch {
    if (!controller.signal.aborted && snapshot === appearance.value) {
      status.value = 'error'
      if (!open.value) ElMessage.error('外观未保存，请打开外观设置重试')
    }
  } finally {
    saving = false
    if (!controller.signal.aborted && snapshot !== appearance.value) void save()
  }
}
function close() {
  hex.value = appearance.value.color
  void save()
}
window.addEventListener('pagehide', save)
onBeforeUnmount(() => {
  window.removeEventListener('pagehide', save)
  window.clearTimeout(timer)
  controller.abort()
})
</script>

<template>
  <el-popover
    v-model:visible="open"
    trigger="click"
    placement="bottom-end"
    width="min(350px, calc(100vw - 24px))"
    popper-class="appearance-panel"
    @before-leave="close"
  >
    <template #reference>
      <el-button text :icon="Brush" aria-label="外观" title="外观" :aria-expanded="open" />
    </template>
    <section aria-label="管理端外观" @keydown.esc="open = false">
      <header>
        <strong>外观</strong
        ><el-button link type="primary" @click="preview(defaultAppearance)">恢复默认</el-button>
      </header>
      <div class="modes" role="group" aria-label="明暗模式">
        <button
          v-for="mode in modes"
          :key="mode.value"
          :aria-pressed="appearance.mode === mode.value"
          @click="preview({ mode: mode.value })"
        >
          <el-icon><component :is="mode.icon" /></el-icon>{{ mode.label }}
        </button>
      </div>
      <label for="console-hex">主题色</label>
      <div class="swatches">
        <button
          v-for="[name, color] in presets"
          :key="color"
          :style="{ backgroundColor: color }"
          :title="name"
          :aria-label="name"
          :aria-pressed="appearance.color === color"
          @click="preview({ color })"
        >
          <el-icon v-if="appearance.color === color"><Check /></el-icon>
        </button>
      </div>
      <div class="custom">
        <input
          type="color"
          aria-label="自定义颜色"
          :value="appearance.color"
          @input="preview({ color: ($event.target as HTMLInputElement).value })"
        />
        <el-input
          id="console-hex"
          :model-value="hex"
          placeholder="#1191d3"
          :aria-invalid="!valid"
          @input="inputHex"
        />
      </div>
      <footer role="status">
        <span v-if="!valid" class="error">请输入 # 和六位十六进制色值</span>
        <template v-else-if="status === 'error'"
          ><span class="error">外观未保存</span
          ><el-button link type="primary" @click="preview({})">重试</el-button></template
        >
        <template v-else>{{
          status === 'pending'
            ? '正在保存…'
            : status === 'saved'
              ? '已保存到当前账号'
              : '更改将自动保存到当前账号'
        }}</template>
      </footer>
    </section>
  </el-popover>
</template>

<style scoped>
section {
  max-height: calc(100dvh - 100px);
  overflow-y: auto;
  padding: 6px;
}
header,
footer,
.custom {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
strong {
  font-size: 18px;
  color: var(--el-text-color-primary);
}
.modes,
.swatches {
  display: grid;
  gap: 8px;
}
.modes {
  grid-template-columns: repeat(3, 1fr);
  margin: 18px 0;
}
button {
  cursor: pointer;
  color: inherit;
}
.modes button {
  display: grid;
  place-items: center;
  gap: 8px;
  padding: 12px 0;
  font-size: 13px;
  border: 1px solid var(--line);
  background: var(--subtle);
  border-radius: 6px;
}
.modes .el-icon {
  font-size: 21px;
}
.modes button:is(:hover, [aria-pressed='true']) {
  background: var(--tint);
  color: var(--el-color-primary);
}
.modes button[aria-pressed='true'] {
  border-color: currentColor;
  box-shadow: inset 0 -2px currentColor;
}
.swatches {
  grid-template-columns: repeat(8, 1fr);
  margin: 12px 0 16px;
}
.swatches button {
  display: grid;
  place-items: center;
  aspect-ratio: 1;
  border: none;
  border-radius: 50%;
  color: white;
  padding: 0;
}
.swatches button[aria-pressed='true'],
.swatches button:hover {
  outline: 2px solid var(--el-text-color-primary);
  outline-offset: 2px;
}
input[type='color'] {
  width: 42px;
  height: 32px;
  padding: 0 3px;
  background: var(--subtle);
  border: 1px solid var(--line);
  border-radius: 5px;
  cursor: pointer;
}
footer {
  margin-top: 12px;
  min-height: 21px;
  font-size: 12px;
  color: var(--muted);
}
.error {
  color: var(--error);
}
</style>
