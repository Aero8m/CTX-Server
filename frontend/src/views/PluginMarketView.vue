<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { useRoute } from 'vue-router'
import { get, post } from '../api'
import { useAuth } from '../store'
import PluginMarketReviews from '../components/PluginMarketReviews.vue'
import type {
  PluginMarketCatalogView,
  PluginMarketDetail,
  PluginMarketSubmissionView,
  PluginMarketSubmissionsView,
  PluginMarketSubmit,
} from '../wire'

const market = '/plugin-market'
const auth = useAuth()
const route = useRoute()
const pluginId = computed(() => (typeof route.params.pluginId === 'string' ? route.params.pluginId : ''))
const tab = ref('catalog')
const search = ref('')
const query = ref('')
const catalog = ref<PluginMarketCatalogView>()
const detail = ref<PluginMarketDetail>()
const submissions = ref<PluginMarketSubmissionsView>()
const form = reactive<PluginMarketSubmit>({ repository: '', tag: '', asset: '' })
const catalogBusy = ref(false)
const submissionsBusy = ref(false)
const submitting = ref(false)
const catalogError = ref(false)
const submissionsError = ref(false)
const statusLabels = {
  pending: '待审核',
  approved: '已上架',
  rejected: '已拒绝',
  withdrawn: '已下架',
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
    submissions.value = await get<PluginMarketSubmissionsView>(market + '/submissions?page=' + page)
  } catch {
    submissionsError.value = true
  } finally {
    submissionsBusy.value = false
  }
}

function switchTab(value: string | number) {
  if (value === 'submissions') void loadSubmissions()
}

async function submit() {
  if (submitting.value) return
  submitting.value = true
  try {
    const result = await post<PluginMarketSubmissionView>(market + '/submissions', {
      repository: form.repository.trim(),
      tag: form.tag.trim(),
      asset: form.asset.trim(),
    })
    ElMessage.success('投稿状态：' + statusLabels[result.status])
    form.repository = form.tag = form.asset = ''
    await loadSubmissions()
  } catch {
    /* The request layer displays the error and the form keeps its values. */
  } finally {
    submitting.value = false
  }
}

onMounted(() => void loadCatalog())
</script>

<template>
  <section v-if="pluginId" class="panel" v-loading="catalogBusy">
    <router-link to="/plugins" class="market-link">返回插件市场</router-link>
    <template v-if="detail">
      <h2>{{ detail.name }}</h2>
      <p class="muted">{{ detail.plugin_id }} · 插件 API v{{ detail.api_version }}</p>
      <p v-if="detail.description" class="market-description">{{ detail.description }}</p>
      <details v-if="Object.keys(detail.permissions).length">
        <summary>查看 {{ detail.version }} 的插件权限</summary>
        <pre class="market-permissions">{{ JSON.stringify(detail.permissions, null, 2) }}</pre>
      </details>
      <el-table :data="detail.versions">
        <el-table-column prop="version" label="版本" min-width="130" />
        <el-table-column label="大小" min-width="100">
          <template #default="{ row }">{{ (row.size / 1024).toFixed(1) }} KiB</template>
        </el-table-column>
        <el-table-column label="下载" min-width="115">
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
            <li v-for="plugin in catalog.items" :key="plugin.plugin_id">
              <router-link :to="'/plugins/' + encodeURIComponent(plugin.plugin_id)" class="market-link">
                {{ plugin.name }}
              </router-link>
              <span class="muted">{{ plugin.plugin_id }} · {{ plugin.version }}</span>
              <p v-if="plugin.description" class="market-description">{{ plugin.description }}</p>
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
      <el-tab-pane label="我的投稿" name="submissions">
        <p v-if="!auth.account">
          <router-link :to="{ path: '/login', query: { from: 'plugins' } }" class="market-link"
            >登录或注册</router-link
          >
          后可投稿并查看审核结果。
        </p>
        <template v-else>
          <p class="muted">公开 GitHub 仓库可直接投稿。请填写已发布的 Release 标签和插件包附件名。</p>
          <el-form class="market-submission" label-position="top" @submit.prevent="submit">
            <el-form-item label="GitHub 仓库"
              ><el-input v-model="form.repository" required maxlength="140" placeholder="所有者/仓库"
            /></el-form-item>
            <el-form-item label="Release 标签"
              ><el-input v-model="form.tag" required maxlength="255" placeholder="v1.0.0"
            /></el-form-item>
            <el-form-item label="附件名"
              ><el-input v-model="form.asset" required maxlength="255" placeholder="plugin.ctxpkg"
            /></el-form-item>
            <el-button type="primary" native-type="submit" :loading="submitting">提交审核</el-button>
          </el-form>
          <div class="toolbar market-submission-heading">
            <h2 class="grow">投稿记录</h2>
            <el-button :loading="submissionsBusy" @click="loadSubmissions(submissions?.page)">刷新</el-button>
          </div>
          <p v-if="submissionsError" role="alert">投稿记录加载失败。请刷新重试。</p>
          <el-table :data="submissions?.items ?? []" v-loading="submissionsBusy" empty-text="暂无投稿">
            <el-table-column prop="name" label="插件" min-width="130" />
            <el-table-column prop="repository" label="仓库" min-width="165" />
            <el-table-column prop="version" label="版本" min-width="100" />
            <el-table-column label="状态" min-width="140">
              <template #default="{ row }">
                {{ statusLabels[row.status as keyof typeof statusLabels] }}
                <span v-if="row.reason" class="muted"> · {{ row.reason }}</span>
              </template>
            </el-table-column>
          </el-table>
          <el-pagination
            v-if="submissions && submissions.total > submissions.page_size"
            layout="prev, pager, next"
            :total="submissions.total"
            :page-size="submissions.page_size"
            :current-page="submissions.page"
            :disabled="submissionsBusy"
            @current-change="loadSubmissions"
          />
        </template>
      </el-tab-pane>
      <el-tab-pane v-if="auth.account?.can_review_plugins" label="审核管理" name="reviews" lazy>
        <PluginMarketReviews />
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
.market-permissions {
  overflow: auto;
}
.market-submission {
  max-width: 36rem;
}
.market-submission-heading {
  margin-top: 1.5rem;
}
</style>
