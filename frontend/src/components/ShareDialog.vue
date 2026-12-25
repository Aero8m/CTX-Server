<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { post, patch } from '../api'
import {
  categories,
  permissionLabels,
  presets,
  scheduleActions,
  sensitive,
  type Permission,
  type ShareTarget,
} from '../sharing'

const props = defineProps<{ target: ShareTarget }>()
const emit = defineEmits<{ close: []; saved: [] }>()
const open = ref(true)
const username = ref(props.target.edit?.recipient_username || '')
const selected = ref<Permission[]>([...(props.target.edit?.permissions || presets.仅查看)])
const busy = ref(false)
const error = ref('')
const preset = ref(props.target.edit ? '自定义' : '仅查看')
const hasSensitive = computed(() => selected.value.some((p) => sensitive.includes(p)))
const needsCalendar = computed(() => scheduleActions.some((v) => selected.value.includes(v)))
function choose(name: string) {
  if (presets[name]) selected.value = [...presets[name]]
}
function toggle(items: Permission[], checked: boolean) {
  preset.value = '自定义'
  selected.value = checked
    ? [...new Set([...selected.value, ...items])]
    : selected.value.filter((p) => !items.includes(p))
}
async function save() {
  if (busy.value || !username.value.trim() || !selected.value.length) return
  busy.value = true
  error.value = ''
  const { device_id, group_id, edit } = props.target
  try {
    const permissions = selected.value
    if (edit) await patch('/shares/' + edit.id, { permissions })
    else await post('/shares', { username: username.value.trim(), device_id, group_id, permissions })
    ElMessage.success(edit ? '共享权限已更新' : '已发送邀请，等待对方接受')
    open.value = false
    emit('saved')
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : '保存失败，请重试'
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <el-dialog
    v-model="open"
    append-to-body
    align-center
    width="min(610px, 94vw)"
    :title="target.edit ? '编辑共享权限' : target.group_id ? '共享分组' : '共享教室'"
    :close-on-click-modal="false"
    :close-on-press-escape="!busy"
    :show-close="!busy"
    @closed="emit('close')"
  >
    <div class="share-form">
      <strong>{{ target.group_id ? '分组' : '教室' }} · {{ target.name }}</strong>
      <p v-if="target.group_id" class="form-hint">
        当前和今后加入此分组的设备都会共享。移出后，单台授权仍然有效。
      </p>
      <el-form label-position="top" :disabled="busy" @submit.prevent="save">
        <div class="share-fields">
          <el-form-item label="成员用户名">
            <el-input
              v-model="username"
              :disabled="!!target.edit"
              placeholder="输入已注册的用户名"
              maxlength="32"
            />
          </el-form-item>
          <el-form-item label="权限预设">
            <el-select v-model="preset" @change="choose">
              <el-option v-for="name in [...Object.keys(presets), '自定义']" :key="name" :value="name" />
            </el-select>
          </el-form-item>
        </div>
        <div v-for="category in categories" :key="category.name" class="share-section">
          <el-checkbox
            :model-value="category.items.every((p) => selected.includes(p))"
            :indeterminate="
              category.items.some((p) => selected.includes(p)) &&
              !category.items.every((p) => selected.includes(p))
            "
            @change="toggle(category.items, !!$event)"
            ><strong>{{ category.name }}</strong></el-checkbox
          >
          <el-checkbox-group v-model="selected" class="share-fields" @change="preset = '自定义'">
            <el-checkbox v-for="p in category.items" :key="p" :value="p">
              {{ permissionLabels[p] }}
            </el-checkbox>
          </el-checkbox-group>
        </div>
      </el-form>
      <p class="form-hint">
        多份授权取并集。回滚还需要对应的发布权限。{{ needsCalendar ? '调课包含读取当前课表的权限。' : '' }}
      </p>
      <el-alert
        v-if="hasSensitive"
        type="warning"
        :closable="false"
        title="包含截屏或系统管理权限，请仅授予可信成员。"
      />
    </div>
    <template #footer>
      <el-alert v-if="error" type="error" :title="error" :closable="false" />
      <div class="share-footer">
        <span class="muted">已选 {{ selected.length }} 项</span>
        <el-button :disabled="busy" @click="open = false">取消</el-button>
        <el-button
          type="primary"
          :loading="busy"
          :disabled="!username.trim() || !selected.length"
          @click="save"
        >
          {{ target.edit ? '保存权限' : '发送邀请' }}
        </el-button>
      </div>
    </template>
  </el-dialog>
</template>
<style scoped>
.share-form {
  max-height: calc(100dvh - 200px);
  overflow-y: auto;
  padding-right: 10px;
  overflow-wrap: anywhere;
}
.share-form > strong {
  display: block;
  margin-bottom: 12px;
}
.share-fields {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 155px), 1fr));
  gap: 0 12px;
}
.share-section {
  border-top: 1px solid var(--line);
  padding: 7px 0;
}
.share-section .el-checkbox {
  margin: 0;
}
.share-footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-top: 10px;
}
.share-footer span {
  margin-right: auto;
}
@media (max-width: 720px) {
  .share-form {
    max-height: none;
    overflow: visible;
    padding-right: 0;
  }
  .share-footer {
    width: 100%;
    margin-top: 0;
  }
}
</style>
