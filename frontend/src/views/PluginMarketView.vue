<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useRoute } from 'vue-router'
import { del, get, post } from '../api'
import { elaIconChar } from '../elaIcons'
import { useAuth } from '../store'
import type {
  PluginMarketCatalogView,
  PluginMarketDetail,
  PluginMarketSubmissionView,
  PluginMarketSubmissionsView,
  PluginMarketSubmit,
  PluginMarketUnlist,
} from '../wire'

const market = '/plugin-market'
const auth = useAuth()
const route = useRoute()
const isAdmin = computed(() => Boolean(auth.account?.can_manage_plugins))
const pluginId = computed(() => (typeof route.params.pluginId === 'string' ? route.params.pluginId : ''))
const tab = ref('catalog')
const search = ref('')
const query = ref('')
const catalog = ref<PluginMarketCatalogView>()
const detail = ref<PluginMarketDetail>()
const submissions = ref<PluginMarketSubmissionsView>()
const repository = ref('')
const catalogBusy = ref(false)
const submissionsBusy = ref(false)
const submitting = ref(false)
const actingId = ref('')
const catalogError = ref(false)
const submissionsError = ref(false)
const brokenIcons = ref<Record<string, boolean>>({})
const statusLabels: Record<string, string> = {
  approved: '已上架',
  withdrawn: '已下架',
}

function markIconBroken(key: string) {
  brokenIcons.value[key] = true
}

async function loadCatalog(page = 1) {
  catalogBusy.value = true
  catalogError.value = false
  try {
    if (pluginId.value) {
      detail.value = await get<PluginMarketDetail>(market + '/catalog/' + encodeURIComponent(pluginId.value))
    } else {
      const params = new URLSearchParams({ page: String(page), q: query.value })
      catalog.value = await get<PluginMarketCatalogView>(market + '/catalog?' + params)
    }
  } catch {
    catalogError.value = true
  } finally {
    catalogBusy.value = false
  }
}

function searchCatalog() {
  query.value = search.value.trim()
  void loadCatalog()
}

async function loadSubmissions(page = 1) {
  submissionsBusy.value = true
  submissionsError.value = false
  try {
    const result = await get<PluginMarketSubmissionsView>(market + '/submissions?page=' + page)
    const lastPage = Math.max(1, Math.ceil(result.total / result.page_size))
    if (page > lastPage) await loadSubmissions(lastPage)
    else submissions.value = result
  } catch {
    submissionsError.value = true
  } finally {
    submissionsBusy.value = false
  }
}

function switchTab(value: string | number) {
  if (value === 'submissions') void loadSubmissions(submissions.value?.page ?? 1)
  else if (value === 'catalog') void loadCatalog(catalog.value?.page ?? 1)
}

async function submit() {
  if (submitting.value) return
  submitting.value = true
  try {
    const payload: PluginMarketSubmit = { repository: repository.value.trim() }
    const result = await post<PluginMarketSubmissionView>(market + '/submissions', payload)
    if (result.status === 'approved') {
      ElMessage.success('插件已上架')
    } else {
      ElMessage.info('该版本当前为已下架状态，可在下方列表中重新上架')
    }
    repository.value = ''
    await loadSubmissions()
  } catch {
    /* The request layer displays the error and the form keeps its values. */
  } finally {
    submitting.value = false
  }
}

async function unlistPlugin(entry: PluginMarketSubmissionView) {
  if (actingId.value) return
  actingId.value = entry.id
  try {
    const prompt = await ElMessageBox.prompt('可填写下架原因（选填），用户将无法再从市场下载此版本。', '下架插件版本', {
      inputType: 'textarea',
      inputPlaceholder: '选填，最多 500 个字符',
      confirmButtonText: '确认下架',
      cancelButtonText: '取消',
      inputValidator: (value: string) => {
        const length = value?.trim().length ?? 0
        return length <= 500 || '不能超过 500 个字符'
      },
    })
    const payload: PluginMarketUnlist = { reason: (prompt.value ?? '').trim() }
    await post<PluginMarketSubmissionView>(`${market}/submissions/${entry.id}/unlist`, payload)
    ElMessage.success('插件版本已下架')
    await loadSubmissions(submissions.value?.page)
  } catch {
    /* Prompt cancellation or API failure handled cleanly. */
  } finally {
    actingId.value = ''
  }
}

