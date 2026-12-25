// 日志模块（事件追踪，2026-12-25）：状态与副作用。
//
// 数据只有一个来源：后端 `GET /api/logs`（读本机 logs/events.jsonl）。
// 筛选 / 搜索 / 链路串接 / 忽略都在前端做；概览数字由后端 `stats` 给出（基于
// 整份日志算的，不受前端持有条数上限影响），前端只做「忽略项」的扣减。
//
// **模块级单例**（同 useTeam / useDefect）：顶栏日志按钮与侧边导航的角标要和
// 日志页共享同一份概览数字，不能让 App 与 LogsPane 各建一份 state。
import { computed, ref } from 'vue'
import { api } from '../api/client.js'
import { toast } from './useToast.js'

export const LOG_SOURCE_LABELS = {
  ai: '大模型', task: '任务运行', chat: '问答', ones: 'ONES', figma: 'Figma',
  gate: '闸门', apply: '采纳写入', web: '服务端', ui: '前端',
  browser: '受控浏览器', team: '长任务作业', config: '配置', kb: '知识沉淀',
}

export const LOG_MODULE_LABELS = {
  reqdev: 'Figma 转代码', chat: '问答', defect: '缺陷修复', team: '长任务作业',
  req: '需求开发', stats: '统计', config: '配置', selftest: '自测',
  apidebug: '接口联调', codetest: '代码测试', resources: '资源汇总',
  extensions: '扩展能力', logs: '日志', uiwalk: 'UI 走查',
}

export const LOG_LEVELS = {
  error: { label: '错误', short: 'ERR' },
  warn: { label: '警告', short: 'WARN' },
  info: { label: '信息', short: 'INFO' },
}

export const LOG_RANGES = [
  { key: '1h', label: '近 1 小时', ms: 3600000 },
  { key: '24h', label: '近 24 小时', ms: 86400000 },
  { key: '7d', label: '近 7 天', ms: 7 * 86400000 },
  { key: 'all', label: '全部', ms: 0 },
]

export const LOG_EXPORT_URL = '/api/logs/export'

const HOUR = 3600000
const DAY = 86400000
const WEEK = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']
const IGNORE_KEY = 'fixer-log-ignored'
const CLIENT_MAX = 2000       // 页面最多持有多少条（再老的靠导出）
const POLL_MS = 6000          // 日志页打开时的增量轮询
const BADGE_MS = 15000        // 顶栏 / 导航角标的轻量轮询

export function tsMs(s) {
  const t = new Date(s).getTime()
  return Number.isFinite(t) ? t : 0
}
const pad2 = (n) => String(n).padStart(2, '0')

function loadIgnored() {
  try {
    const raw = JSON.parse(localStorage.getItem(IGNORE_KEY) || '[]')
    return new Set(Array.isArray(raw) ? raw : [])
  } catch (e) {
    return new Set()
  }
}
function saveIgnored(set) {
  try {
    localStorage.setItem(IGNORE_KEY, JSON.stringify([...set]))
  } catch (e) {
    /* 隐私模式 / 配额满：不记忆即可，不拦操作 */
  }
}

// ── 共享状态 ─────────────────────────────────────────────────────────
const events = ref([])
const stats = ref(null)
const total = ref(0)
const selectedId = ref('')
const level = ref('all')
const source = ref('all')
const range = ref('24h')
const query = ref('')
const trace = ref('')
const live = ref(true)
const ignored = ref(loadIgnored())
const flashId = ref('')
const loading = ref(false)
const loadError = ref('')
const clearArmed = ref(false)
const nowMs = ref(Date.now())

let since = ''
let pollTimer = null
let badgeTimer = null
let tickTimer = null
let flashTimer = null
let armTimer = null
let polling = false
let pageRefs = 0
let badgeRefs = 0

function applyPayload(payload, incremental = false) {
  if (payload && payload.stats) stats.value = payload.stats
  if (payload && typeof payload.total === 'number') total.value = payload.total
  const incoming = (payload && Array.isArray(payload.events)) ? payload.events : []
  if (!incremental) {
    events.value = incoming.slice(0, CLIENT_MAX)
    since = incoming.length ? incoming[0].ts : ''
    return []
  }
  if (!incoming.length) return []
  const seen = new Set(events.value.map((e) => e.id))
  const fresh = incoming.filter((e) => !seen.has(e.id))
  if (!fresh.length) return []
  events.value = [...fresh, ...events.value].slice(0, CLIENT_MAX)
  if (events.value.length) since = events.value[0].ts
  return fresh
}

