// UI 走查（2026-12-25）：状态与副作用。
//
// 一次走查 = `POST /api/uiwalk/run`（后端开浏览器截线上页面 + 读 Figma → 逐项判定），
// 完成后后端把**最新一份**报告落在 `artifacts/uiwalk/last.json`。进页面时
// `GET /api/uiwalk/latest` 把上一份结果读回来（刷新不丢）；「忽略」「导出」也都回后端
// （忽略要落盘，否则刷新就忘了）。
//
// **模块级单例**（同 useLogs / useDefect）：页签是 v-else-if 挂的，切走就卸载；
// 状态提到模块级，切回来时结果与参数都还在。表单里的地址落 localStorage ——
// 线上地址与 Figma 链接是环境事实，不是每次都要重填的临时输入。
import { computed, ref, watch } from 'vue'
import { api, UIWALK_EXPORT_URL } from '../api/client.js'
import { toast } from './useToast.js'
import { schemaDefault } from './useParamSchema.js'

const FORM_KEY = 'uiwalk-form'
const STAGE_POLL_MS = 1500

export const UW_MODES = [
  { value: 'sbs', label: '并排' },
  { value: 'over', label: '叠加' },
  { value: 'diff', label: '差异' },
]
export const UW_STATUS_LABEL = { ok: '一致', bad: '偏差', na: '无法判断' }
export const UW_KIND_LABEL = { style: '样式', interaction: '交互' }
export const UW_FILTERS = [
  { key: 'all', label: '全部' },
  { key: 'style', label: '样式' },
  { key: 'interaction', label: '交互' },
  { key: 'bad', label: '偏差' },
]

function loadForm() {
  try {
    const raw = JSON.parse(localStorage.getItem(FORM_KEY) || '{}')
    return raw && typeof raw === 'object' ? raw : {}
  } catch (e) {
    return {}
  }
}

// ---- 表单状态（模块级单例）-------------------------------------------------
const _saved = loadForm()
const uwUrl = ref(String(_saved.url || schemaDefault('uiwalk', 'uwUrl', '')))
const uwFigma = ref(String(_saved.figma || schemaDefault('uiwalk', 'uwFigma', '')))
const uwScope = ref(String(_saved.scope || schemaDefault('uiwalk', 'uwScope', '')))
const uwViewport = ref(String(_saved.viewport || schemaDefault('uiwalk', 'uwViewport', '1440x900')))
const uwChecks = ref({ ...(schemaDefault('uiwalk', 'uwChecks', null)
  || { style: true, interaction: true }) })
const uwLimit = ref(Number(schemaDefault('uiwalk', 'uwLimit', 12)) || 12)

watch([uwUrl, uwFigma, uwScope, uwViewport], () => {
  try {
    localStorage.setItem(FORM_KEY, JSON.stringify({
      url: uwUrl.value, figma: uwFigma.value, scope: uwScope.value,
      viewport: uwViewport.value,
    }))
  } catch (e) { /* 隐私模式：不落盘也不影响本次运行 */ }
})

// ---- 结果与视图状态 --------------------------------------------------------
const report = ref(null)
const loading = ref(false)
const running = ref(false)
const error = ref('')

const selectedId = ref('')
const filter = ref('all')
const mode = ref('sbs')
const showPins = ref(true)
const gridOn = ref(true)

// ---- 运行中：阶段轮询（/api/run/status 的内存读快照）------------------------
const stage = ref('')
const stageDetail = ref('')
const elapsed = ref(0)
let _stageTimer = null

function stopStagePoll() {
  if (_stageTimer) {
    clearInterval(_stageTimer)
    _stageTimer = null
  }
}

function startStagePoll() {
  stopStagePoll()
  _stageTimer = setInterval(async () => {
    try {
      const r = await api.runStatus()
      if (!r || !r.running) return
      stage.value = String(r.stage || '')
      stageDetail.value = String(r.stage_detail || '')
      elapsed.value = Number(r.elapsed_seconds) || 0
    } catch (e) { /* 一次轮询失败不中断运行 */ }
  }, STAGE_POLL_MS)
}

const items = computed(() => (report.value && report.value.items) || [])