async function publishPlugin(entry: PluginMarketSubmissionView) {
  if (actingId.value) return
  actingId.value = entry.id
  try {
    await post<PluginMarketSubmissionView>(`${market}/submissions/${entry.id}/publish`)
    ElMessage.success('插件版本已重新上架')
    await loadSubmissions(submissions.value?.page)
  } catch {
    /* The request layer displays API failures. */
  } finally {
    actingId.value = ''
  }
}

async function deletePlugin(entry: PluginMarketSubmissionView) {
  if (actingId.value) return
  actingId.value = entry.id
  try {
    await ElMessageBox.confirm(
      `确定删除「${entry.name} ${entry.version}」吗？删除后将从插件市场移除且无法恢复记录。`,
      '删除插件版本',
      {
        type: 'warning',
        confirmButtonText: '确认删除',
        cancelButtonText: '取消',
      },
    )
    await del(`${market}/submissions/${entry.id}`)
    ElMessage.success('插件版本记录已删除')
    await loadSubmissions(submissions.value?.page)
  } catch {
    /* Confirmation cancellation or API failure handled cleanly. */
  } finally {
    actingId.value = ''
  }
}

onMounted(() => void loadCatalog())
</script>

<template>
  <template v-if="pluginId">
    <router-link to="/plugins" class="text-link">← 返回插件市场</router-link>
    <section class="panel" v-loading="catalogBusy">
      <template v-if="detail">
        <div class="market-detail-header">
          <div class="market-icon market-icon-lg" aria-hidden="true">
            <img
              v-if="detail.icon_path && !brokenIcons['detail:' + detail.plugin_id]"
              :src="detail.icon_path"
              alt=""
              @error="markIconBroken('detail:' + detail.plugin_id)"
            />
            <span v-else-if="elaIconChar(detail.icon)" class="market-ela-icon">{{ elaIconChar(detail.icon) }}</span>
            <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
              <path
                d="M14 4.5a2 2 0 1 1 3 1.73V9h2.27a2 2 0 1 1 0 3.46V15a2 2 0 0 1-2 2h-2.54v2.27a2 2 0 1 1-3.46 0V17H6a2 2 0 0 1-2-2v-3h2.27a2 2 0 1 0 0-3.46V6a2 2 0 0 1 2-2h5.73Z"
              />
            </svg>
          </div>
          <div class="market-detail-meta">
            <h2>{{ detail.name }}</h2>
            <p class="muted">{{ detail.author }} · {{ detail.plugin_id }} · 插件 API v{{ detail.api_version }}</p>
          </div>
        </div>
        <p v-if="detail.description" class="market-description">{{ detail.description }}</p>
        <details v-if="Object.keys(detail.permissions).length">
          <summary>查看 {{ detail.release_version }} 的插件权限</summary>
          <pre class="market-permissions">{{ JSON.stringify(detail.permissions, null, 2) }}</pre>
        </details>
        <el-table :data="detail.releases">
          <el-table-column prop="version" label="版本" min-width="96" />
          <el-table-column label="大小" min-width="78">
            <template #default="{ row }">{{ (row.size / 1024).toFixed(1) }} KiB</template>
          </el-table-column>
          <el-table-column label="下载" min-width="92">
            <template #default="{ row }">
              <a :href="row.download_path" download class="market-link">下载插件包</a>
            </template>
          </el-table-column>
        </el-table>
        <p class="muted">下载后在 ClassTopLand Next 的插件中心打开插件包，审阅权限并确认安装。</p>
      </template>
      <template v-else-if="catalogError">
        <p role="alert">插件详情加载失败。</p>
        <el-button @click="loadCatalog()">重试</el-button>
      </template>
    </section>
  </template>

  <section v-else class="panel">
    <el-tabs v-model="tab" @tab-change="switchTab">
      <el-tab-pane label="浏览插件" name="catalog">
        <form class="toolbar" @submit.prevent="searchCatalog">
          <el-input
            v-model="search"
            class="grow"
            maxlength="128"
            aria-label="搜索插件"
            placeholder="输入插件名称或 ID"
            clearable
          />
          <el-button type="primary" native-type="submit" :loading="catalogBusy">搜索</el-button>
        </form>
        <div v-loading="catalogBusy">
          <ul v-if="catalog?.items.length" class="market-list">
            <li v-for="plugin in catalog.items" :key="plugin.plugin_id" class="market-item">
              <div class="market-icon" aria-hidden="true">
                <img
                  v-if="plugin.icon_path && !brokenIcons['catalog:' + plugin.plugin_id]"
                  :src="plugin.icon_path"
                  alt=""
                  @error="markIconBroken('catalog:' + plugin.plugin_id)"
                />
                <span v-else-if="elaIconChar(plugin.icon)" class="market-ela-icon">{{ elaIconChar(plugin.icon) }}</span>
                <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
                  <path
                    d="M14 4.5a2 2 0 1 1 3 1.73V9h2.27a2 2 0 1 1 0 3.46V15a2 2 0 0 1-2 2h-2.54v2.27a2 2 0 1 1-3.46 0V17H6a2 2 0 0 1-2-2v-3h2.27a2 2 0 1 0 0-3.46V6a2 2 0 0 1 2-2h5.73Z"
                  />
                </svg>
              </div>
              <div class="market-item-body">
                <router-link :to="'/plugins/' + encodeURIComponent(plugin.plugin_id)" class="market-link">
                  {{ plugin.name }}
                </router-link>
                <span class="muted">{{ plugin.author }} · {{ plugin.release_version }}</span>
                <p v-if="plugin.description" class="market-description">{{ plugin.description }}</p>
              </div>
            </li>
          </ul>
          <el-empty v-else-if="!catalogBusy && !catalogError" description="没有找到已上架的插件" />
          <p v-if="catalogError" role="alert">目录加载失败。请重试搜索。</p>
          <el-pagination
            v-if="catalog && catalog.total > catalog.page_size"
            layout="prev, pager, next"
            :total="catalog.total"
            :page-size="catalog.page_size"
            :current-page="catalog.page"
            :disabled="catalogBusy"
            @current-change="loadCatalog"
          />
        </div>
      </el-tab-pane>
      <el-tab-pane :label="isAdmin ? '插件管理' : '我的插件'" name="submissions">
        <p v-if="!auth.account">
          <router-link :to="{ path: '/login', query: { from: 'plugins' } }" class="market-link"
            >登录或注册</router-link
          >
          后可发布并管理自己的插件。
        </p>
        <template v-else>
          <p class="muted">市场会从 GitHub 的最新正式 Release 选取第一个 .ctxpkg 附件并立即上架。</p>
          <p v-if="isAdmin" class="muted">
            当前账号具有市场管理员权限，下方展示所有用户投稿的插件版本，可直接下架、重新上架或删除。
          </p>
          <el-form class="market-submission" label-position="top" @submit.prevent="submit">
            <el-form-item label="GitHub 仓库"
              ><el-input v-model="repository" required maxlength="140" placeholder="所有者/仓库"
            /></el-form-item>
            <el-button type="primary" native-type="submit" :loading="submitting">发布插件</el-button>
          </el-form>
          <div class="toolbar market-submission-heading">
            <h2 class="grow">{{ isAdmin ? '全部已发布版本' : '已发布版本' }}</h2>
            <el-button :loading="submissionsBusy" :disabled="Boolean(actingId)" @click="loadSubmissions(submissions?.page)"
              >刷新</el-button
            >
          </div>
          <p v-if="submissionsError" role="alert">插件记录加载失败。请刷新重试。</p>
          <div v-loading="submissionsBusy" class="market-submissions">
            <template v-if="submissions?.items.length">
              <div class="market-submissions-head" :class="{ 'is-admin': isAdmin }" aria-hidden="true">
                <span>插件</span>
                <span v-if="isAdmin">发布者</span>
                <span>GitHub Release</span>
                <span>状态</span>
                <span>操作</span>
              </div>
              <article
                v-for="row in submissions.items"
                :key="row.id"
                class="market-submission-row"
                :class="{ 'is-admin': isAdmin }"
              >
                <div class="market-table-plugin">
                  <div class="market-icon market-icon-sm" aria-hidden="true">
                    <img
                      v-if="row.icon_path && !brokenIcons['sub:' + row.id]"
                      :src="row.icon_path"
                      alt=""
                      @error="markIconBroken('sub:' + row.id)"
                    />
                    <span v-else-if="elaIconChar(row.icon)" class="market-ela-icon">{{ elaIconChar(row.icon) }}</span>
                    <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
                      <path
                        d="M14 4.5a2 2 0 1 1 3 1.73V9h2.27a2 2 0 1 1 0 3.46V15a2 2 0 0 1-2 2h-2.54v2.27a2 2 0 1 1-3.46 0V17H6a2 2 0 0 1-2-2v-3h2.27a2 2 0 1 0 0-3.46V6a2 2 0 0 1 2-2h5.73Z"
                      />
                    </svg>
                  </div>
                  <div class="market-detail-meta">
                    <router-link
                      v-if="row.status === 'approved'"
                      :to="'/plugins/' + encodeURIComponent(row.plugin_id)"
                      class="market-link"
                      >{{ row.name }}</router-link
                    >
                    <strong v-else>{{ row.name }}</strong>
                    <div class="muted">{{ row.plugin_id }} · {{ row.version }}</div>
                  </div>
                </div>
                <div v-if="isAdmin" class="market-sub-cell">
                  <span class="market-sub-label">发布者</span>
                  <span>{{ row.owner_username || '—' }}</span>
                </div>
                <div class="market-sub-cell">
                  <span class="market-sub-label">GitHub Release</span>
                  <div class="market-detail-meta">
                    <a :href="row.release_url" target="_blank" rel="noopener noreferrer">
                      {{ row.repository }}
                    </a>
                    <div class="muted">{{ row.asset }}</div>
                    <details>
                      <summary>权限与摘要</summary>
                      <p class="market-digest">
                        SHA-256 <code>{{ row.sha256 }}</code>
                      </p>
                      <pre class="market-permissions">{{ JSON.stringify(row.permissions, null, 2) }}</pre>
                    </details>
                  </div>
                </div>
                <div class="market-sub-cell">
                  <span class="market-sub-label">状态</span>
                  <div>
                    <el-tag :type="row.status === 'approved' ? 'success' : 'info'" size="small">
                      {{ statusLabels[row.status] ?? row.status }}
                    </el-tag>
                    <span v-if="row.reason" class="muted"> · {{ row.reason }}</span>
                  </div>
                </div>
                <div class="market-sub-actions">
                  <el-button
                    v-if="row.status === 'approved'"
                    type="danger"
                    link
                    :loading="actingId === row.id"
                    :disabled="submissionsBusy || Boolean(actingId)"
                    @click="unlistPlugin(row)"
                    >下架</el-button
                  >
                  <el-button
                    v-else
                    type="primary"
                    link
                    :loading="actingId === row.id"
                    :disabled="submissionsBusy || Boolean(actingId)"
                    @click="publishPlugin(row)"
                    >重新上架</el-button
                  >
                  <el-button
                    type="danger"
                    link
                    :loading="actingId === row.id"
                    :disabled="submissionsBusy || Boolean(actingId)"
                    @click="deletePlugin(row)"
                    >删除</el-button
                  >
                </div>
              </article>
            </template>
            <el-empty v-else-if="!submissionsBusy && !submissionsError" description="暂未发布插件" :image-size="60" />
          </div>
          <el-pagination
            v-if="submissions && submissions.total > submissions.page_size"
            layout="prev, pager, next"
            :total="submissions.total"
            :page-size="submissions.page_size"
            :current-page="submissions.page"
            :disabled="submissionsBusy || Boolean(actingId)"
            @current-change="loadSubmissions"
          />
        </template>
      </el-tab-pane>
    </el-tabs>
  </section>
