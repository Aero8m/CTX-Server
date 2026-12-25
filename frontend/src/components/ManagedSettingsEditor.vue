<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { defaultReminder, displayFormat } from '../display'
import { EDGE_VOICE_IDS } from '../reminderAudio'
import type { DisplayConfig } from '../wire'

const config = defineModel<DisplayConfig>({ required: true })
defineProps<{ section: string }>()
const query = ref(''),
  newId = ref(''),
  pluginError = ref(''),
  detailId = ref('')
const plugins = computed(() => config.value.pluginConfig?.plugins || {})
const filteredIds = computed(() =>
  Object.keys(plugins.value).filter((id) => id.toLowerCase().includes(query.value.trim().toLowerCase())),
)
const detail = computed(() => plugins.value[detailId.value])
const soundTypes = [
  ['started', '上课', 'startedText'],
  ['ended', '下课', 'endedText'],
  ['soon', '课前', 'soonText'],
] as const
const voices = EDGE_VOICE_IDS
function manageSound(enabled: boolean) {
  const reminder = config.value.reminderConfig!
  const defaults = () => ({ soundEnabled: false, sound: 'bell' as const, ttsEnabled: false, ttsText: '' })
  if (enabled)
    reminder.audio = {
      soundVolume: 80,
      ttsVolume: 80,
      rate: 0,
      pitch: 0,
      voice: '',
      edgeEnabled: true,
      edgeVoice: 'zh-CN-XiaoxiaoNeural',
      started: defaults(),
      ended: defaults(),
      soon: defaults(),
    }
  else delete reminder.audio
  config.value.schema_version = displayFormat(config.value)
}
const sound = computed(() => config.value.reminderConfig?.audio)
const reminderSwitches = [
  ['enable', '启用提醒'],
  ['classStarted', '上课提醒'],
  ['classEnded', '下课提醒'],
  ['startingSoon', '课前提醒'],
] as const
const reminderMessages = [
  ['startedText', '上课文案'],
  ['endedText', '下课文案'],
  ['soonText', '课前文案'],
] as const
watch(config, () => {
  detailId.value = ''
  pluginError.value = ''
  newId.value = ''
})
function manage(section: 'windowInterceptionConfig' | 'pluginConfig', enabled: boolean) {
  if (enabled) {
    if (section === 'windowInterceptionConfig') config.value.windowInterceptionConfig = { rules: [] }
    else config.value.pluginConfig = { plugins: {} }
  } else delete config.value[section]
  config.value.schema_version = displayFormat(config.value)
  detailId.value = ''
}
function manageAutomaticUpdates(managed: boolean) {
  if (managed) config.value.automaticUpdates = false
  else delete config.value.automaticUpdates
  config.value.schema_version = displayFormat(config.value)
}
function manageReminder(managed: boolean) {
  if (managed) config.value.reminderConfig = defaultReminder()
  else delete config.value.reminderConfig
  config.value.schema_version = displayFormat(config.value)
}
function addRule() {
  config.value.windowInterceptionConfig?.rules.push({
    exePath: '',
    className: '',
    titleContains: '',
    enabled: true,
  })
}
function addPlugin() {
  const id = newId.value.trim()
  if (
    id.length > 128 ||
    !/^[a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*)+$/.test(id) ||
    id.split('.').some((part) => /^(con|prn|aux|nul|com[0-9]|lpt[0-9])$/.test(part))
  ) {
    pluginError.value = '请填写客户端清单中的插件 ID，例如 org.example.clock'
    return
  }
  if (Object.hasOwn(plugins.value, id)) {
    pluginError.value = '该插件已在配置中'
    return
  }
  if (!config.value.pluginConfig || Object.keys(plugins.value).length >= 256) return
  config.value.pluginConfig.plugins[id] = { enabled: false }
  newId.value = ''
  pluginError.value = ''
}
</script>