/** KPI 口径：已忽略的不计入（忽略 = 「这条不算偏差」）。 */
const counts = computed(() => {
  const c = { total: 0, ok: 0, bad: 0, na: 0 }
  for (const it of items.value) {
    if (it.ignored) continue
    c.total += 1
    if (it.status in c) c[it.status] += 1
  }
  return c
})

/** 清单筛选标签上的数：全部 / 样式 / 交互按原始条数，偏差按「未忽略的偏差」 */
const chipCounts = computed(() => {
  let style = 0
  let interaction = 0
  for (const it of items.value) {
    if (it.kind === 'style') style += 1
    else if (it.kind === 'interaction') interaction += 1
  }
  return {
    all: items.value.length,
    style,
    interaction,
    bad: items.value.filter((it) => !it.ignored && it.status === 'bad').length,
  }
})

const selected = computed(() =>
  items.value.find((it) => it.id === selectedId.value) || null)

const visibleItems = computed(() => {
  const list = items.value
  if (filter.value === 'style') return list.filter((it) => it.kind === 'style')
  if (filter.value === 'interaction') return list.filter((it) => it.kind === 'interaction')
  if (filter.value === 'bad') return list.filter((it) => !it.ignored && it.status === 'bad')
  return list
})

/** 清单按「样式 / 交互」分组；组标题带该组的三态计数（与原型一致） */
const groups = computed(() => {
  const out = []
  for (const kind of ['style', 'interaction']) {
    const list = visibleItems.value.filter((it) => it.kind === kind)
    if (!list.length) continue
    const c = { ok: 0, bad: 0, na: 0 }
    for (const it of list) if (it.status in c) c[it.status] += 1
    const parts = []
    if (c.bad) parts.push(`偏差 ${c.bad}`)
    if (c.ok) parts.push(`一致 ${c.ok}`)
    if (c.na) parts.push(`无法判断 ${c.na}`)
    out.push({ kind, label: `${UW_KIND_LABEL[kind]} · ${parts.join(' / ') || '0 项'}`, items: list })
  }
  return out
})

const badItems = computed(() => items.value.filter((it) => !it.ignored && it.status === 'bad'))

/** 钉在线上截图上的项：有 bbox 且没被忽略（已忽略的不再画钉） */
const pinnedItems = computed(() =>
  items.value.filter((it) => it.bbox && !it.ignored))

const visibleBadCount = computed(() =>
  items.value.filter((it) => it.bbox && !it.ignored && it.status === 'bad').length)

const interactionBadCount = computed(() =>
  items.value.filter((it) => it.kind === 'interaction' && !it.ignored && it.status === 'bad').length)

const hintText = computed(() => {
  if (!report.value) return ''
  const n = visibleBadCount.value
  const right = interactionBadCount.value
    ? `（交互 ${interactionBadCount.value} 项见右侧清单）`
    : ''
  return `缩放 适应 · 圈出 ${n} 处可见偏差${right}`
})

function ensureSelection() {
  const list = items.value
  if (!list.length) {
    selectedId.value = ''
    return
  }
  if (selectedId.value && list.some((it) => it.id === selectedId.value)) return
  const bad = list.find((it) => !it.ignored && it.status === 'bad')
  selectedId.value = (bad || list[0]).id
}

function selectItem(id) {
  selectedId.value = String(id || '')
}

function applyReport(rep) {
  report.value = rep || null
  if (!rep) {
    selectedId.value = ''
    return
  }
  if (filter.value !== 'all' && !visibleItems.value.length) filter.value = 'all'
  ensureSelection()
}

async function loadLatest() {
  loading.value = true
  try {
    const r = await api.uiwalkLatest()
    applyReport((r && r.report) || null)
    error.value = ''
  } catch (e) {
    error.value = (e && e.message) || String(e)
  } finally {
    loading.value = false
  }
}

