<script setup lang="ts">
import { actions, conditions, type FlowNode } from '../automation'
const props = withDefaults(defineProps<{ nodes: FlowNode[]; test?: boolean; depth?: number }>(), { depth: 0 })
const fields = ['a', 'b', 'c'] as const
const comparisons = ['==', '!=', '>', '>=', '<', '<=', 'contains']
function create(type: string): FlowNode {
  const node: FlowNode = { type }
  if (['if', 'any', 'not', 'all'].includes(type)) node.tests = [{ type: '科目', op: '==', a: '' }]
  if (type === 'if' || type === 'loop') node.steps = []
  if (type === 'if') node.else = []
  if (type === 'wait' || type === 'loop') node.a = '1'
  return node
}
function move(i: number, delta: number) {
  props.nodes.splice(i + delta, 0, ...props.nodes.splice(i, 1))
}
</script>
<template>
  <div class="flow-list">
    <div v-for="(node, i) in nodes" :key="i" class="flow-node">
      <div class="flow-row">
        <small>{{ i + 1 }}</small>
        <el-select :model-value="node.type" filterable aria-label="类型" @change="nodes[i] = create($event)">
          <el-option v-if="node.type === 'plugin'" label="插件扩展（保留配置）" value="plugin" disabled />
          <el-option
            v-for="(option, key) in test ? conditions : actions"
            :key="key"
            :value="key"
            :label="option[0]"
            :disabled="depth >= 12 && ['loop', 'if', 'all', 'any', 'not'].includes(String(key))"
          />
        </el-select>
        <el-button-group>
          <el-button size="small" aria-label="上移" :disabled="!i" @click="move(i, -1)">↑</el-button>
          <el-button size="small" aria-label="下移" :disabled="i === nodes.length - 1" @click="move(i, 1)"
            >↓</el-button
          >
          <el-button size="small" @click="nodes.splice(i, 1)">移除</el-button>
        </el-button-group>
      </div>
      <p v-if="node.type === 'plugin'" class="form-hint">
        {{ node.plugin }} · {{ node.id }}，由设备插件解析参数
      </p>
      <el-select
        v-if="test && !node.tests && node.type !== 'plugin'"
        :model-value="node.op || '=='"
        @change="node.op = $event"
        aria-label="比较方式"
      >
        <el-option v-for="op in comparisons" :key="op" :value="op" :label="op === 'contains' ? '包含' : op" />
      </el-select>
      <label v-for="(label, j) in (test ? conditions : actions)[node.type || '']?.slice(1)" :key="label">
        {{ label }}
        <el-input
          v-model="node[fields[j]]"
          :type="['cmd', 'powershell', 'post', 'notify'].includes(node.type || '') ? 'textarea' : 'text'"
          :autosize="{ minRows: 1, maxRows: 6 }"
        />
      </label>
      <el-input
        v-if="!test && (node.save || ['cmd', 'powershell', 'get', 'post', 'set'].includes(node.type || ''))"
        v-model="node.save"
        placeholder="保存结果到变量（可选）"
      />
      <template v-if="node.tests"
        ><strong>如果</strong><FlowNodes :nodes="node.tests" test :depth="depth + 1"
      /></template>
      <template v-if="node.steps"
        ><strong>{{ node.type === 'loop' ? '循环内容' : '那么' }}</strong
        ><FlowNodes :nodes="node.steps" :depth="depth + 1"
      /></template>
      <template v-if="node.else"
        ><strong>否则</strong><FlowNodes :nodes="node.else" :depth="depth + 1"
      /></template>
    </div>
    <el-button plain @click="nodes.push(create(test ? '科目' : 'notify'))"
      >＋ 添加{{ test ? '条件' : '动作' }}</el-button
    >
  </div>
</template>
<style scoped>
.flow-list,
.flow-node {
  display: grid;
  gap: 10px;
  min-width: 0;
}
.flow-node {
  padding: 12px;
  border: 1px solid var(--el-border-color);
  border-radius: 10px;
  background: var(--el-fill-color-blank);
}
.flow-node .flow-node {
  border-left: 3px solid var(--el-color-primary-light-6);
}
.flow-row {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.flow-row .el-select {
  flex: 1;
  min-width: 140px;
}
label,
small {
  color: var(--el-text-color-secondary);
  font-size: 13px;
}
@media (max-width: 720px) {
  .flow-node {
    padding: 9px;
  }
  .flow-row .el-select {
    flex: 1 1 calc(100% - 28px);
    min-width: 0;
  }
}
</style>
