<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ApiError, all, del, get, patch, post, request } from '../api'
import { useRefresh } from '../useRefresh'
import type { Device, Group, Page } from '../types'
import { formatTime } from '../types'
import type { ShareView } from '../wire'
import { canPublish, groupLabel, permissionText, sourceLabel, type ShareTarget } from '../sharing'
import ShareDialog from '../components/ShareDialog.vue'
import ChannelStatus from '../components/ChannelStatus.vue'
import PairingWizard from '../components/PairingWizard.vue'
import LoadNotice from '../components/LoadNotice.vue'
import BatchDeviceOperations from '../components/BatchDeviceOperations.vue'
const route = useRoute(),
  router = useRouter()
const items = ref<Device[]>([]),
  groups = ref<Group[]>([]),
  total = ref(0),
  page = ref(1),
  q = ref(''),
  groupId = ref(''),
  showRevoked = ref(false)
const pairing = ref(route.query.pair === '1'),
  batch = ref(false),
  manageGroups = ref(false),
  newGroupName = ref(''),
  groupBusy = ref(false),
  groupError = ref('')
const tab = ref('all')
const target = ref<ShareTarget>()
const sent = ref<ShareView[]>([])
const received = ref<ShareView[]>([])
const pendingCount = computed(() => received.value.filter((s) => s.status === 'pending').length)
const ownedGroups = computed(() => groups.value.filter((group) => group.is_owner))
const managing = computed(() => tab.value === 'sent' || tab.value === 'received')
const actionId = ref('')
const shareError = ref('')
const onlineCount = computed(() => items.value.filter((d) => d.online && !d.revoked_at).length)
const refresh = useRefresh(async (options) => {
  const scope = managing.value ? 'all' : tab.value
  try {
    const [data, g, incoming, outgoing] = await Promise.all([
      get<Page<Device>>(
        `/devices?scope=${scope}&page=${page.value}&q=${encodeURIComponent(q.value)}${groupId.value ? '&group_id=' + groupId.value : ''}${showRevoked.value ? '' : '&revoked=false'}`,
        options,
      ),
      all<Group>('/groups', options),
      all<ShareView>('/shares?direction=received', options),
      tab.value === 'sent' ? all<ShareView>('/shares?direction=sent', options) : [],
    ])
    received.value = incoming
    sent.value = outgoing
    items.value = data.items
    total.value = data.total
    groups.value = g
  } catch (reason) {
    if (reason instanceof ApiError && reason.code === 'not_found') {
      items.value = []
      groups.value = []
      total.value = 0
      groupId.value = ''
    }
    throw reason
  }
})
const { error, loading, ready } = refresh
watch(
  () => route.query.pair,
  (value) => {
    if (value === '1') pairing.value = true
  },
)
watch(pairing, (value) => {
  if (!value && route.query.pair) void router.replace('/devices')
})
function changeTab() {
  shareError.value = ''
  items.value = []
  groupId.value = ''
  q.value = ''
  filterChanged()
}
async function respond(share: ShareView, action: 'accept' | 'reject' | 'leave' | 'revoke') {
  if (actionId.value) return
  const verb = {
    accept: '接受邀请',
    reject: '拒绝邀请',
    leave: '退出共享',
    revoke: share.status === 'pending' ? '撤回邀请' : '取消共享',
  }[action]
  if (action !== 'accept') {
    try {
      await ElMessageBox.confirm(`确定要对「${share.target_name}」${verb}吗？`, verb, { type: 'warning' })
    } catch {
      return
    }
  }
  actionId.value = share.id
  shareError.value = ''
  try {
    const path = '/shares/' + share.id
    if (action === 'revoke') await del(path)
    else await post(path + '/' + action)
    ElMessage.success('已' + verb)
  } catch (reason) {
    shareError.value = reason instanceof Error ? reason.message : '操作失败，请刷新后重试'
  } finally {
    actionId.value = ''
    await refresh()
  }
}
function filterChanged() {
  page.value = 1
  void refresh()
}
async function addGroup() {
  if (!newGroupName.value.trim() || groupBusy.value) return
  groupBusy.value = true
  groupError.value = ''
  try {
    await post('/groups', { name: newGroupName.value.trim() })
    newGroupName.value = ''
    await refresh()
  } catch (reason) {
    groupError.value = reason instanceof Error ? reason.message : '添加失败，请重试'
  } finally {
    groupBusy.value = false
  }
}
async function renameGroup(group: Group) {
  let name: string
  try {
    const result = await ElMessageBox.prompt('填写新的分组名称', '重命名分组', {
      inputValue: group.name,
      inputPattern: /\S/,
      inputErrorMessage: '名称不能为空',
    })
    name = result.value
  } catch {
    return
  }
  try {
    await patch(`/groups/${group.id}`, { name })
    await refresh()
  } catch (reason) {
    groupError.value = reason instanceof Error ? reason.message : '重命名失败'
  }
}
async function deleteGroup(group: Group) {
  try {
    await ElMessageBox.confirm('教室会恢复未分组，历史发布不受影响。', `删除「${group.name}」`, {
      type: 'warning',
    })
  } catch {
    return
  }
  try {
    await request(`/groups/${group.id}`, { method: 'DELETE' })
    await refresh()
  } catch (reason) {
    groupError.value = reason instanceof Error ? reason.message : '删除失败'
  }
}
</script>
<template>
  <LoadNotice :error="error" :loading="loading" @retry="refresh" />
  <section class="panel">
    <el-tabs v-model="tab" @tab-change="changeTab">
      <el-tab-pane label="全部设备" name="all" />
      <el-tab-pane label="我的设备" name="owned" />
      <el-tab-pane label="共享给我的" name="shared" />
      <el-tab-pane label="共享管理" name="sent" />
      <el-tab-pane :label="pendingCount ? '收到的邀请 · ' + pendingCount : '收到的邀请'" name="received" />
    </el-tabs>
    <template v-if="managing">
      <el-alert v-if="shareError" type="error" :title="shareError" @close="shareError = ''" />
      <div class="section-title">
        <h2>{{ tab === 'sent' ? '我发出的共享' : '收到的共享邀请' }}</h2>
        <el-button :loading="loading" @click="refresh">刷新</el-button>
      </div>
      <div class="resource-cards">
        <article v-for="share in tab === 'sent' ? sent : received" :key="share.id" class="resource-card">
          <div class="section-title">
            <strong>{{ share.group_id ? '分组' : '教室' }} · {{ share.target_name }}</strong>
            <el-tag :type="share.status === 'accepted' ? 'success' : 'warning'">
              {{ share.status === 'accepted' ? '已接受' : '等待接受' }}
            </el-tag>
          </div>
          <p>
            {{ tab === 'sent' ? '共享给 ' + share.recipient_username : '来自 ' + share.owner_username }} ·
            {{ formatTime(share.created_at) }}
          </p>
          <p v-if="share.group_id" class="form-hint">包含该分组当前和今后加入的所有设备。</p>
          <p class="muted">{{ permissionText(share.permissions) }}</p>
          <div class="table-actions">
            <template v-if="tab === 'sent'">
              <el-button
                @click="
                  target = {
                    name: share.target_name,
                    edit: share,
                    group_id: share.group_id || undefined,
                    device_id: share.device_id || undefined,
                  }
                "
                >编辑权限</el-button
              >
              <el-button
                type="danger"
                plain
                :loading="actionId === share.id"
                @click="respond(share, 'revoke')"
              >
                {{ share.status === 'pending' ? '撤回邀请' : '取消共享' }}
              </el-button>
            </template>
            <template v-else-if="share.status === 'pending'">
              <el-button type="primary" :loading="actionId === share.id" @click="respond(share, 'accept')"
                >接受邀请</el-button
              >
              <el-button :disabled="!!actionId" @click="respond(share, 'reject')">拒绝</el-button>
            </template>
            <el-button v-else :loading="actionId === share.id" @click="respond(share, 'leave')"
              >退出共享</el-button
            >
          </div>
        </article>
      </div>
      <el-empty
        v-if="ready && !(tab === 'sent' ? sent : received).length"
        :description="tab === 'sent' ? '在教室卡片或管理分组中发起共享' : '还没有收到邀请'"
      />
    </template>
    <template v-else>
      <div class="section-title">
        <div>
          <h2>{{ tab === 'shared' ? '共享给我的教室' : tab === 'owned' ? '我的教室' : '全部教室' }}</h2>
          <p v-if="ready" class="muted">当前筛选共 {{ total }} 台 · 当前页在线 {{ onlineCount }} 台</p>
        </div>
        <div class="table-actions">
          <el-button :disabled="!groups.length" @click="batch = true">分组运维</el-button>
          <el-button @click="manageGroups = true">管理分组</el-button
          ><el-button type="primary" @click="pairing = true">连接教室</el-button>
        </div>
      </div>
      <div class="toolbar devices-filter-bar">
        <el-input
          v-model="q"
          placeholder="搜索教室名称"
          clearable
          class="filter-search"
          @keyup.enter="filterChanged"
          @clear="filterChanged"
        /><el-select
          v-model="groupId"
          clearable
          placeholder="全部分组"
          class="filter-group"
          @change="filterChanged"
          ><el-option
            v-for="group in groups"
            :key="group.id"
            :label="groupLabel(group)"
            :value="group.id" /></el-select
        ><el-switch v-model="showRevoked" active-text="显示旧版撤销记录" @change="filterChanged" /><el-button
          :loading="loading"
          @click="refresh"
          >刷新</el-button
        >
      </div>
      <div class="resource-cards">
        <article v-for="item in items" :key="item.id" class="resource-card">
          <div class="section-title">
            <router-link :to="`/devices/${item.id}`" class="device-name">{{ item.name }}</router-link
            ><el-tag :type="item.revoked_at ? 'danger' : item.online ? 'success' : 'info'">{{
              item.revoked_at ? '已撤销' : item.online ? '在线' : '离线'
            }}</el-tag>
          </div>
          <p>
            {{ sourceLabel(item) }}
            <span v-if="item.is_owner && item.share_count" class="muted">
              · 已共享给 {{ item.share_count }} 人</span
            >
          </p>
          <p v-if="item.permissions.includes('view_details')" class="muted">
            {{ groups.find((g) => g.id === item.group_id)?.name || (item.is_owner ? '未分组' : '单台共享') }}
            · 最近同步
            {{ formatTime(item.last_seen_at) }}
          </p>
          <p v-if="item.channels.length">
            课表
            <ChannelStatus :channel="item.channels.find((c) => c.kind === 'profile' && c.generation > 0)" /> ·
            客户端配置
            <ChannelStatus
              :channel="item.channels.find((c) => c.kind === 'display_config' && c.generation > 0)"
            />
          </p>
          <div class="table-actions">
            <router-link :to="`/devices/${item.id}`"><el-button>查看教室</el-button></router-link
            ><el-button
              v-if="item.is_owner && !item.revoked_at"
              @click="target = { name: item.name, device_id: item.id }"
              >共享</el-button
            >
            <el-popover
              v-if="!item.is_owner"
              trigger="click"
              width="260"
              title="我的有效权限"
              :content="permissionText(item.permissions)"
            >
              <template #reference><el-button>我的权限</el-button></template>
            </el-popover>
            <router-link v-if="canPublish(item)" :to="`/publish?device=${item.id}`"
              ><el-button type="primary" plain>发布到这里</el-button></router-link
            >
          </div>
        </article>
      </div>
      <el-empty
        v-if="ready && !items.length"
        :description="
          tab === 'shared'
            ? '没有符合条件的共享教室'
            : q || groupId
              ? '没有符合条件的教室'
              : '还没有教室，连接后即可发布课表'
        "
        ><el-button v-if="tab !== 'shared' && !q && !groupId" type="primary" @click="pairing = true"
          >连接第一间教室</el-button
        ></el-empty
      >
      <el-pagination
        v-if="total > 20"
        v-model:current-page="page"
        :total="total"
        :page-size="20"
        layout="prev,pager,next,total"
        @current-change="refresh"
      />
    </template>
  </section>
  <ShareDialog v-if="target" :target="target" @saved="refresh" @close="target = undefined" />
  <BatchDeviceOperations v-model="batch" :groups="groups" />
  <PairingWizard v-model="pairing" :groups="ownedGroups" @connected="refresh" />
  <el-dialog v-model="manageGroups" title="管理教室分组" width="520px"
    ><p v-if="groupError" role="alert" class="field-error">{{ groupError }}</p>
    <div class="toolbar">
      <el-input
        v-model="newGroupName"
        maxlength="100"
        placeholder="新分组名称"
        style="flex: 1"
        @keyup.enter="addGroup"
      /><el-button type="primary" :loading="groupBusy" @click="addGroup">添加</el-button>
    </div>
    <el-table :data="ownedGroups"
      ><el-table-column prop="name" label="分组名称" min-width="110" /><el-table-column
        label="操作"
        width="148"
        ><template #default="{ row }"
          ><div class="table-actions">
            <el-button link type="primary" @click="target = { name: row.name, group_id: row.id }"
              >共享</el-button
            >
            <el-button link @click="renameGroup(row)">重命名</el-button
            ><el-button link type="danger" @click="deleteGroup(row)">删除</el-button>
          </div></template
        ></el-table-column
      ></el-table
    ></el-dialog
  >
</template>

<style scoped>
.filter-search {
  max-width: 220px;
}
.filter-group {
  width: 180px;
}
@media (max-width: 720px) {
  .filter-search,
  .filter-group {
    width: 100%;
    max-width: none;
  }
}
</style>