<template>
  <section v-if="section === 'reminders'" class="panel client-card">
    <div class="client-setting-row">
      <label for="manage-reminder"
        >随此配置下发全局提醒
        <small>每次发布或回滚时应用。设备收到后可继续在本地编辑。</small>
      </label>
      <el-switch
        id="manage-reminder"
        :model-value="!!config.reminderConfig"
        @change="manageReminder(!!$event)"
      />
    </div>
    <template v-if="config.reminderConfig">
      <div v-for="[key, label] in reminderSwitches" :key="key" class="client-setting-row">
        <label :for="`reminder-${key}`">{{ label }}</label>
        <el-switch :id="`reminder-${key}`" v-model="config.reminderConfig[key]" />
      </div>
      <div class="client-setting-row">
        <label for="advance-minutes">课前提前分钟数</label>
        <el-input-number
          id="advance-minutes"
          v-model="config.reminderConfig.advanceMinutes"
          :min="1"
          :max="1439"
          :precision="0"
        />
      </div>
      <p class="form-hint" v-pre>文案可以使用 {科目} 和 {节次}。总开关也控制档案自定义提醒。</p>
      <div v-for="[key, label] in reminderMessages" :key="key" class="client-setting-row">
        <label :for="`reminder-${key}`">{{ label }}</label>
        <el-input :id="`reminder-${key}`" v-model="config.reminderConfig[key]" />
      </div>
      <div class="client-setting-row">
        <label for="manage-sound"
          >管理内置提示音和语音<small>关闭时保留设备本地设置。开启后需要支持 v6 的客户端。</small></label
        >
        <el-switch id="manage-sound" :model-value="!!sound" @change="manageSound(!!$event)" />
      </div>
      <template v-if="sound">
        <div v-for="[key, label, text] in soundTypes" :key="key">
          <template v-if="sound[key]">
            <h4>{{ label }}提醒</h4>
            <div class="client-setting-row">
              <el-checkbox v-model="sound[key]!.soundEnabled">播放提示音</el-checkbox>
              <el-select
                v-model="sound[key]!.sound"
                :disabled="!sound[key]!.soundEnabled"
                aria-label="提示音"
              >
                <el-option label="铃声" value="bell" /><el-option label="柔和" value="soft" /><el-option
                  label="双响"
                  value="double"
                />
              </el-select>
            </div>
            <div class="client-setting-row">
              <el-checkbox v-model="sound[key]!.ttsEnabled">语音播报</el-checkbox>
              <el-input
                v-model="sound[key]!.ttsText"
                maxlength="1000"
                placeholder="留空朗读提醒原文"
                :disabled="!sound[key]!.ttsEnabled"
              />
            </div>
            <p v-if="sound[key]!.ttsEnabled" class="form-hint">
              示例 ·
              {{
                (sound[key]!.ttsText || config.reminderConfig[text] || '')
                  .replaceAll('{科目}', '数学')
                  .replaceAll('{节次}', '2')
              }}
            </p>
          </template>
        </div>
        <h4>通用声音设置</h4>
        <div class="client-setting-row">
          <label>提示音音量</label
          ><el-input-number v-model="sound.soundVolume" :min="0" :max="100" :precision="0" />
        </div>
        <div class="client-setting-row">
          <label>语音音量</label
          ><el-input-number v-model="sound.ttsVolume" :min="0" :max="100" :precision="0" />
        </div>
        <div class="client-setting-row">
          <label>使用 Edge 在线语音</label><el-switch v-model="sound.edgeEnabled" />
        </div>
        <div class="client-setting-row">
          <label>音色</label>
          <el-select v-if="sound.edgeEnabled" v-model="sound.edgeVoice"
            ><el-option v-for="voice in voices" :key="voice" :value="voice"
          /></el-select>
          <el-input v-else v-model="sound.voice" placeholder="系统语音名称，留空使用默认" />
        </div>
        <div class="client-setting-row">
          <label>语速</label><el-input-number v-model="sound.rate" :min="-1" :max="1" :step="0.1" />
        </div>
        <div class="client-setting-row">
          <label>音调</label><el-input-number v-model="sound.pitch" :min="-1" :max="1" :step="0.1" />
        </div>
      </template>
    </template>
  </section>
  <section v-else-if="section === 'updates'" class="panel client-card">
    <div class="client-setting-row">
      <label for="manage-automatic-updates">
        由此配置管理自动更新
        <small>随配置发布覆盖设备的开关设置。关闭此项管理时，保留设备当前设置。</small>
      </label>
      <el-switch
        id="manage-automatic-updates"
        :model-value="config.automaticUpdates != null"
        @change="manageAutomaticUpdates(!!$event)"
      />
    </div>
    <div v-if="config.automaticUpdates != null" class="client-setting-row">
      <label for="automatic-updates">
        自动更新
        <small>开启后在后台准备安装包，设备正常退出应用时安装。</small>
      </label>
      <el-switch id="automatic-updates" v-model="config.automaticUpdates" />
    </div>
  </section>
  <div v-else-if="section === 'windows'">
    <section class="panel client-card">
      <div class="client-setting-row">
        <label for="manage-window-rules"
          >由此配置管理窗口拦截<small>发布后完整替换设备的窗口规则；关闭时保留设备现有规则。</small></label
        >
        <el-switch
          id="manage-window-rules"
          :model-value="!!config.windowInterceptionConfig"
          @change="manage('windowInterceptionConfig', !!$event)"
        />
      </div>
    </section>
    <section v-if="config.windowInterceptionConfig" class="panel client-card">
      <div class="section-title">
        <h3>已保存的规则</h3>
        <el-button :disabled="config.windowInterceptionConfig.rules.length >= 256" @click="addRule"
          >新增规则</el-button
        >
      </div>
      <div v-if="config.windowInterceptionConfig.rules.length" class="window-rules-list" role="list">
        <div class="window-rules-head" aria-hidden="true">
          <span>程序路径</span>
          <span>窗口类名</span>
          <span>标题包含</span>
          <span>启用</span>
          <span>操作</span>
        </div>
        <div
          v-for="(row, $index) in config.windowInterceptionConfig.rules"
          :key="$index"
          class="window-rule-row"
          role="listitem"
        >
          <div class="window-rule-field">
            <span class="window-rule-label">程序路径</span>
            <el-input
              v-model="row.exePath"
              :maxlength="32768"
              :aria-label="`第${$index + 1}条程序路径`"
              placeholder="C:/Apps/example.exe"
            />
          </div>
          <div class="window-rule-field">
            <span class="window-rule-label">窗口类名</span>
            <el-input
              v-model="row.className"
              :maxlength="256"
              :aria-label="`第${$index + 1}条窗口类名`"
              placeholder="窗口类名（必填）"
            />
          </div>
          <div class="window-rule-field">
            <span class="window-rule-label">标题包含</span>
            <el-input
              v-model="row.titleContains"
              :maxlength="1000"
              :aria-label="`第${$index + 1}条标题条件`"
              placeholder="不限（可选）"
            />
          </div>
          <div class="window-rule-actions">
            <label class="window-rule-toggle">
              <span class="window-rule-label">启用</span>
              <el-switch v-model="row.enabled" :aria-label="`启用第${$index + 1}条规则`" />
            </label>
            <el-button
              text
              type="danger"
              :aria-label="`删除第${$index + 1}条规则`"
              @click="config.windowInterceptionConfig.rules.splice($index, 1)"
              >删除</el-button
            >
          </div>
        </div>
      </div>
      <el-empty v-else description="暂无规则；发布空列表会清除设备现有规则。" :image-size="60" />
      <p class="form-hint">
        程序路径与窗口类名必填。设备保存成功后重新应用规则，恢复不再匹配的本次隐藏窗口。窗口拦截仅支持
        Windows。
      </p>
    </section>
  </div>
  <div v-if="section === 'plugins'">
    <section class="panel client-card">
      <div class="client-setting-row">
        <label for="manage-plugin-preferences"
          >由此配置管理插件偏好<small>只更新列出的插件，下次启动生效；未列出的插件保持原样。</small></label
        >
        <el-switch
          id="manage-plugin-preferences"
          :model-value="!!config.pluginConfig"
          @change="manage('pluginConfig', !!$event)"
        />
      </div>
    </section>
    <template v-if="config.pluginConfig">
      <section v-if="detail" class="panel client-card">
        <el-button @click="detailId = ''">返回插件列表</el-button>
        <h3 class="plugin-id">{{ detailId }}</h3>
        <p>启用偏好：{{ detail.enabled ? '启用' : '停用' }}，设备下次启动生效。</p>
        <p class="form-hint">
          此处管理启用偏好。插件须已安装并在客户端完成授权；专属参数、运行状态与日志请在客户端查看。
        </p>
      </section>
      <template v-else>
        <section class="panel client-card">
          <el-input v-model="query" clearable aria-label="搜索插件 ID" placeholder="搜索插件 ID" />
          <form class="client-toolbar plugin-add-form" @submit.prevent="addPlugin">
            <el-input
              v-model="newId"
              :maxlength="128"
              aria-label="添加插件 ID"
              placeholder="插件 ID，例如 org.example.clock"
            />
            <el-button native-type="submit" :disabled="Object.keys(plugins).length >= 256"
              >添加插件</el-button
            >
          </form>
          <p v-if="pluginError" class="form-hint" role="alert">{{ pluginError }}</p>
        </section>
        <section v-for="id in filteredIds" :key="id" class="panel client-card">
          <div class="managed-plugin-row">
            <strong class="plugin-id">{{ id }}</strong>
            <el-switch
              v-model="plugins[id]!.enabled"
              :aria-label="`启用偏好：${id}`"
              active-text="启用偏好"
            />
            <el-button @click="detailId = id">详情</el-button>
            <el-button text type="danger" @click="delete config.pluginConfig.plugins[id]">移除</el-button>
          </div>
          <p class="form-hint">
            {{ plugins[id]!.enabled ? '启用' : '停用' }} · 下次启动生效 · 需要设备已安装并完成本地授权
          </p>
        </section>
        <el-empty
          v-if="!filteredIds.length"
          :description="query ? '没有匹配的插件' : '暂无插件偏好，按客户端清单中的 ID 添加'"
          :image-size="60"
        />
        <p class="form-hint">
          移除条目表示停止管理该插件；要停用插件，请关闭其启用偏好后发布。网页不安装插件或修改本地授权。
        </p>
      </template>
    </template>
  </div>