</template>

<style scoped>
.market-list {
  padding: 0;
  margin: 0 0 1rem;
  list-style: none;
}
.market-list li {
  padding: 1rem 0;
  border-bottom: 1px solid var(--el-border-color-light);
}
.market-item {
  display: flex;
  align-items: flex-start;
  gap: 0.875rem;
}
.market-item-body {
  min-width: 0;
  flex: 1;
}
.market-detail-header {
  display: flex;
  align-items: center;
  gap: 1rem;
  margin-bottom: 0.75rem;
}
.market-detail-header h2,
.market-detail-header p {
  margin: 0;
}
.market-detail-header p {
  margin-top: 0.25rem;
}
.market-table-plugin {
  display: flex;
  align-items: center;
  gap: 0.625rem;
}
.market-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  width: 44px;
  height: 44px;
  padding: 5px;
  border-radius: 10px;
  border: 1px solid var(--line);
  background: var(--subtle);
  color: var(--el-color-primary);
}
.market-icon-lg {
  width: 56px;
  height: 56px;
  padding: 6px;
  border-radius: 12px;
}
.market-icon-sm {
  width: 34px;
  height: 34px;
  padding: 4px;
  border-radius: 8px;
}
.market-icon img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: contain;
}
@font-face {
  font-family: 'ElaAwesome';
  src: url('../assets/ElaAwesome.ttf') format('truetype');
  font-weight: normal;
  font-style: normal;
  font-display: block;
}
.market-ela-icon {
  font-family: 'ElaAwesome', sans-serif;
  font-size: 24px;
  line-height: 1;
  user-select: none;
}
.market-icon-lg .market-ela-icon {
  font-size: 30px;
}
.market-icon-sm .market-ela-icon {
  font-size: 18px;
}
.market-icon svg {
  width: 24px;
  height: 24px;
}
.market-icon-lg svg {
  width: 30px;
  height: 30px;
}
.market-icon-sm svg {
  width: 18px;
  height: 18px;
}
.market-list li .muted {
  display: block;
  margin-top: 0.25rem;
}
.market-link {
  color: var(--el-color-primary);
  font-weight: 600;
}
.market-description {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.market-digest {
  overflow-wrap: anywhere;
}
.market-permissions {
  overflow: auto;
}
.market-submission {
  max-width: 36rem;
}
.market-submission-heading {
  margin-top: 1.5rem;
}
.market-detail-meta {
  min-width: 0;
  overflow-wrap: anywhere;
}
.market-submissions {
  display: grid;
}
.market-submissions-head,
.market-submission-row {
  display: grid;
  grid-template-columns: minmax(0, 1.3fr) minmax(0, 1.3fr) minmax(0, 0.8fr) 128px;
  gap: 10px 14px;
  align-items: start;
  padding: 12px 8px;
  border-bottom: 1px solid var(--el-border-color-light);
  font-size: 13px;
}
.market-submissions-head.is-admin,
.market-submission-row.is-admin {
  grid-template-columns: minmax(0, 1.2fr) minmax(0, 0.7fr) minmax(0, 1.2fr) minmax(0, 0.8fr) 128px;
}
.market-submissions-head {
  font-weight: 500;
  color: var(--muted);
  background: var(--subtle);
}
.market-sub-label {
  display: none;
  font-size: 12px;
  color: var(--muted);
}
.market-sub-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
@media (max-width: 720px) {
  .market-submissions {
    gap: 12px;
  }
  .market-submissions-head {
    display: none;
  }
  .market-submission-row,
  .market-submission-row.is-admin {
    grid-template-columns: minmax(0, 1fr);
    gap: 10px;
    padding: 14px;
    border: 1px solid var(--line);
    border-radius: 10px;
    background: var(--subtle);
  }
  .market-sub-cell {
    display: grid;
    gap: 4px;
  }
  .market-sub-label {
    display: block;
  }
  .market-sub-actions {
    padding-top: 8px;
    border-top: 1px solid var(--line);
  }
  .market-submission .el-button {
    width: 100%;
  }
}
</style>
