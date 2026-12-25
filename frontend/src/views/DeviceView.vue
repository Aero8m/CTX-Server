<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { CircleClose, Connection, EditPen, FolderOpened, Promotion, Share } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ApiError, all, get, patch, post } from '../api'
import { useRefresh } from '../useRefresh'
import { useUnsaved } from '../useUnsaved'
import type { Device, Group, Page, Release } from '../types'
import type { DeviceOperationsView, OperationView } from '../wire'
import { formatTime, kindLabel, operationActionLabels, operationStatusLabel, statusLabel } from '../types'
import ShareDialog from '../components/ShareDialog.vue'
import { canPublish, permissionText, sourceLabel, tools, type Permission, type ShareTarget } from '../sharing'
import { statusAdvice } from '../workflow'
import ChannelStatus from '../components/ChannelStatus.vue'
import LoadNotice from '../components/LoadNotice.vue'
import DeviceOperations from '../components/DeviceOperations.vue'
import PairingWizard from '../components/PairingWizard.vue'

const route = useRoute(),
  router = useRouter(),
  device = ref<Device>(),
  operations = ref<DeviceOperationsView>(),
  groups = ref<Group[]>([]),
  releases = ref<Release[]>([]),
  groupOpen = ref(false),
  groupId = ref(''),
  serverGroup = ref(''),
  saving = ref(false),
  revoking = ref(false),
  repairing = ref(false),
  actionError = ref('')