</template>

<style scoped>
.plugin-add-form {
  margin-top: 16px;
}
.managed-plugin-row {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
.plugin-id {
  overflow-wrap: anywhere;
  min-width: 0;
  flex: 1 1 200px;
}
.plugin-add-form .el-input {
  flex: 1;
  min-width: 180px;
}
.window-rules-list {
  display: grid;
  gap: 0;
}
.window-rules-head,
.window-rule-row {
  display: grid;
  grid-template-columns: minmax(0, 1.4fr) minmax(0, 1fr) minmax(0, 1fr) 130px;
  gap: 10px 12px;
  align-items: center;
  padding: 10px 6px;
  border-bottom: 1px solid var(--line);
}
.window-rules-head {
  grid-template-columns: minmax(0, 1.4fr) minmax(0, 1fr) minmax(0, 1fr) 60px 58px;
  font-size: 13px;
  font-weight: 500;
  color: var(--muted);
  background: var(--subtle);
}
.window-rule-label {
  display: none;
  font-size: 12px;
  color: var(--muted);
}
.window-rule-field {
  min-width: 0;
}
.window-rule-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.window-rule-toggle {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}
@media (max-width: 720px) {
  .window-rules-list {
    gap: 12px;
  }
  .window-rules-head {
    display: none;
  }
  .window-rule-row {
    grid-template-columns: minmax(0, 1fr);
    gap: 10px;
    padding: 12px;
    border: 1px solid var(--line);
    border-radius: 10px;
    background: var(--subtle);
  }
  .window-rule-label {
    display: block;
    margin-bottom: 4px;
  }
  .window-rule-toggle .window-rule-label {
    margin-bottom: 0;
  }
  .window-rule-actions {
    padding-top: 6px;
    border-top: 1px solid var(--line);
  }
}
</style>
