// 提案详情的状态与副作用（决策 / 返工 / 交接）。模块级单例 —— App.vue 的事件接线、
// 产出物弹窗里的「查看提案」、KbModal 的关联链接都指向同一份状态。
//
// 2026-10-09 三栏改版：详情从「只能开全屏弹窗」变成**两种呈现共用一份状态**：
//   - 常驻检视器（#inspector-panel）：缺陷页签里点队列行 → selectInline(id)
//   - 弹窗（#pmodal）：其它入口（问答 / 产出物 / 知识库）与「放大」按钮 → openProposal(id)
// 所以这里刻意分成两个开关：`pinnedId` 说「检视器现在看的是哪份」，`visible` 说
// 「弹窗开没开」。数据加载（loadDetail）只有一份 —— 换呈现不该重新拉一次后端。
import { computed, ref } from 'vue'
import { api, http } from '../api/client.js'
import { useToast } from './useToast.js'
import { useDefect } from './useDefect.js'
import { useHealth } from './useHealth.js'
import { renderProposalSections, proposalActions, statusCls, statusLabel, gateBadgeHtml } from '../utils/proposalRender.js'

const { toast } = useToast()

const visible = ref(false)
/** 检视器当前钉住的那份提案 id（null = 没选，检视器显示空态） */
const pinnedId = ref(null)
const detail = ref(null)
const sections = ref(null)
const loading = ref(false)
const loadError = ref('')
const note = ref('')
const forceConfirm = ref(false)
/** 后端拒绝时详情区那条红色错误（旧版 pmPendingError） */
const pendingError = ref('')

// ---- 一键返工（没修好，重修）----
// 四个判据必须与后端 scripts/proposal.py 的 REWORK_VERDICTS 一一对应：
// 这句话既进 prompt 当硬判据，又要参与返工率统计，所以两边不能各写各的。
const REWORK_OPTIONS = [
  { value: 'not_fixed', label: '现象完全没变' },
  { value: 'partial', label: '有变化，但没修对/只修了一半' },
  { value: 'regression', label: '引出别的问题' },
  { value: 'cannot_test', label: '环境或入口原因，我没法自测' },
]
const reworkOpen = ref(false)
const reworkVerdict = ref('not_fixed')
const reworkDetail = ref('')
const reworkRerun = ref(true)
const reworkBusy = ref(false)

/** 采纳/拒绝/撤销等决策请求进行中：闸门复检要 1-2 分钟，期间必须
    锁死四个决策按钮，否则第二次点击会撞上"文件已被写入"的假漂移。 */
const decideBusy = ref(false)
// ---- 后端交接说明（预览 + 显式回写 ONES 工单评论）----
const handoffOpen = ref(false)
const handoffText = ref('')
const handoffBusy = ref(false)

const actions = computed(() => proposalActions(detail.value || {}))
const statusText = computed(() => statusLabel(detail.value || {}))
const statusClass = computed(() => statusCls(detail.value || {}))
/** 弹窗头部的闸门徽标 HTML（旧版 gtEl.innerHTML = gateBadge(...)） */
const gateHtml = computed(() => {
  const g = (detail.value || {}).gate || {}
  return gateBadgeHtml(g.level, g.ok)
})
/** 预检横幅（旧版 renderProposal 里的 banner 逻辑） */
const preflight = computed(() => {
  const p = detail.value || {}
  const pre = p.preflight_live || p.preflight || {}
  const problems = (pre.problems || []).filter(Boolean)
  if (!problems.length) return ''
  return `<b>仓库预检未通过 —— 现在点采纳一定会被后端拒绝：</b>`
    + `<ul>${problems.map((x) => `<li>${escape(x)}</li>`).join('')}</ul>`
    + `<span class="muted">修好这些（如切换到配置的分支）后重新打开提案即可重试，无需重跑流水线。</span>`
})