const target = ref<ShareTarget>()
const can = (permission: Permission) => !!device.value?.permissions.includes(permission)
const dirty = computed(() => !!device.value && groupId.value !== serverGroup.value)
const confirmDiscardGroup = useUnsaved(dirty, saving)
const groupName = computed(() => groups.value.find((group) => group.id === serverGroup.value)?.name)
const telemetry = computed(() => operations.value?.telemetry)
const refresh = useRefresh(async (options) => {
  try {
    const [d, g, r, o] = await Promise.all([
      get<Device>(`/devices/${route.params.id}`, options),
      all<Group>('/groups', options),
      get<Page<Release>>(`/releases?device_id=${route.params.id}`, options),
      get<DeviceOperationsView>(`/devices/${route.params.id}/operations`, options),
    ])
    if (!dirty.value) groupId.value = d.group_id || ''
    serverGroup.value = d.group_id || ''
    device.value = d
    groups.value = g.filter((group) => group.is_owner)
    releases.value = r.items
    operations.value = o
  } catch (reason) {
    if (reason instanceof ApiError && reason.code === 'not_found') {
      device.value = undefined
      operations.value = undefined
      releases.value = []
      groupOpen.value = false
      repairing.value = false
    }
    throw reason
  }
})
const { error, loading, ready } = refresh
function openGroup() {
  actionError.value = ''
  groupOpen.value = true
}
async function closeGroup(done: () => void) {
  if (!(await confirmDiscardGroup())) return
  groupId.value = serverGroup.value
  done()
}
async function rename() {
  actionError.value = ''
  let name: string
  try {
    const result = await ElMessageBox.prompt('教室名称', '重命名教室', {
      inputValue: device.value!.name,
      inputPattern: /\S/,
      inputErrorMessage: '名称不能为空',
    })
    name = result.value
  } catch {
    return
  }
  try {
    await patch(`/devices/${route.params.id}`, { name })
    await refresh()
  } catch (reason) {
    actionError.value = reason instanceof Error ? reason.message : '重命名失败'
  }
}
async function saveGroup() {
  if (!dirty.value || saving.value) return
  saving.value = true
  actionError.value = ''
  try {
    await patch(`/devices/${route.params.id}`, { group_id: groupId.value || null })
    serverGroup.value = groupId.value
    groupOpen.value = false
    ElMessage.success('分组已更新')
    await refresh()
  } catch (reason) {
    actionError.value = reason instanceof Error ? reason.message : '保存失败，选择已保留'
  } finally {
    saving.value = false
  }
}
async function revoke() {
  if (revoking.value) return
  actionError.value = ''
  try {
    await ElMessageBox.confirm(
      '撤销后会永久删除此设备的配对记录、发布回执和运维记录。已应用的内容会留在本机，重新连接需要生成新配对码。',
      '撤销教室设备连接',
      { type: 'warning', confirmButtonText: '确认撤销' },
    )
  } catch {
    return
  }
  revoking.value = true
  try {
    await post(`/devices/${route.params.id}/revoke`)
    groupId.value = serverGroup.value
    await router.replace('/devices')
    ElMessage.success('设备连接已撤销，记录已删除')
  } catch (reason) {
    actionError.value = reason instanceof Error ? reason.message : '撤销失败'
  } finally {
    revoking.value = false
  }
}
</script>
<template>
  <router-link to="/devices" class="text-link">← 返回教室列表</router-link>
  <LoadNotice :error="error" :loading="loading" @retry="refresh" />
  <el-alert
    v-if="actionError && !groupOpen"
    :title="actionError"
    type="error"
    :closable="false"
    role="alert"
  />
  <template v-if="ready && device">
    <section class="panel">
      <div class="section-title device-summary-title">
        <h2>{{ device.name }}</h2>
        <div class="table-actions device-summary-actions">
          <el-button
            v-if="device.is_owner && !device.revoked_at"
            :icon="Share"
            aria-haspopup="dialog"
            @click="target = { name: device.name, device_id: device.id }"
            >共享</el-button
          >
          <el-button v-if="device.is_owner" :icon="FolderOpened" aria-haspopup="dialog" @click="openGroup"
            >调整分组</el-button
          >
          <el-button v-if="can('rename_device')" :icon="EditPen" aria-haspopup="dialog" @click="rename"
            >重命名</el-button
          >
          <el-button
            v-if="device.is_owner"
            :icon="Connection"
            aria-haspopup="dialog"
            @click="repairing = true"
            >重新配对</el-button
          >
          <el-button
            v-if="device.is_owner"
            type="danger"
            plain
            :icon="CircleClose"
            aria-haspopup="dialog"
            :loading="revoking"
            @click="revoke"
          >
            {{ device.revoked_at ? '删除旧设备记录' : '撤销设备连接' }}
          </el-button>
          <router-link
            v-if="canPublish(device)"
            :to="`/publish?device=${device.id}`"
            custom
            v-slot="{ href, navigate }"
          >
            <el-button tag="a" type="primary" :icon="Promotion" :href="href" @click="navigate">
              发布到这里
            </el-button>
          </router-link>
        </div>
      </div>
      <div class="device-summary-meta">
        <el-tag :type="device.online && !device.revoked_at ? 'success' : 'info'">
          {{ device.revoked_at ? '连接已撤销' : device.online ? '在线' : '离线' }}
        </el-tag>
        <span>{{ sourceLabel(device) }}</span>
        <el-popover
          v-if="!device.is_owner"
          trigger="click"
          width="260"
          title="我的有效权限"
          :content="permissionText(device.permissions)"
        >
          <template #reference><el-button link type="primary">我的权限</el-button></template>
        </el-popover>
        <span v-if="can('view_details')">最近同步：{{ formatTime(device.last_seen_at) }}</span>
        <span v-if="device.is_owner">分组：{{ groupName || '暂不分组' }}</span>
      </div>
      <p v-if="!device.online && !device.revoked_at" class="form-hint">
        离线时保留最后成功应用的内容，联网后继续接收更新。
      </p>
      <div v-if="device.channels.length" class="sync-channels">
        <div v-for="channel in device.channels" :key="channel.kind" class="sync-channel">
          <div class="sync-channel-title">
            <h3>{{ kindLabel(channel.kind) }}</h3>
            <ChannelStatus :channel="channel.generation ? channel : undefined" />
          </div>
          <div>
            <p class="form-hint">
              {{
                channel.generation ? statusAdvice(channel.status, channel.reason) : '发布后可查看应用状态。'
              }}
            </p>
            <p v-if="channel.reason" :class="channel.status === 'applied' ? 'form-hint' : 'field-error'">
              设备报告：{{ channel.reason }}
            </p>
          </div>
        </div>
      </div>
    </section>

    <section v-if="operations && tools.some(can)" v-show="!device.revoked_at" class="panel">
      <h2>教室工具</h2>
      <div class="table-actions">
        <DeviceOperations
          :key="device.id + device.permissions.join()"
          :permissions="device.permissions"
          :device-id="device.id"
          :device-name="device.name"
          :data="operations"
          :online="device.online"
          :revoked="!!device.revoked_at"
          @refresh="refresh"
        />
      </div>
    </section>

    <div class="device-records">
      <section v-if="can('view_telemetry')" class="panel" aria-labelledby="device-runtime-heading">
        <h2 id="device-runtime-heading">设备运行状态</h2>
        <p v-if="telemetry?.build?.id">
          Build {{ telemetry.build.id }} · {{ telemetry.build.type }}
          <span v-if="telemetry.build.built_at"> · {{ formatTime(telemetry.build.built_at) }}</span>
        </p>
        <p v-if="telemetry?.build?.commit" class="id-text">{{ telemetry.build.commit }}</p>
        <p v-if="operations?.reported_at">客户端最后上报 {{ formatTime(operations.reported_at) }}</p>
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
        <p v-if="!telemetry" class="form-hint">等待新版客户端上报运行状态。</p>
      </section>
      <section
        v-if="device.is_owner || releases.length"
        class="panel"
        aria-labelledby="device-releases-heading"
      >
        <h2 id="device-releases-heading">我的最近发布</h2>
        <div v-if="releases.length" class="device-release-list">
          <router-link
            v-for="item in releases"
            :key="item.id"
            :to="`/releases/${item.id}`"
            class="release-row"
          >
            <strong>{{ item.note || '课表与展示更新' }}</strong>
            <span class="muted">{{ formatTime(item.created_at) }} →</span>
          </router-link>
        </div>
        <p v-else class="form-hint">还没有向这间教室发布内容。</p>
      </section>
      <section v-if="device.publications?.length" class="panel device-records-wide">
        <h2>教室发布记录</h2>
        <el-table :data="device.publications" max-height="320">
          <el-table-column prop="publisher" label="发布人" min-width="120" />
          <el-table-column label="内容" min-width="120">
            <template #default="{ row }">{{ kindLabel(row.kind) }} · {{ row.generation }}</template>
          </el-table-column>
          <el-table-column label="应用结果" min-width="110">
            <template #default="{ row }">{{ statusLabel(row.status) }}</template>
          </el-table-column>
          <el-table-column label="发布时间" min-width="170">
            <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
          </el-table-column>
        </el-table>
      </section>
      <section
        v-if="can('view_operations') || operations?.operations.length"
        class="panel device-records-wide"
        aria-labelledby="device-operations-heading"
      >
        <h2 id="device-operations-heading">{{ can('view_operations') ? '近期操作' : '我的近期操作' }}</h2>
        <el-table v-if="operations?.operations.length" :data="operations.operations" max-height="320">
          <el-table-column label="操作" min-width="120">
            <template #default="{ row }">
              {{ operationActionLabels[row.action as OperationView['action']] }}
              <div v-if="row.plugin">{{ row.plugin.plugin_id }} · {{ row.plugin_package?.version }}</div>
            </template>
          </el-table-column>
          <el-table-column label="日期" min-width="110">
            <template #default="{ row }">{{ row.dates.join('、') }}</template>
          </el-table-column>
          <el-table-column label="状态" min-width="140">
            <template #default="{ row }">
              {{ operationStatusLabel(row) }}
              <span v-if="row.target_build"> · Build {{ row.installed_build ?? row.target_build }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="reason" label="设备报告" min-width="150" />
          <el-table-column label="更新时间" min-width="170">
            <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
          </el-table-column>
        </el-table>
        <p v-else class="form-hint">暂无设备操作。</p>
      </section>
      <section
        v-if="can('view_details') || can('view_receipts')"
        class="panel device-records-wide"
        aria-labelledby="device-connection-heading"
      >
        <h2 id="device-connection-heading">连接信息与技术记录</h2>
        <p class="id-text">设备 ID：{{ device.id }}</p>
        <p v-if="can('view_details')">客户端版本：{{ device.client_version || '未上报' }}</p>
        <details v-for="channel in device.channels" :key="channel.kind" class="sync-details">
          <summary>{{ kindLabel(channel.kind) }}版本详情</summary>
          <p class="id-text">目标版本：{{ channel.target_version_id || '—' }}</p>
          <p>目标代次 {{ channel.generation }} · 已应用代次 {{ channel.applied_generation }}</p>
          <p class="id-text">已应用版本：{{ channel.applied_version_id || '—' }}</p>
        </details>
        <h3 v-if="can('view_receipts')">同步回执</h3>
        <el-table v-if="device.receipts?.length" :data="device.receipts" max-height="320">
          <el-table-column label="类型" width="110">
            <template #default="{ row }">{{ kindLabel(row.kind) }}</template>
          </el-table-column>
          <el-table-column prop="generation" label="代次" width="70" />
          <el-table-column prop="attempt" label="尝试" width="70" />
          <el-table-column label="结果" width="110">
            <template #default="{ row }">{{ statusLabel(row.result) }}</template>
          </el-table-column>
          <el-table-column prop="reason" label="设备报告" min-width="150" />
          <el-table-column label="时间" min-width="170">
            <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
          </el-table-column>
        </el-table>
        <p v-else-if="can('view_receipts')" class="form-hint">暂无同步回执。</p>
      </section>
    </div>

    <ShareDialog v-if="target" :target="target" @close="target = undefined" @saved="refresh" />
    <PairingWizard v-if="device.is_owner" v-model="repairing" :target="device" @connected="refresh" />
    <el-dialog
      v-model="groupOpen"
      title="调整分组"
      width="520px"
      :before-close="closeGroup"
      :close-on-click-modal="false"
      append-to-body
      destroy-on-close
    >
      <el-alert v-if="actionError" :title="actionError" type="error" :closable="false" role="alert" />
      <el-form label-position="top" :disabled="saving" @submit.prevent="saveGroup">
        <el-form-item label="教室分组">
          <el-select v-model="groupId" clearable placeholder="暂不分组" aria-label="教室分组">
            <el-option v-for="group in groups" :key="group.id" :label="group.name" :value="group.id" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button :disabled="saving" @click="closeGroup(() => (groupOpen = false))">取消</el-button>
        <el-button type="primary" :loading="saving" :disabled="!dirty" @click="saveGroup">
          保存分组
        </el-button>
      </template>
    </el-dialog>
  </template>
</template>

<style scoped>
.device-summary-title {
  flex-wrap: wrap;
  margin-bottom: 12px;
}
.device-summary-title h2,
.device-summary-meta {
  overflow-wrap: anywhere;
}
.device-summary-actions {
  justify-content: flex-end;
}
.device-summary-meta,
.sync-channel-title {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 12px;
}
.device-summary-meta {
  color: var(--el-text-color-secondary);
  font-size: 13px;
}
.sync-channels {
  margin-top: 16px;
}
.sync-channel {
  display: grid;
  grid-template-columns: minmax(180px, 1fr) minmax(0, 2fr);
  align-items: start;
  gap: 8px 16px;
  padding-top: 12px;
  border-top: 1px solid var(--el-border-color-lighter);
  overflow-wrap: anywhere;
}
.sync-channel + .sync-channel {
  margin-top: 12px;
}
.sync-channel h3,
.sync-channel p {
  margin: 0;
}
.sync-channel h3 {
  font-size: 14px;
}
.sync-details {
  margin-top: 8px;
}
.device-records {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 22px;
  margin-bottom: 22px;
  overflow-wrap: anywhere;
}
.device-records > .panel {
  min-width: 0;
  margin-bottom: 0;
}
.device-records-wide {
  grid-column: 1 / -1;
}
.device-records h2,
.device-records h3 {
  margin-bottom: 12px;
}
.device-records h3 {
  font-size: 14px;
}
.device-records p:last-child {
  margin-bottom: 0;
}
.device-release-list {
  max-height: 18rem;
  overflow-y: auto;
}
.device-release-list .release-row {
  padding-block: 8px;
}
@media (max-width: 900px) {
  .device-records {
    grid-template-columns: minmax(0, 1fr);
  }
}
@media (max-width: 550px) {
  .device-summary-actions {
    justify-content: flex-start;
  }
  .sync-channel {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