/** 首次 / 手动刷新：加载最近一批 + 概览 */
async function load() {
  loading.value = true
  try {
    const payload = await api.logsList({ limit: 1000 })
    applyPayload(payload)
    loadError.value = ''
  } catch (e) {
    loadError.value = (e && e.message) ? e.message : String(e)
  } finally {
    loading.value = false
  }
}

/** 增量轮询：只拉比当前最新一条更新的（`since`） */
async function pollNew() {
  if (!live.value || polling || document.hidden) return
  polling = true
  try {
    const payload = await api.logsList({ since, limit: 200 })
    const fresh = applyPayload(payload, true)
    if (fresh.length) {
      flashId.value = fresh[0].id
      if (flashTimer) clearTimeout(flashTimer)
      flashTimer = setTimeout(() => { if (flashId.value === fresh[0].id) flashId.value = '' }, 1900)
    }
  } catch (e) {
    /* 轮询失败不打扰用户，下一拍自然重试 */
  } finally {
    polling = false
  }
}

/** 轻量概览：顶栏 / 导航角标用 */
async function refreshSummary() {
  try {
    const payload = await api.logsSummary()
    if (payload && payload.stats) stats.value = payload.stats
  } catch (e) {
    /* 同上 */
  }
}

function startPagePolling() {
  pageRefs += 1
  if (!pollTimer) {
    load()
    pollTimer = setInterval(pollNew, POLL_MS)
    tickTimer = setInterval(() => { nowMs.value = Date.now() }, 1000)
  }
}

function stopPagePolling() {
  pageRefs = Math.max(0, pageRefs - 1)
  if (pageRefs === 0) {
    if (pollTimer) clearInterval(pollTimer)
    if (tickTimer) clearInterval(tickTimer)
    pollTimer = null
    tickTimer = null
  }
}

function startBadgePolling() {
  badgeRefs += 1
  if (!badgeTimer) {
    refreshSummary()
    badgeTimer = setInterval(refreshSummary, BADGE_MS)
  }
}

function stopBadgePolling() {
  badgeRefs = Math.max(0, badgeRefs - 1)
  if (badgeRefs === 0 && badgeTimer) {
    clearInterval(badgeTimer)
    badgeTimer = null
  }
}

// ── 派生数据 ─────────────────────────────────────────────────────────
const rangeMs = computed(() => {
  const r = LOG_RANGES.find((x) => x.key === range.value)
  return r ? r.ms : DAY
})

function inRange(ev) {
  if (!rangeMs.value) return true
  return tsMs(ev.ts) >= nowMs.value - rangeMs.value
}
function matchQuery(ev) {
  const q = query.value.trim().toLowerCase()
  if (!q) return true
  const hay = [ev.title, ev.code, ev.trace || '',
    LOG_SOURCE_LABELS[ev.source] || ev.source || '',
    LOG_MODULE_LABELS[ev.module] || ev.module || '']
  if (ev.ctx && typeof ev.ctx === 'object') {
    for (const k of Object.keys(ev.ctx)) hay.push(`${k} ${ev.ctx[k]}`)
  }
  return hay.join(' ').toLowerCase().includes(q)
}
function baseFilter(ev, skip) {
  if (skip !== 'level' && level.value !== 'all' && ev.level !== level.value) return false
  if (skip !== 'source' && source.value !== 'all' && ev.source !== source.value) return false
  if (!inRange(ev)) return false
  if (trace.value && ev.trace !== trace.value) return false
  return matchQuery(ev)
}

const visibleEvents = computed(() =>
  events.value.filter((ev) => baseFilter(ev)).slice().sort((a, b) => tsMs(b.ts) - tsMs(a.ts)))

const levelOptions = computed(() => ([
  { key: 'all', label: '全部级别' },
  { key: 'error', label: '错误' },
  { key: 'warn', label: '警告' },
  { key: 'info', label: '信息' },
].map((x) => ({
  ...x,
  count: events.value.filter((e) => (x.key === 'all' || e.level === x.key) && baseFilter(e, 'level')).length,
}))))

const sourceOptions = computed(() => {
  const counts = {}
  let sum = 0
  for (const e of events.value) {
    if (!baseFilter(e, 'source')) continue
    counts[e.source] = (counts[e.source] || 0) + 1
    sum += 1
  }
  const rows = Object.keys(LOG_SOURCE_LABELS)
    .filter((k) => counts[k])
    .sort((a, b) => counts[b] - counts[a])
    .map((k) => ({ key: k, label: LOG_SOURCE_LABELS[k], count: counts[k] }))
  return [{ key: 'all', label: '全部来源', count: sum }, ...rows]
})

const codeTotals = computed(() => {
  const m = {}
  for (const e of events.value) m[e.code] = (m[e.code] || 0) + 1
  return m
})

