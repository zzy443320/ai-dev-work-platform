<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ArrowDown, CaretRight, Refresh, Search } from '@element-plus/icons-vue'
import { useDefect, PROP_PAGE_SIZE } from '../composables/useDefect.js'
import { useArtifacts } from '../composables/useArtifacts.js'
import { useFold } from '../composables/useFold.js'
import { useRunLease } from '../composables/useRunLease.js'
import { useRunModal } from '../composables/useRunModal.js'
import { useProposalModal } from '../composables/useProposalModal.js'
import { useSettings } from '../composables/useSettings.js'
import { useParamModel } from '../composables/useParamModel.js'
import { api } from '../api/client.js'
import { STAGES } from '../components/tabs.js'
import ParamField from '../components/ParamField.vue'
import ParamLocked from '../components/ParamLocked.vue'
import { paramModule, isDefaultValue } from '../composables/useParamSchema.js'
import { useModuleParams } from '../composables/useModuleParams.js'
import RunLog from '../components/RunLog.vue'
import RunLeaseBar from '../components/RunLeaseBar.vue'
import ArtifactsPanel from '../components/ArtifactsPanel.vue'
import ProposalCard from '../components/ProposalCard.vue'
import ProposalPager from '../components/ProposalPager.vue'
import ProposalInspector from '../components/ProposalInspector.vue'
import KbCard from '../components/KbCard.vue'
import { isOpenStatus } from '../utils/labels.js'

const {
  // 表单
  mineOnly, skipVerify, limit, defectId,
  // 流水线
  running, stageStates, lines, live, hasLive, replay,
  resultHtml, logTitle, start, currentTarget, startedAt,
  // 提案
  proposals, proposalsError, propFilter, pageItems, pageSlice,
  totalPages, curPage, pagerInfo, pagerNums, proposalBadge, openCount,
  loadProposals, setPropFilter, gotoPropPage,
  // 统计
  statsError, statsMeta, statCards, loadStats,
  // 知识库
  kbView, kbHint, kbCount, kbItems, kbError, loadKb, setKbView,
  // 刷新
  ensure,
} = useDefect()

const { isCollapsed, toggleFold } = useFold()
const { openRunModal } = useRunModal()
const { pinnedId, selectInline, unpin } = useProposalModal()
const selectedProposal = computed(() => proposals.value.find((item) => item.id === pinnedId.value))
const reviewEl = ref(null)
watch(pinnedId, async (id) => {
  const selectedCard = reviewEl.value?.querySelector('.pcard.is-sel')
  await nextTick()
  if (id) reviewEl.value?.querySelector('#inspector-panel')?.focus()
  else selectedCard?.focus()
})
const { form: settingsForm } = useSettings()

// 服务端占用（可能是外部脚本 / 别的标签页 / 刷新前留下的线程）。本地 `running`
// 只知道自己这个标签页发起的运行，两者取并集才是「现在能不能点运行」。
const { busy: leaseBusy, refresh: refreshLease } = useRunLease()
const canStart = computed(() => !running.value && !leaseBusy.value)
// 复现用例面板：修复循环在沙箱里跑红→绿的那份用例会挂成 type=repro 的产出物等人采纳。
// useArtifacts 是单例，本页签内只此一个面板实例（App.vue 的全局面板在 defect 页签是隐藏的，
// 因为 ARTIFACT_TAB_LABEL 不含 defect），所以必须自己带 id-suffix 防止与其它页签串 id。
const { openArtifact, loadArtifacts } = useArtifacts()

/**
 * 运行参数（2026-10-13 参数形态改版）：四条参数、无长文本 → **就地控件条**。
 * 定义来自 /api/params/schema；控件 id 沿用 #opt-mine / #opt-skip-verify /
 * #opt-limit / #opt-defect，读写都落回 useDefect 的那四个 ref。
 */
const params = useParamModel({ mineOnly, skipVerify, limit, defectId })

/** 运行参数抽屉（ui-v19 方案 A）：点任务带「运行参数」滑出，Esc / 遮罩 / 完成收起。
 *  开合状态走项目的 useModuleParams 单例 —— Esc 由 App.vue 外壳统一关。
 *  只改展示位置：读写仍落回上面那四个 ref，参数定义仍来自 /api/params/schema。 */