function escape(s) { return String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;') }

/** 拉一份提案详情并渲染各分区。两种呈现（检视器 / 弹窗）都走这里，只有一份网络请求。 */
let detailRequest = 0

async function loadDetail(id) {
  const request = ++detailRequest
  if (detail.value?.id !== id) {
    detail.value = null
    sections.value = null
    note.value = ''
    pendingError.value = ''
    forceConfirm.value = false
  }
  loading.value = true
  loadError.value = ''
  try {
    const data = await api.proposal(id)
    if (request !== detailRequest) return false
    detail.value = data
    sections.value = renderProposalSections(data)
    note.value = ((data.decision || {}).note) || ''
    // 换一条提案就把返工面板复位：留着上一条的判据和描述，会把反馈写错地方
    reworkOpen.value = false
    reworkRerun.value = true
    reworkBusy.value = false
    reworkDetail.value = ''
    reworkVerdict.value = 'not_fixed'
    pendingError.value = ''
    return true
  } catch (e) {
    if (request !== detailRequest) return false
    loadError.value = String(e)
    toast(`加载提案详情失败: ${e}`, 'err')
    return false
  } finally {
    if (request === detailRequest) loading.value = false
  }
}

/** 弹窗呈现（其它页签的入口、以及检视器的「放大」按钮） */
async function openProposal(id) {
  if (detail.value?.id === id || await loadDetail(id)) visible.value = true
}

/** 检视器呈现：点队列行。不弹窗，详情就地展开。 */
async function selectInline(id) {
  if (pinnedId.value === id && detail.value?.id === id) return
  pinnedId.value = id
  await loadDetail(id)
}

/** 取消选中（Esc / 点关闭）：只收检视器的内容，不动弹窗 */
function unpin() {
  pinnedId.value = null
  if (!visible.value) {
    ++detailRequest
    loading.value = false
    detail.value = null
    sections.value = null
    loadError.value = ''
  }
}

function close() {
  visible.value = false
  // 弹窗关掉后如果检视器还钉着同一份，别把它的详情一起清了
  if (pinnedId.value && detail.value && detail.value.id !== pinnedId.value) {
    detail.value = null
    sections.value = null
  }
  pendingError.value = ''
}

function noteValue() { return (note.value || '').trim() }

/** 打开「没修好，重修」面板（不弹新窗口，就在底部动作区上方展开） */
function openRework() { reworkOpen.value = true; pendingError.value = '' }
function cancelRework() { reworkOpen.value = false }

/**
 * 一键返工：把「我自测发现没解决」变成结构化的下一次判据。
 *
 * 后端会做三件事（顺序有意义）：撤销采纳（如已采纳，否则新版补丁会叠在旧补丁上）、
 * 记下 rework、拒绝旧提案 —— 旧提案于是以「本工单上一次尝试 + 人工备注」的身份进先例，
 * 重跑时模型必须让复现用例覆盖这里描述的现象。
 */
async function submitRework() {
  if (!detail.value || reworkBusy.value) return
  const id = detail.value.id
  const wantRerun = reworkRerun.value
  const { defectId, start, running } = useDefect()
  reworkBusy.value = true
  let ok = false
  let msg
  let did = ''
  try {
    const data = await api.proposalAction(id, 'rework', {
      verdict: reworkVerdict.value, detail: reworkDetail.value.trim(), rerun: wantRerun,
    })
    ok = data.ok !== false
    msg = data.error || ''
    did = data.defect_id || ''
    if (ok) {
      toast(data.undone
        ? '已撤销采纳并标记返工，旧补丁已从工作区还原'
        : '已标记返工并拒绝该提案')
    }
  } catch (e) {
    msg = `请求失败: ${e}`
  } finally {
    reworkBusy.value = false
  }
  if (!ok) {
    pendingError.value = msg || '返工失败'
    return
  }
  reworkOpen.value = false
  await refreshAfterDecision()
  if (wantRerun && did) {
    if (running.value) {
      toast(`已记录返工。流水线正在跑，等它结束后把工单 ${did} 填进参数再重跑`, 'err')
      return
    }
    defectId.value = did
    close()
    await start('run')
  }
}

/** 决策后的统一刷新（返工与拒绝/撤销共用一份，别各写一遍） */
async function refreshAfterDecision() {
  const { loadProposals, loadStats } = useDefect()
  await Promise.all([loadProposals(), loadStats(), useHealth().loadHealth()])
}

function onApprove() {
  if (!detail.value) return
  decide(detail.value.id, 'approve', { note: noteValue() })
}
function onForceApprove() {
  if (!detail.value) return
  if (!forceConfirm.value) {
    toast('强制采纳前必须勾选“我已知悉风险”', 'err')
    return
  }
  decide(detail.value.id, 'approve', { force_gate: true, confirm_risk: true, note: noteValue() })
}
function onReject() {
  if (!detail.value) return
  if (!window.confirm('确认拒绝该提案？\n不会写任何文件，仅把提案标记为 rejected（可重跑流水线生成新提案）。')) return
  decide(detail.value.id, 'reject', { note: noteValue() })
}
function onUndo() {
  if (!detail.value) return
  const files = ((detail.value.apply || {}).files) || []
  const list = files.length ? `\n涉及文件：\n${files.map((f) => '· ' + f).join('\n')}` : ''
  if (!window.confirm(`确认撤销采纳？\n后端会把下列改动恢复为采纳前的内容（仅恢复本次采纳写入的文件，不影响其他改动）。${list}`)) return
  decide(detail.value.id, 'undo', {})
}

/** 后端交接：只生成预览，发送必须显式二次确认 */
async function previewHandoff() {
  if (!detail.value) return
  try {
    const d = await http.get(`/api/proposals/${encodeURIComponent(detail.value.id)}/handoff`)
    handoffText.value = d.handoff || ''
    handoffOpen.value = true
  } catch (e) {
    toast(`生成交接说明失败: ${e}`, 'err')
  }
}

async function sendHandoff() {
  if (!detail.value || handoffBusy.value) return
  if (!window.confirm('确认把这份归因结论作为评论回写到 ONES 工单？\n'
    + '内容只含字段名与结构，不含响应真实数据；同一提案只会回写一次。')) return
  handoffBusy.value = true
  try {
    const d = await api.proposalAction(detail.value.id, 'handoff', { confirm: true })
    if (d.ok) {
      toast(`已回写到工单 ${d.defect_id}（${d.chars} 字）`)
      handoffText.value = d.handoff || handoffText.value
      await refreshAfterDecision()
      // 就地回读，别用 openProposal —— 那会在检视器模式下硬顶出一个全屏弹窗
      await loadDetail(detail.value.id)
    } else {
      pendingError.value = d.error || '回写失败'
      if (d.handoff) { handoffText.value = d.handoff; handoffOpen.value = true }
    }
  } catch (e) {
    pendingError.value = `回写失败: ${e}`
  } finally {
    handoffBusy.value = false
  }
}

/** 决策后统一刷新提案列表 / 统计 / 健康行（旧版 decide 的收尾三连）。
    useDefect 是模块级单例，这里拿到的是 DefectPane 正在渲染的同一套状态。 */
async function decide(id, action, payloadObj) {
  if (decideBusy.value) return false // 上一笔决策还没回来，别再发
  const payload = payloadObj || {}
  const modalOpen = visible.value
  const prevNote = note.value
  let ok = false, msg = ''

  decideBusy.value = true
  if (action === 'approve') {
    // 闸门复检（两次 tsc + 采纳后截图）要 2-4 分钟，点击瞬间就给预期，
    // 否则用户会以为卡死再点一次（后端有 in-flight 防护，但别让人等得心慌）
    toast('正在采纳：写入工作区并复跑验收闸门，约 2-4 分钟，请勿关闭页面…')
  }
  try {
    const data = await api.proposalAction(id, action, payload)
    ok = data.ok !== false
    msg = data.error || (Array.isArray(data.detail) ? data.detail.join('\n') : data.detail) || ''
    if (ok) {
      const res = data.result || {}
      if (action === 'approve') {
        toast(`已写入工作区（${(res.files || []).length} 个文件，未 commit）`)
      } else if (action === 'reject') {
        toast('已拒绝该提案，未改动仓库')
      } else if (action === 'undo') {
        toast(`已恢复采纳前的文件内容：${(data.restored || []).length} 个文件`)
      } else {
        toast('操作完成')
      }
    } else {
      toast(msg || '操作被拒绝', 'err')
    }
  } catch (e) {
    ok = false
    msg = `请求失败: ${e}`
    toast(msg, 'err')
  } finally {
    decideBusy.value = false
  }

  const { loadProposals, loadStats } = useDefect()
  await Promise.all([loadProposals(), loadStats(), useHealth().loadHealth()])

  // 决策后回读详情：弹窗开着、或检视器正钉着这一份，都要刷新成决策后的状态
  // （状态徽标、可用动作、apply/preflight 都变了）。两种呈现共用 detail，
  // 所以这里只判「当前是不是正在看这一条」，不判用哪种呈现看的。
  const showing = (modalOpen || pinnedId.value === id)
    && detail.value && detail.value.id === id
  if (showing) {
    if (!ok) pendingError.value = msg
    await loadDetail(id)
    if (!noteValue()) note.value = prevNote
  } else if (!ok) {
    pendingError.value = msg
  }
}

export function useProposalModal() {
  return {
    visible, pinnedId, detail, sections, loading, loadError,
    note, forceConfirm, pendingError, decideBusy,
    actions, statusText, statusClass, gateHtml, preflight,
    openProposal, selectInline, unpin, loadDetail,
    close, decide, onApprove, onForceApprove, onReject, onUndo,
    REWORK_OPTIONS, reworkOpen, reworkVerdict, reworkDetail, reworkRerun, reworkBusy,
    openRework, cancelRework, submitRework,
    handoffOpen, handoffText, handoffBusy, previewHandoff, sendHandoff,
  }
}