function dayKey(ts) {
  const d = new Date(ts)
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`
}
function dayLabel(ts) {
  const d = new Date(ts)
  const k = dayKey(ts)
  const today = dayKey(nowMs.value)
  const yest = dayKey(nowMs.value - DAY)
  const head = k === today ? '今天' : (k === yest ? '昨天' : '')
  return `${head ? head + ' · ' : ''}${d.getMonth() + 1}月${d.getDate()}日 ${WEEK[d.getDay()]}`
}

/** 事件流按天分组（新 → 旧） */
const dayGroups = computed(() => {
  const groups = []
  let cur = null
  for (const ev of visibleEvents.value) {
    const k = dayKey(ev.ts)
    if (!cur || cur.key !== k) {
      cur = { key: k, label: dayLabel(ev.ts), items: [] }
      groups.push(cur)
    }
    cur.items.push(ev)
  }
  return groups
})

const selectedEvent = computed(() =>
  selectedId.value ? (events.value.find((e) => e.id === selectedId.value) || null) : null)

const chainEvents = computed(() => {
  const ev = selectedEvent.value
  if (!ev || !ev.trace) return []
  return events.value
    .filter((x) => x.trace === ev.trace)
    .slice()
    .sort((a, b) => tsMs(a.ts) - tsMs(b.ts))
})

const ctxEntries = computed(() => {
  const ev = selectedEvent.value
  if (!ev || !ev.ctx || typeof ev.ctx !== 'object') return []
  return Object.keys(ev.ctx).map((k) => [k, ev.ctx[k]])
})

const ignoredErrorCount24 = computed(() =>
  events.value.filter((e) => e.level === 'error' && ignored.value.has(e.id)
    && tsMs(e.ts) >= nowMs.value - DAY).length)

const ignoredCount = computed(() => events.value.filter((e) => ignored.value.has(e.id)).length)

/** 概览 5 块（原型口径；忽略的错误从「近 24 小时错误」里扣掉） */
const summaryView = computed(() => {
  const s = stats.value
  if (!s) return null
  const err24 = Math.max(0, (Number(s.err24) || 0) - ignoredErrorCount24.value)
  const errPrev = Number(s.err_prev24) || 0
  const diff = err24 - errPrev
  const warn24 = Number(s.warn24) || 0
  const in24 = Number(s.in24) || 0
  const buckets = Array.isArray(s.buckets) ? s.buckets : []
  const maxB = Math.max(1, ...buckets)
  return {
    err24,
    errPrev,
    diff,
    diffText: `前 24 小时 ${errPrev} 条` + (diff === 0 ? ' · 持平' : (diff > 0 ? ` · +${diff}` : ` · ${diff}`)),
    warn24,
    in24,
    warnPct: in24 ? Math.round((warn24 * 100) / in24) : 0,
    total: total.value,
    ignoredCount: ignoredCount.value,
    topCode: s.top_code || '—',
    topN: Number(s.top_n) || 0,
    buckets,
    maxB,
    openErrors: err24,
  }
})

/** 顶栏 / 导航角标：近 24 小时未忽略错误数 */
const openErrors = computed(() => (summaryView.value ? summaryView.value.openErrors : 0))

// ── 时间显示（依赖 nowMs 保持刷新） ──────────────────────────────────
function hms(ts) {
  const d = new Date(ts)
  return `${pad2(d.getHours())}:${pad2(d.getMinutes())}:${pad2(d.getSeconds())}`
}
function fullTime(ts) {
  const d = new Date(ts)
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())} `
    + `${pad2(d.getHours())}:${pad2(d.getMinutes())}:${pad2(d.getSeconds())}`
}
function weekday(ts) {
  return WEEK[new Date(ts).getDay()]
}
function relTime(ts) {
  const diff = nowMs.value - tsMs(ts)
  if (diff < 0) return '刚刚'
  if (diff < 60000) return `${Math.max(1, Math.round(diff / 1000))} 秒前`
  if (diff < HOUR) return `${Math.round(diff / 60000)} 分钟前`
  if (diff < DAY) return `${Math.round(diff / HOUR)} 小时前`
  return `${Math.round(diff / DAY)} 天前`
}

// ── 动作 ─────────────────────────────────────────────────────────────
function selectEvent(ev) {
  selectedId.value = ev.id
}
function closeInspector() {
  selectedId.value = ''
}
function onlyTrace(t) {
  if (!t) return
  trace.value = t
  toast(`只看链路 ${t}`)
}
function clearTrace() {
  trace.value = ''
}
function resetFilters() {
  level.value = 'all'
  source.value = 'all'
  range.value = '24h'
  query.value = ''
  trace.value = ''
  toast('筛选已清空')
}
function toggleIgnore(id) {
  const next = new Set(ignored.value)
  let nowIgn = false
  if (next.has(id)) next.delete(id)
  else { next.add(id); nowIgn = true }
  ignored.value = next
  saveIgnored(next)
  toast(nowIgn ? '已忽略此条（保留在流里，弱化显示）' : '已取消忽略')
}