const {
  register: registerParamsDrawer, isOpen: isParamsDrawerOpen,
  toggle: toggleParamsDrawer, close: closeParamsDrawer,
} = useModuleParams()
registerParamsDrawer('defect', false)
const paramsOpen = computed(() => isParamsDrawerOpen('defect'))
function toggleParams() { toggleParamsDrawer('defect') }
function closeParams() { closeParamsDrawer('defect') }

/** 抽屉里的字段列表与「已改 N」计数（与 ParamStrip / ParamRail 同口径，只读 schema 元数据） */
const defectFields = computed(() => (paramModule('defect') || { fields: [] }).fields)
const paramsChanged = computed(() => defectFields.value.filter(
  (f) => !isDefaultValue(params.get(f.key), f.default)).length)

const batch = ref([])
function snapshotBatch() {
  batch.value = [
    { label: '工单范围', value: mineOnly.value ? '只看我负责的' : '全部工单' },
    { label: '最多处理', value: `${limit.value ?? '—'} 个` },
    { label: '页面验收', value: skipVerify.value ? '跳过截图' : '会截图验收' },
    { label: '工单', value: (defectId.value || '').trim() ? '指定 UUID' : '拉最近列表' },
  ]
}

/** 运行 / 试运行都会往主区写日志 */
async function onStart(kind) {
  snapshotBatch()
  await start(kind)
  // 跑完（无论成败）都回读一次占用：被停止时线程还在阶段边界收尾，
  // 界面上那条「仍在运行」必须跟着真实租约走，不能靠本地标记猜。
  await refreshLease()
  // 跑完再拉一次复现用例：新产生的 repro 产出物要立刻出现在面板里，
  // 不能等用户切页签（App.vue 的按需加载不含 defect）
  if (kind === 'run') await loadArtifacts('repro')
}

const emit = defineEmits(['open-proposal', 'open-kb-card', 'open-kb-pattern',
  'expand-log', 'open-artifact'])

/** 仓库预检横幅：仓库不干净 / 分支不一致时提示「现在采纳会被拒」 */
const repoBanner = ref('')
/** 知识库视图切换按钮的选项（模板里遍历，避免两处硬编码） */
const KB_VIEWS = [
  { key: 'pattern', label: '模式' },
  { key: 'defect', label: '缺陷卡片' },
]

/** 面板右上角计数。旧版是「N 个模式」/「N 个缺陷卡片」，跟着视图走 */
const cardCount = computed(() =>
  `${kbCount.value} ${kbView.value === 'pattern' ? '个模式' : '个缺陷卡片'}`)

async function refreshAll() {
  await Promise.all([loadProposals(), loadStats(), loadKb(), loadRepoBanner()])
}

async function loadRepoBanner() {
  try {
    const h = await api.health()
    const problems = (h.repo_problems || []).filter(Boolean)
    repoBanner.value = problems.length
      ? `<b>仓库预检未通过：现在点「采纳」会被后端直接拒绝。</b>`
        + `<ul>${problems.map((p) => `<li>${esc(p)}</li>`).join('')}</ul>`
        + '<span class="muted">切到配置的分支之后，再回来采纳；提案本身不会失效。<br>'
        + '工作区有未提交改动不影响采纳。</span>'
      : ''
  } catch (e) {
    repoBanner.value = ''
  }
}

function esc(s) {
  return String(s ?? '')
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;')
}

/** 提案列表面板角标样式（有开放项时高亮） */
const badgeAlert = computed(() => openCount.value > 0)

/** 名牌标题：defect 事件写入的当前工单；没有就如实说等待/待运行 */
const missionTitle = computed(() => {
  const t = currentTarget.value
  if (!t) return running.value ? '等待第一张工单…' : '尚未运行'
  return t.title || t.id || '（无标题工单）'
})
const doneCount = computed(() => stageStates.value.filter((s) => s === 'done').length)

