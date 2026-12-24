<script setup>
import { computed, onMounted, ref } from 'vue'
import { useUsageReport } from '../composables/useUsageReport.js'
import WorkspaceViews from './WorkspaceViews.vue'

const { report, loading, error, gran, days, totals, buckets, kinds, models,
  tasks, recent, kindLabels, cards, load, ensure, setGran, setDays } = useUsageReport()
const periodOptions = [7, 30, 90, 365]
const grainOptions = { day: '按天', week: '按周', month: '按月' }
const view = ref('module')
const views = [{ value: 'module', label: '按模块' }, { value: 'model', label: '按模型' }]
const ranked = computed(() => view.value === 'module' ? kinds.value : models.value)
const peak = computed(() => Math.max(1, ...buckets.value.map(({ total }) => Number(total) || 0)))
const ticks = computed(() => {
  const last = buckets.value.length - 1
  return [...new Set([0, Math.floor(last / 2), last])].map((index) => buckets.value[index]?.label).filter(Boolean)
})
const calls = computed(() => totals.value.calls || 0)
const formatNumber = (value) => (Number(value) || 0).toLocaleString('zh-CN')
const percent = (part, whole) => whole ? Number(((part || 0) / whole * 100).toFixed(1)) : 0
const metrics = computed(() => [
  { label: '调用次数', value: formatNumber(calls.value), note: `${formatNumber(totals.value.failed)} 次失败` },
  { label: 'Token 用量', value: formatNumber(totals.value.total), note: `输入 ${formatNumber(totals.value.input)} · 输出 ${formatNumber(totals.value.output)}` },
  { label: '成功率', value: calls.value ? `${percent(calls.value - (totals.value.failed || 0), calls.value)}%` : '—', note: '成功 / 总调用次数' },
  { label: '平均耗时', value: calls.value ? `${((totals.value.seconds || 0) / calls.value).toFixed(1)}s` : '—', note: '每次调用' },
])
onMounted(() => ensure())
</script>

<template>
  <div class="workspace-panel-stack" id="usage-workspace">
    <div class="workspace-stat-toolbar">
      <h1>用量账本</h1>
      <div class="workspace-views" role="group" aria-label="统计时间范围">
        <button v-for="period in periodOptions" :key="period" type="button" :aria-pressed="days === period"
                @click="setDays(period)">近 {{ period }} 天</button>
      </div>
      <label>趋势粒度 <select :value="gran" @change="setGran($event.target.value)">
        <option v-for="(label, key) in grainOptions" :key="key" :value="key">{{ label }}</option>
      </select></label>
    </div>
    <p v-if="loading" class="workspace-status" role="status">正在更新用量账本…</p>
    <div v-if="error" class="workspace-card" role="alert">
      {{ report ? '刷新失败，显示上次读取的记录。' : '账本读取失败。' }} {{ error }}
      <el-button size="small" @click="load">重试</el-button>
    </div>
    <template v-if="report">
      <p class="workspace-status mono">{{ report.range?.from }} — {{ report.range?.to }}</p>
      <div class="workspace-metrics">
        <div v-for="metric in metrics" :key="metric.label" class="workspace-card">
          <span>{{ metric.label }}</span><strong>{{ metric.value }}</strong><small>{{ metric.note }}</small>
        </div>
      </div>
      <div class="workspace-columns workspace-stat-columns">
        <section class="panel workspace-section">
          <div class="panel-head"><h2>Token 趋势</h2></div>
          <div v-if="calls" class="workspace-trend" role="list" aria-label="分时段 token 用量">
            <div v-for="bucket in buckets" :key="bucket.key" role="listitem"
                 :aria-label="`${bucket.label} ${formatNumber(bucket.total)} tokens`"
                 :title="`${bucket.label} · ${formatNumber(bucket.total)} tokens`"
                 :style="{ height: `${bucket.total ? Math.max(2, percent(bucket.total, peak)) : 1}%` }" />
          </div>
          <div v-if="calls" class="workspace-trend-ticks"><span v-for="tick in ticks" :key="tick">{{ tick }}</span></div>
          <p v-else class="empty">所选区间没有调用记录。</p>
          <details class="workspace-status"><summary>其他时间口径</summary>
            <dl class="workspace-usage-totals"><div v-for="card in cards.slice(1)" :key="card.label">
              <dt>{{ card.label }}</dt><dd>{{ formatNumber(card.t?.total) }} tokens · {{ formatNumber(card.t?.calls) }} 次</dd>
            </div></dl>
          </details>
        </section>
        <section class="panel workspace-section">
          <div class="panel-head"><h2>用量归因</h2></div>
          <WorkspaceViews v-model="view" label="用量归因维度" :options="views" />
          <div v-for="item in ranked" :key="item.key" class="workspace-usage-share">
            <span>{{ item.label || item.key }}</span><span>{{ percent(item.total, totals.total) }}% · {{ formatNumber(item.calls) }} 次</span>
            <progress :value="percent(item.total, totals.total)" max="100" :aria-label="item.label || item.key"></progress>
          </div>
          <p v-if="!ranked.length" class="empty">暂无归因记录。</p>
        </section>
      </div>
      <section class="panel workspace-section">
        <div class="panel-head"><h2>调用明细</h2></div>
        <div class="workspace-table" v-if="recent.length"><table class="st-table">
          <thead><tr><th>时间</th><th>模块 / 步骤</th><th>模型</th><th>Token</th><th>耗时</th><th>状态</th></tr></thead>
          <tbody><tr v-for="(row, index) in recent" :key="index" :title="row.error || ''">
            <td>{{ String(row.ts || '').replace('T', ' ').slice(5, 16) }}</td>
            <td>{{ kindLabels[row.kind] || row.kind }}<span v-if="row.step" class="muted"> · {{ row.step }}</span></td>
            <td>{{ row.model || '—' }}</td>
            <td :title="`输入 ${formatNumber(row.input_tokens)} / 输出 ${formatNumber(row.output_tokens)}`">{{ formatNumber(row.total_tokens) }}</td>
            <td>{{ row.seconds != null ? `${Number(row.seconds).toFixed(1)}s` : '—' }}</td>
            <td>{{ row.ok === false ? '失败' : '成功' }}{{ row.estimated ? ' · 估算' : '' }}</td>
          </tr></tbody>
        </table></div>
        <p v-else class="empty">暂无调用记录。</p>
        <details v-if="tasks.length" class="workspace-status"><summary>按任务查看用量</summary>
          <ul class="workspace-list"><li v-for="(task, index) in tasks" :key="index">
            {{ task.title || task.label || task.kind }} · {{ formatNumber(task.total) }} tokens · {{ formatNumber(task.calls) }} 次
          </li></ul>
        </details>
      </section>
    </template>
  </div>
</template>
