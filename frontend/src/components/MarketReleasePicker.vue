<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { get } from '../api'
import type { MarketSelection } from '../types'
import type { PluginMarketCatalogView, PluginMarketDetail, PluginMarketListing } from '../wire'

const selection = defineModel<MarketSelection>()
const pluginId = ref('')
const releaseId = ref('')
const listings = ref<PluginMarketListing[]>([])
const detail = ref<PluginMarketDetail>()
const searching = ref(false)
const loading = ref(false)
const searchError = ref('')
const detailError = ref('')
let searchRequest = 0
let detailRequest = 0

async function search(query: string) {
  const request = ++searchRequest
  searching.value = true
  searchError.value = ''
  try {
    const data = await get<PluginMarketCatalogView>(
      '/plugin-market/catalog?page_size=30&q=' + encodeURIComponent(query.trim()),
      { background: true },
    )
    if (request === searchRequest) listings.value = data.items
  } catch (error) {
    if (request === searchRequest) searchError.value = error instanceof Error ? error.message : '无法加载插件市场'
  } finally {
    if (request === searchRequest) searching.value = false
  }
}

function chooseRelease(id: string) {
  releaseId.value = id
  const release = detail.value?.releases.find((item) => item.id === id)
  selection.value = release ? { pluginId: pluginId.value, release } : undefined
}

async function choosePlugin(id: string, preferredRelease = '') {
  const request = ++detailRequest
  pluginId.value = id
  detail.value = undefined
  detailError.value = ''
  chooseRelease('')
  loading.value = !!id
  if (!id) return
  try {
    const item = await get<PluginMarketDetail>(
      '/plugin-market/catalog/' + encodeURIComponent(id),
      { background: true },
    )
    if (request !== detailRequest) return
    detail.value = item
    chooseRelease(item.releases.find((release) => release.id === preferredRelease)?.id || item.releases[0]?.id || '')
  } catch (error) {
    if (request === detailRequest) detailError.value = error instanceof Error ? error.message : '无法加载发布版本'
  } finally {
    if (request === detailRequest) loading.value = false
  }
}

function loadCatalog(open: boolean) {
  if (open && !searching.value && !listings.value.length) void search('')
}

onMounted(() => {
  if (selection.value) void choosePlugin(selection.value.pluginId, selection.value.release.id)
})
</script>

<template>
  <div class="client-toolbar">
    <el-select
      :model-value="pluginId"
      filterable
      remote
      clearable
      placeholder="搜索市场插件"
      aria-label="市场插件"
      :remote-method="search"
      :loading="searching"
      @visible-change="loadCatalog"
      @change="choosePlugin"
    >
      <el-option v-if="detail && !listings.some((item) => item.plugin_id === pluginId)"
        :label="detail.name" :value="pluginId" />
      <el-option v-for="item in listings" :key="item.plugin_id"
        :label="`${item.name} · ${item.plugin_id}`" :value="item.plugin_id" />
    </el-select>
    <el-select :model-value="releaseId" placeholder="选择发布版本" aria-label="市场发布版本"
      :loading="loading" :disabled="!detail" @change="chooseRelease">
      <el-option v-for="item in detail?.releases" :key="item.id" :value="item.id"
        :label="`${item.version} · 包版本 ${item.package_version}`" />
    </el-select>
  </div>
  <p v-if="detailError || searchError" class="form-hint" role="alert">{{ detailError || searchError }}</p>
</template>