/** 名牌计时：running 时每秒走；停了定格在最后值，标签变「上轮耗时」——只报真实经过的时间 */
const elapsed = ref(0)
let tickTimer = 0
const elapsedText = computed(() => {
  const s = Math.floor(elapsed.value / 1000)
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`
})
function stopTick() { if (tickTimer) { window.clearInterval(tickTimer); tickTimer = 0 } }
watch(running, (on) => {
  stopTick()
  if (on) {
    elapsed.value = Date.now() - startedAt.value
    tickTimer = window.setInterval(() => { elapsed.value = Date.now() - startedAt.value }, 1000)
  } else if (startedAt.value) {
    elapsed.value = Date.now() - startedAt.value
  }
}, { immediate: true })
onBeforeUnmount(stopTick)

const verdict = computed(() => {
  // 待审口径与提案角标（useDefect.openCount）一致：未决状态 + 采纳失败待处理。
  // 旧版只累加了 applied / rejected，模板里的 verdict.pending 恒为 undefined，
  // 「今日裁决 · N 份已处理」就一直显示 NaN（纯展示 bug，不是不改逻辑的范围）。
  const v = { applied: 0, rejected: 0, pending: 0 }
  for (const p of proposals.value) {
    if (p.status === 'applied') v.applied++
    else if (p.status === 'rejected') v.rejected++
    else if (isOpenStatus(p.status) || p.status === 'apply_failed') v.pending++
  }
  return v
})

function toggleProposals() {
  if (!isCollapsed('proposal-panel')) unpin()
  toggleFold('proposal-panel')
}

/** 点队列行 → 检视器就地展开（状态在 useProposalModal.selectInline 里，与弹窗共用一份）。
 *  2026-10-15 删右侧检视器时这个 handler 被一并删掉了，模板却还挂着 @open="onPickRow"，
 *  于是点卡片没任何反应（vue 警告 _ctx.onPickRow is not a function）。方案 A 落地时
 *  把它接回原位：详情现在展开在中列顶上。 */
function onPickRow(id) { selectInline(id) }

onMounted(async () => {
  // 占用先读一次：进页面就该立刻知道「有人在跑」，不等 3 秒轮询的下一拍
  refreshLease()
  await ensure()
  await loadRepoBanner()
  await loadArtifacts('repro')
  // 主舞台底部的分类指标带（stats-panel 通栏化后就是它的数据源），幂等 GET
  loadStats()
})
</script>

<template>
  <!-- 缺陷修复 · 指挥中枢（ui-v19 方案 A 落地）：只改版式，逻辑 / 动作 / 契约
       （id、事件、折叠记忆、分页、参数模型、点队列行就地展开的检视器）一律原样。
       结构：任务带（当前工单 + 五阶段轨 + 参数 / 刷新 / 运行 / 试运行 + 护盾 chips）
             → 三栏（待审批提案队列 | 实况：提案详情 + AGENT 直播 + 复现用例 | 今日裁决 + 分类统计）
             → 通栏知识库；运行参数收进右侧抽屉（默认收起，Esc / 遮罩 / 完成关闭）。 -->
  <section class="defect-hero" id="defect-hero">
    <div class="dh-mission">
      <div class="dh-badge" aria-hidden="true">
        <svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M8 2l1.9 3.8M16 2l-1.9 3.8M9 7h6a3 3 0 0 1 3 3v1h2v3h-2v2a3 3 0 0 1-3 3H9a3 3 0 0 1-3-3v-2H4v-3h2v-1a3 3 0 0 1 3-3Z" /></svg>
      </div>
      <div class="dh-title-wrap">
        <h3 class="dh-title">{{ missionTitle }}</h3>
        <div class="dh-meta">
          <span v-if="currentTarget" class="tgt mono">本轮 {{ currentTarget.index }}/{{ currentTarget.total }}</span>
          <span class="dh-state" :class="running ? 'is-run' : ''"><span class="dh-dot" aria-hidden="true" />{{ running ? '运行中' : '待命' }}</span>
          <span class="dh-hint2">补丁沙箱真跑验收才成提案 · 采纳才写工作区</span>
        </div>
      </div>
      <div class="dh-timer" v-if="startedAt">
        <div class="big mono">{{ elapsedText }}</div>
        <div class="lab">{{ running ? '本轮耗时' : '上轮耗时' }}</div>
      </div>
      <div class="dh-ops">
        <button type="button" class="dh-pbtn" id="btn-defect-params" aria-haspopup="dialog"
                :aria-expanded="paramsOpen" title="只看我负责的、最多处理、跳过页面截图、工单 UUID"
                @click="toggleParams">
          <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 7h16M4 12h16M4 17h16" /><circle cx="9" cy="7" r="2" fill="var(--panel-solid)" /><circle cx="15" cy="12" r="2" fill="var(--panel-solid)" /><circle cx="8" cy="17" r="2" fill="var(--panel-solid)" /></svg>
          运行参数
          <i class="pbadge" :class="{ z: !paramsChanged }">{{ paramsChanged ? `已改 ${paramsChanged}` : `${defectFields.length} 项` }}</i>
        </button>
        <el-button id="btn-defect-refresh" @click="refreshAll()"
                   title="重新拉取提案 / 统计 / 知识库列表">
          <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-2.6-6.3" /><polyline points="21 3 21 9 15 9" /></svg>
          刷新
        </el-button>
        <el-button type="primary" id="btn-run" :disabled="!canStart" @click="onStart('run')"
                   :title="canStart ? '' : '槽位被占用，见左列运行塔台（可点「停止」）'">
          <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="6 3 20 12 6 21 6 3" /></svg>
          运行
        </el-button>
        <el-button id="btn-probe" :disabled="!canStart" @click="onStart('probe')"
                :title="canStart ? '只拉取 ONES 工单并 AI 定位问题，不生成提案、不进审批、不写任何文件' : '槽位被占用，见左列运行塔台（可点「停止」）'">
          <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="8" /><line x1="21" y1="21" x2="16.65" y2="16.65" /></svg>
          试运行
        </el-button>
      </div>
    </div>

    <!-- 五阶段轨：id / 状态类原样（用例数 5 个、第 1 步 done），CSS 压成横排编号轨 -->
    <div class="workspace-stage dh-band-stage">
      <ol id="stage-flow" class="workspace-stages" aria-label="缺陷修复阶段">
        <li v-for="(stage, index) in STAGES" :key="stage.label" :class="stageStates[index]">{{ stage.label }}</li>
      </ol>
      <span class="band-sum mono">{{ doneCount }}/{{ STAGES.length }} 阶段完成 · {{ openCount }} 份待审</span>
    </div>

    <!-- 护盾 chip 读真实闸门配置：降级态一眼可见，不用点进配置页确认。
         复现用例 chip 是引导不是状态断言 —— 数据在 repro 面板里，不假装有数。 -->
    <div class="dh-chips">
      <span class="dh-chip" :class="settingsForm.gate.degraded ? 'is-warn' : 'is-ok'">
        护盾 · {{ settingsForm.gate.degraded ? '降级为语法检查' : '闸门真跑' }}
      </span>
      <span class="dh-chip">复现用例 · 沙箱先跑红再修绿，挂在本页下方待你采纳</span>
    </div>
  </section>

  <div class="dfx-grid">
    <!-- ── 左：待审批提案队列 ── -->
    <section class="panel collapsible" id="proposal-panel"
             :class="{ collapsed: isCollapsed('proposal-panel') }">
      <div class="panel-head">
        <h2>
          <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 11l3 3L22 4" /><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11" /></svg>
          待审批提案
          <span class="count-badge" :class="{ alert: badgeAlert, hidden: !proposals.length }"
                id="proposal-count">{{ proposalBadge }}</span>
        </h2>
        <button class="fold-btn" title="折叠 / 展开" @click="toggleFold('proposal-panel')">
          <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9" /></svg>
        </button>
        <label class="filter-wrap">
          <span class="muted">筛选</span>
          <el-select id="proposal-filter" :model-value="propFilter"
                     @update:model-value="setPropFilter" placeholder="全部">
            <el-option value="" label="全部" data-value="" />
            <el-option value="pending" label="待审批" data-value="pending" />
            <el-option value="applied" label="已采纳" data-value="applied" />
            <el-option value="rejected" label="已拒绝" data-value="rejected" />
            <el-option value="invalid" label="无法生成补丁" data-value="invalid" />
          </el-select>
        </label>
      </div>
      <!-- 占用条常驻：槽位空闲也留一张「槽位空闲 · 可接单」卡，塔台顶部不再忽有忽无。 -->
      <RunLeaseBar always />
      <div class="block-banner" :class="{ hidden: !repoBanner }" id="repo-banner"
           v-html="repoBanner" />
      <!-- 队列（master）：卡片排成一列密行而不是一屏三张的网格 ——
           审提案的动作是「逐份过」，网格逼着人来回找下一张。
           ⚠️ 卡片必须留在 #proposals 里（用例数 #proposals .pcard 的条数与 .pcard-id 顺序）。 -->
      <div id="proposals" class="prop-queue">
        <div v-if="proposalsError" class="empty">提案加载失败: {{ proposalsError }}</div>
        <div v-else-if="!proposals.length" class="empty">还没有提案。运行流水线后会在这里等你审阅采纳。</div>
        <div v-else-if="!pageItems.length" class="empty">当前筛选下没有提案。</div>
        <template v-else>
          <ProposalCard v-for="p in pageSlice" :key="p.id" :p="p"
                        :active="pinnedId === p.id"
                        @open="onPickRow" />
          <ProposalPager :info="pagerInfo" :nums="pagerNums" :current="curPage"
                         :total-pages="totalPages" :page-size="PROP_PAGE_SIZE"
                         @goto="gotoPropPage" />
        </template>
      </div>
      <p class="panel-note">运行流水线不会写目标仓库，只产出提案；在这里点「采纳」只会把改动写入工作区（不 commit、不 push），由你确认后自行提交。</p>
    </section>

    <!-- ── 中：实况 —— 提案详情（点队列行就地展开）+ AGENT 直播日志 + 复现用例 ── -->
    <div class="dfx-center">
      <ProposalInspector :proposal="selectedProposal" @expand="(id) => emit('open-proposal', id)" />

      <!-- 控制台：点完运行，日志就在右邻这一列滚。折叠只收内容不删 DOM，
           所以 #run-log 的空态 :empty::before 占位逻辑不受影响。 -->
      <div class="console dh-console" :class="{ 'console-collapsed': isCollapsed('run-console') }">
        <div class="console-bar">
          <button type="button" class="cb-toggle" id="btn-console-toggle"
                  :title="isCollapsed('run-console') ? '展开运行日志' : '收起运行日志'"
                  @click="toggleFold('run-console')">
            <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor"
                 stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"
                 :style="{ transform: isCollapsed('run-console') ? 'rotate(-90deg)' : 'none' }">
              <polyline points="6 9 12 15 18 9" />
            </svg>
            <span>AGENT 直播 · 运行日志</span>
          </button>
          <span class="cb-hint muted">{{ isCollapsed('run-console') ? '已收起 · 流水线仍在推进 · ⌃` 开合' : '实时阶段进展与大模型输出 · ⌃` 收起' }}</span>
        </div>
        <RunLog
          :lines="lines" :live="live" :has-live="hasLive" :replay="replay"
          :result-html="resultHtml" :running="running" :title="logTitle"
          :on-open="openRunModal"
          @open-proposal="(id) => emit('open-proposal', id)"
          @expand="(p) => emit('expand-log', p)"
        />
      </div>

      <!-- 复现用例（type=repro 产出物）：面板自己就是 <section class="panel">，不要再套一层 -->
      <ArtifactsPanel label="复现用例" kind="repro" :visible="true" id-suffix="repro"
                      empty-hint="还没有复现用例。运行流水线后，模型若写出了能先把缺陷跑红的用例，会挂在这里等你采纳。"
                      @open="openArtifact" />
    </div>

    <!-- ── 右：今日裁决 + 分类统计 ── -->
    <div class="dfx-side">
      <!-- 今日裁决常驻摘要：没有待审时审判台也不空（数字来自 proposals 全量聚合）。 -->
      <div class="verdict" id="today-verdict">
        <div class="vt">今日裁决 · {{ verdict.applied + verdict.rejected + verdict.pending }} 份已处理</div>
        <div class="vrow">
          <span class="g"><b class="mono">{{ verdict.applied }}</b>采纳</span>
          <span class="r"><b class="mono">{{ verdict.rejected }}</b>拒绝</span>
          <span class="w"><b class="mono">{{ verdict.pending }}</b>待审</span>
        </div>
        <p class="vlast">「采纳」只写入工作区（不 commit、不 push），由你确认后自行提交。</p>
      </div>

      <section class="panel collapsible" id="stats-panel"
               :class="{ collapsed: isCollapsed('stats-panel') }">
        <div class="panel-head">
          <h2>
            <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M3 3v18h18" /><rect x="7" y="10" width="3" height="8" /><rect x="12" y="6" width="3" height="12" /><rect x="17" y="13" width="3" height="5" /></svg>
            分类统计
          </h2>
          <button class="fold-btn" title="折叠 / 展开" @click="toggleFold('stats-panel')">
            <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9" /></svg>
          </button>
          <span class="muted" id="stats-count">{{ statsMeta }}</span>
        </div>
        <div id="stats" class="stats-grid">
          <div v-if="statsError" class="empty">加载失败: {{ statsError }}</div>
          <div v-else-if="!statCards.length" class="empty">暂无数据</div>
          <div v-for="c in statCards" :key="c.cat" class="stat-card">
            <div class="stat-cat">{{ c.cat }}</div>
            <div class="stat-total">{{ c.total }}</div>
            <div class="stat-bar"><i :style="{ width: c.rate + '%' }" /></div>
            <div class="stat-fixed">已采纳 {{ c.applied }} / 待审 {{ c.pending }} / 已拒绝 {{ c.rejected }}<span class="stat-rate">采纳率 {{ c.rate }}%</span></div>
          </div>
        </div>
      </section>
    </div>
  </div>

  <!-- ── 通栏：知识库 ── -->
  <section class="panel collapsible" id="kb-panel"
           :class="{ collapsed: isCollapsed('kb-panel') }">
    <div class="panel-head">
      <h2>
        <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20V4a2 2 0 0 0-2-2H6.5A2.5 2.5 0 0 0 4 4.5v15Z" /><path d="M4 19.5A2.5 2.5 0 0 0 6.5 22H20v-5" /></svg>
        知识库
      </h2>
      <button class="fold-btn" title="折叠 / 展开" @click="toggleFold('kb-panel')">
        <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9" /></svg>
      </button>
      <span class="muted" id="card-count">{{ cardCount }}</span>
    </div>
    <div class="kb-views">
      <div class="seg" id="kb-views">
        <button v-for="v in KB_VIEWS" :key="v.key" class="seg-btn"
                :class="{ active: kbView === v.key }" :data-kbview="v.key"
                @click="setKbView(v.key)">{{ v.label }}</button>
      </div>
      <span class="muted" id="kb-hint">{{ kbHint }}</span>
    </div>
    <div id="cards" class="cards-grid">
      <div v-if="kbError" class="empty">加载失败: {{ kbError }}</div>
      <div v-else-if="!kbItems.length" class="empty">暂无知识卡片</div>
      <KbCard v-for="item in kbItems" :key="item.id" :item="item" :view="kbView"
              @open-card="(c) => emit('open-kb-card', c)"
              @open-pattern="(id) => emit('open-kb-pattern', id)"
              @open-proposal="(id) => emit('open-proposal', id)" />
    </div>
  </section>

  <!-- ── 运行参数抽屉：点任务带「运行参数」滑出，Esc / 遮罩 / 完成收起 ──
       开合状态走项目的 useModuleParams 单例（Esc 由 App.vue 外壳统一关）。
       抽屉里放的仍是同一份 schema 字段（ParamField，id 不变）：
       跑动中换成只读的「本批定格」（ParamLocked），跑完自动回到可编辑表单。 -->
  <div class="df-dr-mask" :class="{ on: paramsOpen }" aria-hidden="true" @click="closeParams"></div>
  <aside class="df-drawer" id="defect-params-drawer" :class="{ on: paramsOpen }" role="dialog"
         aria-modal="true" aria-label="运行参数" :aria-hidden="paramsOpen ? 'false' : 'true'">
    <div class="df-dr-head">
      <div>
        <h2>运行参数</h2>
        <p>这一批怎么跑：工单范围与运行方式 · 运行中锁定为只读，本轮结束后恢复可编辑。</p>
      </div>
      <span class="df-dr-cnt">{{ defectFields.length }} 项 · 已改 <b>{{ paramsChanged }}</b></span>
      <button type="button" class="df-dr-close" id="btn-defect-params-close" aria-label="关闭"
              @click="closeParams">×</button>
    </div>
    <div class="df-dr-body">
      <ParamLocked v-if="running" title="运行参数" :items="batch"
                   note="流水线按启动时的参数推进，跑动中改这些值对这一批无效；本轮结束后表单恢复可编辑。" />
      <div v-else class="df-dr-fields">
        <ParamField v-for="f in defectFields" :key="f.key" :field="f" :model="params" variant="rail" />
      </div>
      <div class="info-note dh-note" id="dry-warn">「试运行」只拉取 ONES 工单并 AI 定位问题（不生成提案、不进审批、不写文件），用来独立验证连通性和定位效果。<br>「运行」走完整流水线产出提案（补丁 + diff + 闸门结果 + 截图），同样不改动目标仓库，人工采纳才写工作区（不 commit、不 push）。<br>运行过程中可实时看到每个阶段的进展，以及大模型的思考与输出。</div>
    </div>
    <div class="df-dr-foot">
      <small>参数即改即生效 · 下一次运行使用当前参数</small>
      <button type="button" class="df-dr-done" @click="closeParams">完成</button>
    </div>
  </aside>
</template>
