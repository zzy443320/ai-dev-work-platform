<script setup>
// UI 走查页签（#pane-uiwalk，2026-12-25）：在线上环境对着 Figma 核对页面 / 模块。
//
// 版式来自效果原型 ui-v20 方案 A「双生对位」：任务带 → 左设计稿 / 右线上截图
// （偏差钉在截图对应元素上，可切并排 / 叠加 / 差异）→ 选中项详情条 → 右侧走查清单；
// 走查参数收进任务带的「参数」抽屉（同缺陷修复的抽屉，Esc / 遮罩 / 完成关闭）。
//
// 数据只认后端 `/api/uiwalk/*`（最近一份报告 + 一次走查 + 忽略 + 导出）：
// 原型里的示例判定不在这里出现，没跑过就走空态，判定三态（一致 / 偏差 /
// 无法判断）直接来自后端，前端不做任何美化性改写。
import { computed, onMounted, ref } from 'vue'
import { useUiwalk, UW_MODES, UW_STATUS_LABEL, UW_FILTERS } from '../composables/useUiwalk.js'
import { useParamModel } from '../composables/useParamModel.js'
import { useModuleParams } from '../composables/useModuleParams.js'
import { paramModule, isDefaultValue } from '../composables/useParamSchema.js'
import { toast } from '../composables/useToast.js'
import ParamField from '../components/ParamField.vue'
import ParamLocked from '../components/ParamLocked.vue'

const {
  uwUrl, uwFigma, uwScope, uwViewport, uwChecks, uwLimit,
  report, running, error, stage, stageDetail,
  selectedId, filter, mode, showPins, gridOn,
  items, counts, chipCounts, selected, groups, badItems, pinnedItems, hintText,
  loadLatest, runWalk, selectItem, toggleIgnore, exportReport, copyDefects,
} = useUiwalk()

// 走查参数：schema 驱动（web/params_schema.py 的 uiwalk 模块），读写落回上面的 ref
const params = useParamModel({ uwUrl, uwFigma, uwScope, uwViewport, uwChecks, uwLimit })
const fields = computed(() => (paramModule('uiwalk') || { fields: [] }).fields)
const paramsChanged = computed(() => fields.value.filter(
  (f) => !isDefaultValue(params.get(f.key), f.default)).length)

// 参数抽屉开合走项目的 useModuleParams 单例（Esc 由 App.vue 外壳统一关）
const { register, isOpen, toggle: toggleParamsDrawer, close: closeParamsDrawer } = useModuleParams()
register('uiwalk', false)
const paramsOpen = computed(() => isOpen('uiwalk'))
function openParams() { if (!paramsOpen.value) toggleParamsDrawer('uiwalk') }
function closeParams() { closeParamsDrawer('uiwalk') }

const batch = ref([])
function snapshotBatch() {
  batch.value = [
    { label: '线上页面', value: String(uwUrl.value || '').trim() || '（未填）' },
    { label: 'Figma 设计稿', value: String(uwFigma.value || '').trim() ? '已填' : '（未填）' },
    { label: '视口', value: uwViewport.value || '1440x900' },
    { label: '走查项', value: ['style', 'interaction']
      .filter((k) => (uwChecks.value || {})[k]).map((k) => (k === 'style' ? '样式' : '交互'))
      .join(' / ') || '（未选）' },
  ]
}

function start() {
  if (running.value) return
  if (!String(uwUrl.value || '').trim() || !String(uwFigma.value || '').trim()) {
    openParams()
    toast('先填好「线上页面地址」和「Figma 设计稿链接」', 'warn')
    return
  }
  snapshotBatch()
  runWalk()
}

onMounted(loadLatest)

// ---- 展示派生 ---------------------------------------------------------------
const pad2 = (n) => String(n).padStart(2, '0')

const design = computed(() => (report.value && report.value.design) || {})
const online = computed(() => (report.value && report.value.online) || {})
const viewport = computed(() => (report.value && report.value.viewport)
  || { width: 1440, height: 900 })

function shotUrl(path) {
  const name = String(path || '').split(/[\\/]/).pop()
  return name ? `/screenshots/${encodeURIComponent(name)}` : ''
}
const designShot = computed(() => shotUrl(design.value.image))
const onlineShot = computed(() => shotUrl(online.value.screenshot))