/** 跑一次走查：后端一次 POST 跑到底；期间轮询运行租约显示当前阶段 */
async function runWalk() {
  if (running.value) return false
  running.value = true
  error.value = ''
  stage.value = ''
  stageDetail.value = ''
  elapsed.value = 0
  startStagePoll()
  try {
    const payload = {
      url: String(uwUrl.value || '').trim(),
      figma_url: String(uwFigma.value || '').trim(),
      scope: String(uwScope.value || '').trim(),
      viewport: uwViewport.value,
      checks: { ...(uwChecks.value || {}) },
      limit: Number(uwLimit.value) || 12,
      source: 'uiwalk',
    }
    const r = await api.uiwalkRun(payload)
    filter.value = 'all'
    selectedId.value = ''
    applyReport((r && r.report) || null)
    const rep = report.value
    if (rep && rep.error) toast(`走查完成但有错误：${String(rep.error).slice(0, 60)}`, 'err')
    else if (rep) toast(`走查完成：${rep.summary || ''}`, 'ok')
    return true
  } catch (e) {
    error.value = (e && e.message) || String(e)
    toast(`走查失败：${String(error.value).slice(0, 80)}`, 'err')
    return false
  } finally {
    stopStagePoll()
    running.value = false
  }
}

async function toggleIgnore(item) {
  if (!item || !report.value) return
  const next = !item.ignored
  try {
    const r = await api.uiwalkIgnore(item.id, next)
    if (r && r.report) applyReport(r.report)
    toast(next ? `已忽略「${item.name}」，不再计入偏差` : `已取消忽略「${item.name}」`, 'ok')
  } catch (e) {
    toast(`操作失败：${(e && e.message) || e}`, 'err')
  }
}

/** 单条 / 多条偏差 → 可粘贴到 ONES 建缺陷的 Markdown 文本 */
export function defectText(list) {
  const rows = (Array.isArray(list) ? list : [list]).filter(Boolean)
  return rows.map((it) => {
    const head = `【${UW_STATUS_LABEL[it.status] || it.status}】${it.name}`
      + (it.where ? `（${it.where}）` : '')
    const lines = [head,
      `- 设计：${it.design || '—'}`,
      `- 线上实测：${it.actual || '—'}${it.delta ? `（${it.delta}）` : ''}`]
    if (it.note) lines.push(`- 说明：${it.note}`)
    if (it.fix) lines.push(`- 建议：${it.fix}`)
    if (it.selector) lines.push(`- 元素：${it.selector}`)
    return lines.join('\n')
  }).join('\n\n')
}

async function copyText(text) {
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text)
      return true
    }
  } catch (e) { /* 走下面的兜底 */ }
  try {
    const ta = document.createElement('textarea')
    ta.value = text
    ta.style.position = 'fixed'
    ta.style.opacity = '0'
    document.body.appendChild(ta)
    ta.select()
    const ok = document.execCommand && document.execCommand('copy')
    ta.remove()
    return !!ok
  } catch (e) {
    return false
  }
}

async function copyDefects(list) {
  const rows = (Array.isArray(list) ? list : [list]).filter(Boolean)
  if (!rows.length) {
    toast('没有偏差可转（一致的项不需要建缺陷）', 'warn')
    return
  }
  const ok = await copyText(defectText(rows))
  if (ok) toast(`已复制 ${rows.length} 条偏差描述，粘贴到 ONES 即可建单`, 'ok')
  else toast('复制失败：请手动选中详情里的文字复制', 'err')
}

function exportReport() {
  if (!report.value) {
    toast('还没有走查报告，先跑一次走查', 'warn')
    return
  }
  try {
    const a = document.createElement('a')
    a.href = UIWALK_EXPORT_URL
    a.download = 'uiwalk-report.md'
    a.style.display = 'none'
    document.body.appendChild(a)
    a.click()
    a.remove()
  } catch (e) {
    toast('导出失败：' + ((e && e.message) || e), 'err')
  }
}

export function useUiwalk() {
  return {
    // 表单
    uwUrl, uwFigma, uwScope, uwViewport, uwChecks, uwLimit,
    // 结果与视图状态
    report, loading, running, error, stage, stageDetail, elapsed,
    selectedId, filter, mode, showPins, gridOn,
    // 派生
    items, counts, chipCounts, selected, visibleItems, groups, badItems,
    pinnedItems, visibleBadCount, hintText,
    // 动作
    loadLatest, runWalk, ensureSelection, selectItem, toggleIgnore,
    exportReport, copyDefects,
  }
}