function buildCopy(ev) {
  const lines = []
  lines.push(`[${(LOG_LEVELS[ev.level] || LOG_LEVELS.info).label}] ${ev.code} · ${ev.title}`)
  lines.push(`时间：${fullTime(ev.ts)}（${relTime(ev.ts)}）`)
  lines.push(`来源：${LOG_SOURCE_LABELS[ev.source] || ev.source}`
    + (ev.module ? ` · ${LOG_MODULE_LABELS[ev.module] || ev.module}` : ''))
  if (ev.trace) lines.push(`链路：${ev.trace}`)
  if (ev.ctx) for (const k of Object.keys(ev.ctx)) lines.push(`${k}：${ev.ctx[k]}`)
  if (ev.hint) lines.push(`建议：${ev.hint}`)
  if (ev.detail) { lines.push('详情：'); lines.push(ev.detail) }
  return lines.join('\n')
}

function fallbackCopy(text, label) {
  const ta = document.createElement('textarea')
  ta.value = text
  ta.style.position = 'fixed'
  ta.style.top = '-999px'
  ta.style.opacity = '0'
  document.body.appendChild(ta)
  ta.select()
  let ok = false
  try { ok = document.execCommand('copy') } catch (e) { /* 老浏览器 */ }
  document.body.removeChild(ta)
  toast(ok ? `${label}已复制到剪贴板` : `${label}复制失败，请手动选择原文`, ok ? 'ok' : 'warn')
}
function copyText(text, label) {
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(
        () => toast(`${label}已复制到剪贴板`),
        () => fallbackCopy(text, label),
      )
      return
    }
  } catch (e) { /* 走兜底 */ }
  fallbackCopy(text, label)
}
function copyDetail(ev) { if (ev) copyText(buildCopy(ev), '详情') }
function copyCode(code) { if (code) copyText(String(code), '事件码') }

function exportLogs() {
  const stamp = fullTime(Date.now()).slice(0, 10).replace(/-/g, '')
  const a = document.createElement('a')
  a.href = LOG_EXPORT_URL
  a.download = `events-${stamp}.jsonl`
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  toast(`已开始下载 events-${stamp}.jsonl`, 'ok')
}

/** 清空：第一下只是「上膛」，4 秒内再点一下才真的清（轮转备份为 events.old.jsonl） */
async function requestClear() {
  if (!clearArmed.value) {
    clearArmed.value = true
    toast('清空会删掉本机 logs/events.jsonl 的全部记录（会先备份为 events.old.jsonl），再点一次确认', 'warn')
    if (armTimer) clearTimeout(armTimer)
    armTimer = setTimeout(() => { clearArmed.value = false }, 4000)
    return
  }
  clearArmed.value = false
  if (armTimer) clearTimeout(armTimer)
  try {
    const res = await api.clearLogs()
    if (res && res.ok) {
      events.value = []
      selectedId.value = ''
      trace.value = ''
      const n = res.removed || 0
      await load()
      await refreshSummary()
      toast(`已清空（原 ${n} 条已备份为 events.old.jsonl）`, 'ok')
    } else {
      toast(`清空失败：${(res && res.error) || '未知原因'}`, 'err')
    }
  } catch (e) {
    toast(`清空失败：${(e && e.message) || e}`, 'err')
  }
}

async function toggleLive() {
  live.value = !live.value
  toast(live.value ? '已继续实时记录' : '已暂停实时记录（已有事件保留）', 'ok')
  if (live.value) await pollNew()
}

async function manualRefresh() {
  await load()
  await refreshSummary()
}

export function useLogs() {
  return {
    // state
    events, stats, total, selectedId, level, source, range, query, trace, live,
    ignored, flashId, loading, loadError, clearArmed, nowMs,
    // derived
    visibleEvents, levelOptions, sourceOptions, codeTotals, dayGroups,
    selectedEvent, chainEvents, ctxEntries, summaryView, openErrors, rangeMs,
    // lifecycle
    load, pollNew, refreshSummary, manualRefresh,
    startPagePolling, stopPagePolling, startBadgePolling, stopBadgePolling,
    // ui helpers
    hms, fullTime, weekday, relTime, dayLabel,
    // actions
    selectEvent, closeInspector, onlyTrace, clearTrace, resetFilters,
    toggleIgnore, copyDetail, copyCode, exportLogs, requestClear, toggleLive,
  }
}