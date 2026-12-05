<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { get, post } from '../api'
import type { PluginMarketReview, PluginMarketReviewsView, PluginMarketReviewView } from '../wire'

const path = '/plugin-market/reviews'
const filters = [
  { value: 'pending', label: '待审核' },
  { value: 'approved', label: '已上架' },
  { value: 'rejected', label: '已拒绝' },
  { value: 'withdrawn', label: '已下架' },
]
const labels = { approve: '通过并上架', reject: '拒绝投稿', unlist: '下架版本' }
const status = ref('pending')
const reviews = ref<PluginMarketReviewsView>()
const loading = ref(false)
const reviewing = ref('')
const failed = ref(false)

async function loadReviews(page = 1) {
  loading.value = true
  failed.value = false
  try {
    const result = await get<PluginMarketReviewsView>(
      path +
        '?' +
        new URLSearchParams({
          page: String(page),
          status: status.value,
        }),
    )
    const lastPage = Math.max(1, Math.ceil(result.total / result.page_size))
    if (page > lastPage) await loadReviews(lastPage)
    else reviews.value = result
  } catch {
    failed.value = true
  } finally {
    loading.value = false
  }
}

async function moderate(entry: PluginMarketReviewView, decision: PluginMarketReview['decision']) {
  reviewing.value = entry.id
  try {
    let reason = ''
    if (decision !== 'approve') {
      const result = await ElMessageBox.prompt('填写原因，投稿者可以在投稿记录中看到。', labels[decision], {
        inputType: 'textarea',
        confirmButtonText: labels[decision],
        cancelButtonText: '取消',
        inputValidator: (value: string) => {
          const length = value?.trim().length ?? 0
          return (length > 0 && length <= 500) || '请输入 1～500 个字符'
        },
      })
      reason = result.value.trim()
    }
    await post<PluginMarketReviewView>(path + '/' + entry.id, { decision, reason })
    ElMessage.success('审核状态已更新')
    await loadReviews(reviews.value?.page)
  } catch {
    /* The request layer displays API failures. The reason prompt can be cancelled. */
  } finally {
    reviewing.value = ''
  }
}

onMounted(() => void loadReviews())
</script>

<template>
  <div class="toolbar">
    <el-select
      v-model="status"
      aria-label="筛选审核状态"
      style="width: 9rem"
      :disabled="loading || Boolean(reviewing)"
      @change="loadReviews()"
    >
      <el-option v-for="filter in filters" :key="filter.value" :value="filter.value" :label="filter.label" />
    </el-select>
    <el-button :loading="loading" :disabled="Boolean(reviewing)" @click="loadReviews(reviews?.page)"
      >刷新</el-button
    >
  </div>
  <p v-if="failed" role="alert">审核记录加载失败，请刷新重试。</p>
  <el-table v-loading="loading" :data="reviews?.items ?? []" empty-text="当前没有投稿">
    <el-table-column label="插件" min-width="170">
      <template #default="{ row }">
        <strong>{{ row.name }}</strong>
        <div class="muted">{{ row.plugin_id }} · {{ row.version }}</div>
      </template>
    </el-table-column>
    <el-table-column label="GitHub Release" min-width="210">
      <template #default="{ row }">
        <a :href="row.release_url" target="_blank" rel="noopener noreferrer">
          {{ row.repository }} · {{ row.tag }}
        </a>
        <div class="muted">{{ row.asset }}</div>
        <details>
          <summary>权限与摘要</summary>
          <p class="review-digest">
            SHA-256 <code>{{ row.sha256 }}</code>
          </p>
          <pre class="review-permissions">{{ JSON.stringify(row.permissions, null, 2) }}</pre>
        </details>
      </template>
    </el-table-column>
    <el-table-column label="操作" min-width="185">
      <template #default="{ row }">
        <template v-if="row.status === 'pending'">
          <el-button
            type="primary"
            link
            :loading="reviewing === row.id"
            :disabled="loading || Boolean(reviewing)"
            @click="moderate(row, 'approve')"
            >通过并上架</el-button
          >
          <el-button
            type="danger"
            link
            :disabled="loading || Boolean(reviewing)"
            @click="moderate(row, 'reject')"
          >
            拒绝
          </el-button>
        </template>
        <el-button
          v-else-if="row.status === 'approved'"
          type="danger"
          link
          :disabled="loading || Boolean(reviewing)"
          @click="moderate(row, 'unlist')"
          >下架版本</el-button
        >
        <span v-else class="muted">{{ row.reason }}</span>
      </template>
    </el-table-column>
  </el-table>
  <el-pagination
    v-if="reviews && reviews.total > reviews.page_size"
    layout="prev, pager, next"
    :total="reviews.total"
    :page-size="reviews.page_size"
    :current-page="reviews.page"
    :disabled="loading || Boolean(reviewing)"
    @current-change="loadReviews"
  />
</template>

<style scoped>
.review-digest {
  overflow-wrap: anywhere;
}
.review-permissions {
  overflow: auto;
}
</style>