const designLabel = computed(() => {
  const d = design.value
  if (!d.ok) return d.note || '未取到设计稿'
  const bits = [d.file_name || 'Figma', d.node_name || ''].filter(Boolean).join(' / ')
  return d.node_id ? `${bits} · node ${d.node_id}` : bits
})
const designMissing = computed(() => design.value.image_note || '设计稿预览未取到')
const onlineMissing = computed(() => (report.value && report.value.error) || '没有线上截图')

const bandTitle = computed(() => {
  const r = report.value
  if (!r) return ''
  return String(r.scope || '').trim() || String((r.online || {}).title || '').trim() || '线上页面'
})
const bandSub = computed(() => {
  const r = report.value
  if (!r) return ''
  // 用户填的页面/模块名里已经带了 Figma 节点名（如「任务列表页 · 列表区」）就别再拼一遍
  const nodeName = String(((r.design || {}).node_name) || '').trim()
  if (!nodeName || nodeName === bandTitle.value || bandTitle.value.includes(nodeName)) return ''
  return nodeName
})

const shortUrl = computed(() => {
  const raw = String((report.value && report.value.url) || '')
  return raw.replace(/^https?:\/\//i, '')
})
const figmaLabel = computed(() => {
  const d = design.value
  if (!d.ok) return '未取到设计稿'
  const bits = [d.file_name || 'Figma', d.node_name || ''].filter(Boolean).join(' / ')
  return (bits || 'Figma') + (d.node_id ? ` · node ${d.node_id}` : '')
})

const timeText = computed(() => {
  const iso = report.value && report.value.created
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return '—'
  return `${pad2(d.getHours())}:${pad2(d.getMinutes())}`
})

const durationText = computed(() => {
  const ms = Number((report.value && report.value.duration_ms) || 0)
  const s = Math.max(0, Math.round(ms / 1000))
  return `${pad2(Math.floor(s / 60))}:${pad2(s % 60)}`
})

const onlineNote = computed(() => {
  const created = report.value && report.value.created
  let t = ''
  if (created) {
    const d = new Date(created)
    if (!Number.isNaN(d.getTime())) t = `${pad2(d.getHours())}:${pad2(d.getMinutes())}:${pad2(d.getSeconds())}`
  }
  const vp = viewport.value
  return `线上截图${t ? ` · ${t}` : ''} · ${vp.width}×${vp.height}`
})

const kindCount = computed(() => new Set(items.value.map((it) => it.kind)).size)
const noteLines = computed(() => (report.value && report.value.notes) || [])

const filterCounts = computed(() => ({
  all: chipCounts.value.all,
  style: chipCounts.value.style,
  interaction: chipCounts.value.interaction,
  bad: chipCounts.value.bad,
}))

/** 偏差钉的位置：bbox 是视口坐标，按视口宽高换算成百分比（截图等比缩放到栏宽） */
function pct(v, total) {
  const t = Number(total) || 1
  const n = Math.min(Number(v) || 0, t)
  return `${((n / t) * 100).toFixed(3)}%`
}
function hotStyle(it) {
  const vp = viewport.value
  const b = it.bbox || {}
  return {
    left: pct(b.x, vp.width),
    top: pct(b.y, vp.height),
    width: pct(b.w, vp.width),
    height: pct(b.h, vp.height),
  }
}

function shortDelta(it) {
  if (it.ignored) return '已忽略'
  if (it.status === 'ok') return '一致'
  if (it.status === 'na') return '无法判断'
  return it.delta || '偏差'
}
</script>

<template>
  <div class="uw-shell" id="uiwalk-pane">
    <!-- 走查任务带 -->
    <section class="uw-band" id="uiwalk-band">
      <div class="uw-bi" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="6" /><path d="M15.5 15.5L21 21M8.3 11.2l1.7 1.7 3-3.4" /></svg>
      </div>
      <div class="uw-who">
        <h1>
          <template v-if="report">
            {{ bandTitle }}<template v-if="bandSub"><em> · </em>{{ bandSub }}</template>
            <span v-if="counts.bad" class="uw-chip">{{ counts.bad }} 处偏差</span>
          </template>
          <template v-else>{{ running ? '正在走查…' : '尚未走查' }}</template>
          <span v-if="running" class="uw-chip run">走查中{{ stage ? ' · ' + stage : '' }}</span>
        </h1>
        <div v-if="report" class="uw-meta">
          <span class="url" :title="report.url">{{ shortUrl }}</span>
          <span class="sep">·</span><span>视口 <span class="v mono">{{ viewport.width }}×{{ viewport.height }}</span></span>
          <span class="sep">·</span><span>Figma <span class="v">{{ figmaLabel }}</span></span>
          <span class="sep">·</span><span>{{ timeText }} 走查</span>
          <span class="sep">·</span><span>耗时 <span class="v mono">{{ durationText }}</span></span>
        </div>
        <div v-else class="uw-meta">
          <span v-if="running">{{ stageDetail || stage || '正在打开线上页面…' }}</span>
          <span v-else>填好线上页面地址与 Figma 链接后点「开始走查」</span>
        </div>
      </div>
      <div v-if="report" class="uw-kpis">
        <div><b>{{ counts.total }}</b><span>走查项</span></div>
        <div class="g"><b>{{ counts.ok }}</b><span>一致</span></div>
        <div class="r"><b>{{ counts.bad }}</b><span>偏差</span></div>
        <div class="w"><b>{{ counts.na }}</b><span>无法判断</span></div>
      </div>
      <div class="uw-ops">
        <button type="button" class="uw-btn" id="btn-uiwalk-params" aria-haspopup="dialog"
                :aria-expanded="paramsOpen" title="线上页面地址 / Figma 链接 / 视口 / 走查项"
                @click="toggleParamsDrawer('uiwalk')">
          参数 <span class="cn">{{ paramsChanged ? `已改 ${paramsChanged}` : fields.length }}</span>
        </button>
        <button type="button" class="uw-btn primary" id="btn-uiwalk-run" :disabled="running" @click="start">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M20 11a8 8 0 1 0-2.3 5.7" /><path d="M20 5v6h-6" /></svg>
          {{ running ? '走查中…' : (report ? '重新走查' : '开始走查') }}
        </button>
      </div>
    </section>

    <!-- 线上环境打不开 / 采证失败： prominently 放在任务带下面，别让人误把错误页当走查结论 -->
    <div v-if="report && report.error" class="uw-alert" id="uiwalk-alert" role="alert">{{ report.error }}</div>

    <!-- 有结果：双生对位工作区 -->
    <div v-if="report" class="uw-work">
      <section class="uw-cmp" :class="'mode-' + mode" id="uiwalk-cmp" aria-label="对比工作区">
        <div class="uw-cmp-bar">
          <div class="uw-seg" role="group" aria-label="对比模式">
            <button v-for="m in UW_MODES" :key="m.value" type="button" :data-mode="m.value"
                    :class="{ on: mode === m.value }" @click="mode = m.value">{{ m.label }}</button>
          </div>
          <span class="uw-hint" style="margin-left:0">{{ hintText }}</span>
          <button type="button" class="uw-sw" :class="{ on: showPins }" id="uw-sw-pins"
                  role="switch" :aria-checked="showPins" @click="showPins = !showPins"><i class="track"></i>差异标注</button>
          <button type="button" class="uw-sw" :class="{ on: gridOn }" id="uw-sw-grid"
                  role="switch" :aria-checked="gridOn" @click="gridOn = !gridOn"><i class="track"></i>8px 网格</button>
          <span class="uw-hint">点右侧清单项定位</span>
        </div>

        <div class="uw-panes">
          <!-- 设计稿 -->
          <div class="uw-pane figma">
            <div class="uw-pane-h">
              <span class="ptag fg">FIGMA · 设计稿</span>
              <span class="purl" :title="designLabel">{{ designLabel }}</span>
            </div>
            <div class="uw-view" :class="{ grid: gridOn }">
              <img v-if="designShot" class="uw-shot" :src="designShot" alt="Figma 设计稿" />
              <div v-else class="uw-missing">{{ designMissing }}</div>
            </div>
          </div>

          <div class="uw-axis" aria-hidden="true">对 位 轴</div>

          <!-- 线上画面 -->
          <div class="uw-pane online">
            <div class="uw-pane-h">
              <span class="ptag on">线上 · 实时画面</span>
              <span class="purl" :title="report.url">{{ shortUrl }}</span>
              <span class="live"><i></i>LIVE</span>
            </div>
            <div class="uw-view" :class="{ grid: gridOn }">
              <img v-if="onlineShot" class="uw-shot" :src="onlineShot" alt="线上页面截图" />
              <div v-else class="uw-missing">{{ onlineMissing }}</div>
              <template v-if="onlineShot && showPins">
                <button v-for="it in pinnedItems" :key="it.id" type="button" class="uw-hot"
                        :class="[it.status, { on: it.id === selectedId }]" :style="hotStyle(it)"
                        :data-hot="it.id" :title="`#${it.no} ${it.name}`" @click="selectItem(it.id)">
                  <span class="pin">{{ it.no }}</span>
                </button>
              </template>
              <span v-if="onlineShot" class="uw-scale-note">{{ onlineNote }}</span>
            </div>
          </div>
        </div>

        <!-- 选中项详情条 -->
        <div v-if="selected" class="uw-det" id="uw-det">
          <div class="uw-det-h">
            <span class="st" :class="selected.status">{{ UW_STATUS_LABEL[selected.status] }}</span>
            <b>{{ selected.name }}</b>
            <span class="k">#{{ selected.no }}</span>
            <span class="p" :title="selected.where">{{ selected.where }}</span>
            <span class="go">
              <button type="button" class="uw-mini" id="uw-ignore-btn"
                      @click="toggleIgnore(selected)">{{ selected.ignored ? '取消忽略' : '忽略' }}</button>
              <button v-if="selected.status === 'bad' && !selected.ignored" type="button"
                      class="uw-mini primary" id="uw-to-bug" @click="copyDefects(selected)">转缺陷</button>
            </span>
          </div>
          <div class="uw-det-v">
            <div class="cell"><span>设计</span><b>{{ selected.design || '—' }}</b></div>
            <span class="arr">→</span>
            <div class="cell"><span>线上实测</span><b :class="selected.status === 'ok' ? 'grn' : (selected.status === 'bad' ? 'red' : '')">{{ selected.actual || '—' }}</b></div>
            <span class="dtag">{{ selected.ignored ? '已忽略' : (selected.delta || '—') }}</span>
            <span class="cells">{{ selected.note }}</span>
          </div>
          <div class="uw-det-fix">
            <span>修复建议</span>
            <code>{{ selected.fix || '—' }}</code>
            <span class="sp"></span>
            <span class="uw-locate">定位 <span class="mono">{{ selected.selector || '—' }}</span></span>
          </div>
        </div>
        <div v-else class="uw-det uw-det-empty">
          <span class="muted">{{ items.length ? '点左侧清单项查看详情' : '本次没有可判定的走查项' }}</span>
        </div>

        <div v-if="report.error || noteLines.length" class="uw-notes" id="uw-notes">
          <p v-if="report.error" class="uw-note-err">{{ report.error }}</p>
          <ul v-if="noteLines.length"><li v-for="(n, i) in noteLines" :key="i">{{ n }}</li></ul>
        </div>
      </section>

      <!-- 走查清单 -->
      <aside class="uw-rail" aria-label="走查清单">
        <div class="uw-rail-h"><h3>走查清单</h3><span>{{ items.length }} 项 · {{ kindCount }} 类</span></div>
        <div class="uw-ftabs" role="group" aria-label="筛选走查项">
          <button v-for="f in UW_FILTERS" :key="f.key" type="button" :data-filter="f.key"
                  :class="{ on: filter === f.key }" @click="filter = f.key">{{ f.label }} {{ filterCounts[f.key] }}</button>
        </div>
        <div id="uw-list" class="uw-list">
          <template v-for="g in groups" :key="g.kind">
            <div class="uw-gl">{{ g.label }}</div>
            <button v-for="it in g.items" :key="it.id" type="button" class="uw-it"
                    :class="[it.status, { on: it.id === selectedId, ign: it.ignored }]"
                    :data-id="it.id" :data-status="it.status" :data-kind="it.kind"
                    @click="selectItem(it.id)">
              <span class="no">{{ it.no }}</span><span class="dot"></span>
              <span class="tx"><b>{{ it.name }}</b><small>设计 {{ it.design || '—' }} · 实测 {{ it.actual || '—' }}</small></span>
              <em>{{ shortDelta(it) }}</em>
            </button>
          </template>
          <div v-if="!groups.length" class="uw-empty-list">
            {{ items.length ? '这个筛选下没有走查项' : '本次没有走查项' }}
          </div>
        </div>
        <div class="uw-rail-foot">
          <button type="button" class="uw-mini" id="uw-export" @click="exportReport">导出报告</button>
          <span class="sp"></span>
          <button type="button" class="uw-mini primary" id="uw-copy-bad" :disabled="!badItems.length"
                  @click="copyDefects(badItems)">转 {{ badItems.length }} 条偏差</button>
        </div>
      </aside>
    </div>

    <!-- 还没有结果：空态（不补假数据） -->
    <div v-else class="uw-work uw-work-empty">
      <section class="uw-empty" id="uiwalk-empty">
        <div class="uw-empty-ico" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="6" /><path d="M15.5 15.5L21 21M8.3 11.2l1.7 1.7 3-3.4" /></svg>
        </div>
        <h2>{{ running ? '正在走查…' : '还没有走查结果' }}</h2>
        <p v-if="running">{{ stage ? `当前阶段：${stage}${stageDetail ? ' · ' + stageDetail : ''}` : '正在打开线上页面…' }}</p>
        <p v-else>在线上环境打开这个页面，按 Figma 的文本节点逐项比字号 / 字重 / 颜色 / 宽度，并实测可点击元素的 hover 反馈，最后给你一张逐条判定表。</p>
        <div v-if="!running" class="uw-steps" aria-hidden="true">
          <span>① 打开线上页面</span><i>→</i><span>② 读取设计稿</span><i>→</i>
          <span>③ 样式比对</span><i>→</i><span>④ 交互核验</span><i>→</i><span>⑤ 判定表</span>
        </div>
        <div class="uw-empty-ops">
          <button type="button" class="uw-btn" id="btn-uw-empty-params" @click="openParams">设置走查参数</button>
          <button type="button" class="uw-btn primary" id="btn-uw-empty-run" :disabled="running" @click="start">{{ running ? '走查中…' : '开始走查' }}</button>
        </div>
        <p v-if="error" class="uw-empty-err">{{ error }}</p>
        <p class="uw-empty-note">不调大模型：结论来自页面 computed style 与 hover 实测；对不上的写「无法判断」，不硬判。</p>
      </section>
      <aside class="uw-rail uw-rail-empty" aria-label="走查清单">
        <div class="uw-rail-h"><h3>走查清单</h3><span>0 项</span></div>
        <div class="uw-empty-list">还没有走查记录。跑一次走查后，判定项会列在这里。</div>
      </aside>
    </div>

    <!-- 走查参数抽屉（同缺陷修复的抽屉：Esc / 遮罩 / 完成收起，开合走 useModuleParams） -->
    <div class="uw-dr-mask" :class="{ on: paramsOpen }" aria-hidden="true" @click="closeParams"></div>
    <aside class="uw-drawer" id="uiwalk-params-drawer" :class="{ on: paramsOpen }" role="dialog"
           aria-modal="true" aria-label="走查参数" :aria-hidden="paramsOpen ? 'false' : 'true'">
      <div class="uw-dr-head">
        <div>
          <h2>走查参数</h2>
          <p>线上页面 + Figma 设计稿；视口决定线上截图的宽高。只读采证，不改仓库。</p>
        </div>
        <span class="uw-dr-cnt">{{ fields.length }} 项 · 已改 <b>{{ paramsChanged }}</b></span>
        <button type="button" class="uw-dr-close" id="btn-uiwalk-params-close" aria-label="关闭"
                @click="closeParams">×</button>
      </div>
      <div class="uw-dr-body">
        <ParamLocked v-if="running" title="走查参数" :items="batch"
                     note="走查按启动时的参数推进，跑动中改这些值对这一批无效；本次结束后表单恢复可编辑。" />
        <div v-else class="uw-dr-fields">
          <ParamField v-for="f in fields" :key="f.key" :field="f" :model="params" variant="rail" />
        </div>
        <div class="info-note uw-note">
          样式比对：按 Figma 短文本节点在页面上找完全一致的元素，比字号 / 字重 / 颜色 / 宽度；位置与容器间距暂不比。<br>
          交互核验：只做 hover 实测、不点击（避免在线上触发写操作）；Figma 静态稿没声明交互规格的标「无法判断」。
        </div>
      </div>
      <div class="uw-dr-foot">
        <small>只读采证 · 截图每次重跑覆盖上一批（不越堆越多）</small>
        <button type="button" class="uw-dr-done" @click="closeParams">完成</button>
      </div>
    </aside>
  </div>
</template>