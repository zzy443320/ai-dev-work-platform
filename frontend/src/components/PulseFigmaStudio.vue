<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { api } from '../api/client.js'
import { previewFigmaFiles } from '../utils/figmaStream.js'
import { extractTokens, highlightLine, languageOf, mapTokens } from '../utils/figmaRun.js'
import WorkspaceViews from './WorkspaceViews.vue'
import FigmaPagePreview from './FigmaPagePreview.vue'

const props = defineProps({
  source: { type: String, default: '' },
  framework: { type: String, required: true },
  fetchDesign: { type: Function, required: true },
  openBrowser: { type: Function, required: true },
  runCodeTask: { type: Function, required: true },
})
const emit = defineEmits(['open-artifact', 'modal-open'])
const views = [
  { value: 'workflow', label: '转代码工作台' },
  { value: 'design', label: '设计稿结构' },
  { value: 'log', label: '运行日志' },
]
const view = ref('workflow')
const design = ref(null)
const loading = ref(false)
const generating = ref(false)
const selected = ref(0)
const artifact = ref(null)
const codeError = ref('')
const raw = ref('')
const savedFiles = ref(null)
const filePath = ref('')
const codeBody = ref(null)
const history = ref([])
const pointer = ref(null)
const evidence = ref(null)
const inspections = ref([])
const phase = ref('')
const status = ref('')
const previewEntry = ref('')
const runId = ref(0)
const runFramework = ref('')
const rightView = ref('code')
const elapsed = ref(0)
// 2026-12-24（v14 原型）：属性证据条与底部两块卡片收成弹窗；聚焦画布一键放大
const focusOn = ref(false)
const modal = ref('')
// 运行阶段的事实标记：事件流里没有「阶段完成」事件，这些由前端在收到对应
// 事件时点亮，空闲时留着，这样停下后阶段轨仍能说清走到哪一步。
const ranAuto = ref(false)
const opened = ref(false)
const ready = ref(false)
const sawPointer = ref(false)
const genStarted = ref(false)
const saving = ref(false)
let frame = 0
let buffer = ''
let workflow
let tick = 0

const layers = computed(() => (design.value?.nodes || []).slice(0, 32))
const activeLayer = computed(() => layers.value[selected.value])
const properties = {
  layoutMode: '布局', itemSpacing: '间距', cornerRadius: '圆角', paddingTop: '上内边距',
  paddingRight: '右内边距', paddingBottom: '下内边距', paddingLeft: '左内边距',
}
const files = computed(() => savedFiles.value ?? previewFigmaFiles(raw.value))
const currentFile = computed(() => {
  const list = files.value
  const picked = list.find((file) => file.path === filePath.value)
  if (picked) return picked
  // 流式输出时跟随最后一个文件（正在写的那份），停下后回到第一个
  return generating.value ? list[list.length - 1] : list[0]
})
const lines = computed(() => (currentFile.value?.content ? currentFile.value.content.split('\n') : []))
const codeLang = computed(() => languageOf(currentFile.value?.path))

const shapes = computed(() => {
  const boxes = layers.value.flatMap((node, index) => {
    const { x, y, width, height } = node.bounds || {}
    return [x, y, width, height].every(Number.isFinite) && width > 0 && height > 0
      ? [{ node, index, x, y, width, height }] : []
  })
  if (!boxes.length) return []
  const minX = Math.min(...boxes.map(({ x }) => x))
  const minY = Math.min(...boxes.map(({ y }) => y))
  const width = Math.max(...boxes.map((box) => box.x + box.width)) - minX
  const height = Math.max(...boxes.map((box) => box.y + box.height)) - minY
  return boxes.map((box) => ({
    ...box,
    style: {
      left: `${100 * (box.x - minX) / width}%`, top: `${100 * (box.y - minY) / height}%`,
      width: `${100 * box.width / width}%`, height: `${100 * box.height / height}%`,
    },
  }))
})

// ---- 运行现场（双生翻译）的派生数据：全部来自真实事件与产出物，不补假值 ----

const inspectedCount = computed(() => inspections.value.length)
const evidenceLines = computed(() => inspections.value
  .reduce((sum, item) => sum + (item.panel || []).length, 0))
const tokens = computed(() => extractTokens(inspections.value))
const mappedTokens = computed(() => mapTokens(tokens.value, files.value))
const mappedCount = computed(() => mappedTokens.value.filter((token) => token.mapped).length)
const doneFileCount = computed(() => {
  const filled = files.value.filter((file) => file.content).length
  // 流式中 / 被停止时最后一个文件仍是半成品，不算「已写出」
  if (!generating.value && artifact.value) return filled
  return Math.max(0, filled - 1)
})
const totalLines = computed(() => files.value
  .reduce((sum, file) => sum + (file.content ? file.content.split('\n').length : 0), 0))
const queuePercent = computed(() => (files.value.length
  ? Math.round(100 * doneFileCount.value / files.value.length) : 0))
const elapsedText = computed(() => {
  if (!generating.value) return '—'
  const mm = String(Math.floor(elapsed.value / 60)).padStart(2, '0')
  const ss = String(elapsed.value % 60).padStart(2, '0')
  return `${mm}:${ss}`
})
const designTitle = computed(() => {
  if (design.value?.file_name) return design.value.file_name
  try {
    if (!props.source) return 'Figma 画布'
    const last = new URL(props.source).pathname.split('/').filter(Boolean).pop() || ''
    return last ? decodeURIComponent(last).replace(/[-_]+/g, ' ') : 'Figma 画布'
  } catch (_) {
    return 'Figma 画布'
  }
})
const designMeta = computed(() => {
  if (design.value?.node_count) return `${design.value.node_count} 个节点 · ${props.framework}`
  return props.framework || '未拉取节点'
})
const streamingCurrent = computed(() => {
  const list = files.value
  return generating.value && !!currentFile.value && currentFile.value.path === list[list.length - 1]?.path
})
const rightTag = computed(() => {
  if (generating.value) return '正在写出'
  if (artifact.value) return '已保存'
  if (codeError.value) return '未完成'
  if (status.value === '已停止' || status.value === '运行失败') return status.value
  return '待生成'
})
const fileMeta = computed(() => {
  const index = files.value.findIndex((file) => file.path === currentFile.value?.path)
  return files.value.length ? `第 ${index + 1} / ${files.value.length} 个文件` : '等待生成'
})
const statusLine = computed(() => {
  if (status.value) return status.value
  if (generating.value) return '正在准备…'
  if (inspections.value.length || files.value.length || artifact.value) return '等待运行'
  return '等待运行：点「自动取稿并生成」，AI 会在画布里点选图层，并把读到的属性逐拍翻译成代码。'
})

function push(stage, label, hint, state) {
  stage.push({ label, hint, state })
}

const stages = computed(() => {
  const list = []
  const g = generating.value
  const auto = ranAuto.value
  const saved = !!artifact.value && savedFiles.value !== null
  const failed = !g && !!codeError.value
  const stopped = !g && !saved && !codeError.value && !!status.value && status.value === '已停止'
  const hasGen = genStarted.value || files.value.length > 0
  const gotAttr = inspections.value.length > 0

  // 1 打开 Figma
  if (auto) {
    if (opened.value) push(list, '打开 Figma', '已连接浏览器', 'done')
    else if (g) push(list, '打开 Figma', '正在打开…', 'cur')
    else push(list, '打开 Figma', failed ? '未打开' : '未开始', 'off')
  } else {
    push(list, '打开 Figma', hasGen || saved ? '输入里没带设计稿' : '未开始', 'off')
  }

  // 2 画布就绪
  if (auto && ready.value) push(list, '画布就绪', '1440 × 900', 'done')
  else if (auto && g && opened.value) {
    const hint = phase.value === 'login' ? '请在画面里完成登录' : phase.value === 'loading' ? '画布加载中' : '等待画布'
    push(list, '画布就绪', hint, 'cur')
  } else {
    push(list, '画布就绪', auto ? (failed ? '未就绪' : '等待中') : (hasGen || saved ? '未取稿' : '等待中'), 'off')
  }

  // 3 识别节点
  if (auto && (sawPointer.value || gotAttr || hasGen || saved)) push(list, '识别节点', `${inspectedCount.value} 个相关节点`, 'done')
  else if (auto && g && phase.value === 'inspection') push(list, '识别节点', 'AI 正在识别…', 'cur')
  else push(list, '识别节点', !auto && (hasGen || saved) ? '未取稿' : '等待中', 'off')

  // 4 读取属性
  if (auto && (hasGen || saved || (!g && gotAttr))) push(list, '读取属性', `${inspectedCount.value} 个已读取`, 'done')
  else if (auto && g && (gotAttr || sawPointer.value)) {
    push(list, '读取属性', pointer.value?.label ? `正在读取「${pointer.value.label}」` : `${inspectedCount.value} 个已读取`, 'cur')
  } else push(list, '读取属性', !auto && (hasGen || saved) ? '未取稿' : '等待中', 'off')

  // 5 生成代码
  if (saved) push(list, '生成代码', `${files.value.length} 个文件`, 'done')
  else if (g && hasGen) push(list, '生成代码', currentFile.value?.path || 'AI 正在写出', 'cur')
  else if (failed && hasGen) push(list, '生成代码', '生成未完成', 'fail')
  else if (stopped) push(list, '生成代码', '已停止', 'fail')
  else push(list, '生成代码', '等待中', 'off')

  // 6 保存产出物
  if (saved) push(list, '保存产出物', artifact.value?.id || '已保存', 'done')
  else if (saving.value) push(list, '保存产出物', '写入产出物…', 'cur')
  else if (failed && hasGen) push(list, '保存产出物', '未保存', 'fail')
  else push(list, '保存产出物', '等待中', 'off')

  return list
})

function log(message) {
  history.value.push({ message, time: new Date().toLocaleTimeString('zh-CN') })
}

async function inspect() {
  if (loading.value || generating.value) return
  view.value = 'design'
  const source = props.source
  loading.value = true
  log('开始读取设计稿')
  try {
    const result = await props.fetchDesign()
    if (source !== props.source) return
    if (!result) { log('设计稿读取失败，检查取稿来源与配置'); return }
    design.value = result
    selected.value = 0
    log(`已读取 ${result.node_count ?? layers.value.length} 个节点`)
  } finally {
    loading.value = false
  }
}

function onEvent(event) {
  if (event.type === 'delta' && event.text) {
    genStarted.value = true
    buffer += event.text
    if (!frame) frame = requestAnimationFrame(() => { frame = 0; raw.value = buffer })
  } else if (event.type === 'reset') {
    buffer = raw.value = ''
    runId.value++
  } else if (event.type === 'phase') {
    phase.value = event.phase
    status.value = event.message
    log(event.message)
    if (['loading', 'login', 'inspection', 'generation'].includes(event.phase)) opened.value = true
    if (['inspection', 'generation'].includes(event.phase)) ready.value = true
    if (event.phase === 'generation') genStarted.value = true
  } else if (event.type === 'pointer') {
    pointer.value = event
    sawPointer.value = true
    if (event.action === 'click') status.value = `正在读取「${event.label}」`
  } else if (event.type === 'inspection') {
    evidence.value = event
    inspections.value.push(event)
    log(`已读取「${event.label}」的属性`)
  } else if (event.type === 'notice') {
    log(event.message)
  }
}

function clearOutput() {
  runId.value++
  artifact.value = savedFiles.value = pointer.value = evidence.value = null
  previewEntry.value = filePath.value = buffer = raw.value = codeError.value = status.value = ''
  history.value = []
  inspections.value = []
  ranAuto.value = opened.value = ready.value = sawPointer.value = genStarted.value = saving.value = false
  elapsed.value = 0
  stopTimer()
}

function startTimer() {
  stopTimer()
  const startedAt = Date.now()
  elapsed.value = 0
  tick = setInterval(() => { elapsed.value = Math.floor((Date.now() - startedAt) / 1000) }, 1000)
}

function stopTimer() {
  if (tick) clearInterval(tick)
  tick = 0
}

async function generate(automatic = false) {
  view.value = 'workflow'
  if (loading.value || generating.value) return
  clearOutput()
  runFramework.value = props.framework
  ranAuto.value = automatic
  generating.value = true
  startTimer()
  const controller = new AbortController()
  workflow = controller
  const signal = controller.signal
  phase.value = automatic ? 'opening' : 'generation'
  if (!automatic) genStarted.value = true
  status.value = automatic ? '正在打开 Figma' : '正在生成代码'
  log(status.value)
  try {
    const figmaSession = automatic ? await props.openBrowser(true) : null
    if (signal.aborted) return
    if (automatic && !figmaSession?.id) throw new Error('Figma 浏览器未连接，请检查左侧会话。')
    if (automatic) opened.value = true
    const result = await props.runCodeTask(event => {
      if (!signal.aborted) onEvent(event)
    }, { figmaSession, signal })
    if (signal.aborted || result?.cancelled) return
    if (!result?.artifact?.id) throw new Error(result?.error || '请先读取设计稿或填写需求描述。')
    artifact.value = { ...result.artifact, mode: result.ai_mode }
    saving.value = true
    const record = await api.artifact(result.artifact.id)
    if (signal.aborted) return
    const shownPath = currentFile.value?.path || ''
    savedFiles.value = record.files || []
    if (!filePath.value && shownPath && savedFiles.value.some((file) => file.path === shownPath)) {
      filePath.value = shownPath
    }
    previewEntry.value = record.preview_entry || ''
    if (!result.ok || record.error) codeError.value = record.error || '模型输出不完整，请查看产出物。'
    status.value = codeError.value || `产出物已保存，包含 ${savedFiles.value.length} 个文件`
    log(status.value)
  } catch (problem) {
    if (signal.aborted) return
    codeError.value = problem?.message || String(problem)
    status.value = '运行失败'
    log(codeError.value)
  } finally {
    cancelAnimationFrame(frame)
    frame = 0
    raw.value = buffer
    generating.value = false
    saving.value = false
    phase.value = ''
    pointer.value = null
    stopTimer()
    workflow = undefined
  }
}

function stop() {
  if (!workflow || workflow.signal.aborted) return
  workflow.abort()
  status.value = '已停止'
  log(status.value)
}

// 弹窗（属性原文 / 翻译台账）：柱在组件内部，打开弹窗时告知外壳把参数抽屉收起来
function openModal(which) {
  modal.value = which
  emit('modal-open')
}
function closeModals() { modal.value = '' }

// Esc：先关弹窗，再退聚焦（抽屉的 Esc 由 ReqdevPane 自己管）
function onKeydown(event) {
  if (event.key !== 'Escape') return
  if (modal.value) { modal.value = ''; return }
  if (focusOn.value) focusOn.value = false
}

function chipState(file, index) {
  const list = files.value
  if (generating.value && index === list.length - 1) return 'now'
  if (!file.content) return ''
  if (!generating.value && !artifact.value) return 'part'
  return 'done'
}

function renderLine(line, index) {
  const html = highlightLine(line, codeLang.value)
  if (streamingCurrent.value && index === lines.value.length - 1) {
    return `${html}<span class="fg-caret" aria-hidden="true"></span>`
  }
  return html
}

watch(raw, async () => {
  if (filePath.value || view.value !== 'workflow') return
  await nextTick()
  if (codeBody.value) codeBody.value.scrollTop = codeBody.value.scrollHeight
})
watch(() => props.source, () => {
  stop()
  clearOutput()
  design.value = null
  selected.value = 0
})
watch(view, () => { closeModals() })
onBeforeUnmount(() => {
  workflow?.abort()
  cancelAnimationFrame(frame)
  stopTimer()
  window.removeEventListener('keydown', onKeydown)
})
onMounted(() => window.addEventListener('keydown', onKeydown))
defineExpose({ inspect, generate, stop, closeModals, showBrowser: () => { view.value = 'workflow' } })
</script>

<template>
  <!-- 工具栏：模块名 + 三个页签 + 动作（生成参数 / 翻译台账由外壳与组件各自提供） -->
  <div class="fg-toolbar">
    <span class="fg-tb-title"><i class="fg-tb-dot" aria-hidden="true"></i>Figma 转代码</span>
    <WorkspaceViews v-model="view" label="Figma 工作台视图" :options="views" />
    <div class="fg-tb-actions">
      <slot name="toolbar" />
      <button type="button" class="fg-tb-btn" id="btn-fg-ledger" aria-haspopup="dialog"
              :aria-expanded="modal === 'ledger'" title="设计令牌 → 代码变量 · 文件队列" @click="openModal('ledger')">
        <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 5h16M4 12h16M4 19h10" /><path d="M18 17l2 2 3-3" /></svg>
        翻译台账 <i class="fg-tb-badge">{{ mappedCount }}/{{ tokens.length }}</i>
      </button>
      <slot name="actions" />
    </div>
  </div>
  <div v-show="view === 'design'" class="workspace-panel-stack">
    <p v-if="loading" class="pulse-agent-message" role="status">正在读取设计稿…</p>
    <div v-if="layers.length" class="pulse-agent-viewer">
      <nav class="pulse-agent-tree" aria-label="图层">
        <h3>节点树</h3>
        <p v-if="design.node_count > layers.length" class="workspace-status">预览 {{ layers.length }} / {{ design.node_count }} 个节点</p>
        <button v-for="(node, index) in layers" :key="node.id" type="button" :aria-pressed="selected === index"
                @click="selected = index">{{ node.name }}</button>
      </nav>
      <section class="pulse-agent-stage" aria-label="节点布局示意">
        <small>{{ design.file_name }} · Figma 节点坐标</small>
        <div v-if="shapes.length" class="pulse-agent-plane">
          <div v-for="shape in shapes" :key="shape.node.id" class="pulse-agent-shape"
               :class="{ selected: selected === shape.index }" :style="shape.style">
            <span v-if="selected === shape.index">{{ shape.node.name }}</span>
          </div>
        </div>
        <p v-else>当前节点没有可用的边界坐标。</p>
      </section>
      <aside v-if="activeLayer" class="pulse-agent-inspector" aria-label="节点信息">
        <h3>节点信息</h3>
        <strong>{{ activeLayer.name }}</strong><p>{{ activeLayer.label }}</p>
        <dl>
          <div><dt>节点 ID</dt><dd>{{ activeLayer.id }}</dd></div>
          <div v-if="activeLayer.bounds"><dt>宽 × 高</dt><dd>{{ activeLayer.bounds.width }} × {{ activeLayer.bounds.height }}</dd></div>
          <div v-for="(value, key) in activeLayer.attributes || {}" :key="key">
            <dt>{{ properties[key] || key }}</dt><dd>{{ value }}</dd>
          </div>
        </dl>
      </aside>
    </div>
    <details :open="!layers.length"><summary>设计稿结构与原文</summary><slot name="source" /></details>
  </div>

  <div v-show="view === 'workflow'" class="fg-studio" :class="{ running: generating, focus: focusOn }">
    <header class="fg-headline">
      <div class="fg-hl-l">
        <div class="fg-overline">Design → Code · 翻译现场</div>
        <h1>设计在左，代码在右，<em>AI 在中间逐拍翻译</em></h1>
        <p class="fg-status" role="status">{{ statusLine }}</p>
      </div>
      <div class="fg-hl-r">
        <div class="fg-stats">
          <div class="fg-stat"><b>{{ inspectedCount }}<small>个</small></b><span>节点属性已读</span></div>
          <div class="fg-stat hi"><b>{{ mappedCount }}<small>/{{ tokens.length }}</small></b><span>令牌已映射</span></div>
          <div class="fg-stat"><b>{{ doneFileCount }}<small>/{{ files.length }}</small></b><span>文件已写出</span></div>
        </div>
        <div class="fg-actions">
          <el-button v-if="generating" size="small" @click="stop">停止运行</el-button>
          <el-button v-if="artifact" type="primary" size="small" @click="emit('open-artifact', artifact.id)">审阅产出物</el-button>
        </div>
      </div>
    </header>
    <p v-if="codeError" class="pulse-agent-message fg-error" role="alert">{{ codeError }}</p>

    <ol class="fg-rail" aria-label="运行阶段">
      <li v-for="stage in stages" :key="stage.label" class="fg-rail-step" :class="stage.state">
        <span class="fg-rs-dot" aria-hidden="true">{{ stage.state === 'done' ? '✓' : stage.state === 'cur' ? '●' : stage.state === 'fail' ? '!' : '·' }}</span>
        <div class="fg-rs-txt"><b>{{ stage.label }}</b><small>{{ stage.hint }}</small></div>
      </li>
    </ol>

    <div class="fg-twin">
      <section class="fg-pane fg-design-pane" aria-label="Figma 操作">
        <div class="fg-pane-head">
          <span class="fg-tag">设计稿</span>
          <b class="fg-file-name" :title="designTitle">{{ designTitle }}</b>
          <span class="fg-meta">{{ designMeta }}</span>
          <span class="fg-zoom">1440 × 900</span>
          <button v-if="evidence" type="button" class="fg-head-btn" id="btn-fg-evidence" aria-haspopup="dialog"
                  :aria-expanded="modal === 'evidence'" title="查看 AI 从画布读到的节点属性原文" @click="openModal('evidence')">
            <svg viewBox="0 0 24 24" width="11" height="11" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 6h16M4 12h11M4 18h7" /></svg>
            <span>属性 {{ evidenceLines }} 行</span>
          </button>
          <button type="button" class="fg-head-btn" id="btn-fg-focus" :aria-pressed="focusOn"
                  :title="focusOn ? '退出聚焦（Esc）' : '把画布放到最大，收起代码栏（Esc 退出）'" @click="focusOn = !focusOn">
            <svg viewBox="0 0 24 24" width="11" height="11" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M8 3H3v5M16 3h5v5M8 21H3v-5M16 21h5v-5" /></svg>
            <span>{{ focusOn ? '退出聚焦' : '聚焦画布' }}</span>
          </button>
        </div>
        <div class="fg-design-body">
          <slot name="browser" :pointer="pointer" :agent-driving="phase === 'inspection'" />
        </div>
      </section>

      <div class="fg-spine" aria-hidden="true">
        <div class="fg-orb"><i></i><i></i><span>AI</span></div>
        <div class="fg-spine-txt">{{ generating ? 'AI 翻译中' : artifact ? '翻译完成' : '待命中' }}<br />design → code</div>
      </div>

      <section class="fg-pane fg-code-pane" aria-label="生成代码">
        <div class="fg-pane-head">
          <span class="fg-tag v" :class="{ on: generating }">{{ rightTag }}</span>
          <b class="fg-file-name" :title="currentFile?.path">{{ currentFile?.path || '生成代码' }}</b>
          <span class="fg-meta">{{ fileMeta }}</span>
          <span class="fg-zoom">{{ elapsedText }}</span>
          <div class="fg-viewswitch" role="group" aria-label="右栏视图">
            <button type="button" :aria-pressed="rightView === 'code'" @click="rightView = 'code'">代码</button>
            <button type="button" :aria-pressed="rightView === 'preview'" @click="rightView = 'preview'">预览</button>
          </div>
        </div>
        <div v-show="rightView === 'code'" class="fg-code-wrap">
          <nav v-if="files.length" class="fg-filechips" aria-label="代码文件">
            <button v-for="(file, index) in files" :key="file.path" type="button" class="fg-chip"
                    :class="chipState(file, index)" :aria-pressed="file.path === currentFile?.path"
                    :title="file.path" @click="filePath = file.path">
              <i aria-hidden="true"></i>{{ file.path }}
            </button>
          </nav>
          <div v-if="files.length" class="fg-code" ref="codeBody">
            <template v-if="currentFile?.content">
              <div v-for="(line, index) in lines" :key="index" class="fg-cl" :class="{ act: streamingCurrent && index === lines.length - 1 }">
                <i class="n" aria-hidden="true">{{ index + 1 }}</i>
                <code v-html="renderLine(line, index)"></code>
              </div>
            </template>
            <p v-else class="pulse-agent-message">正在等待文件正文。</p>
          </div>
          <p v-else class="pulse-agent-message">{{ generating ? '正在等待代码输出…' : '代码生成后会在这里显示。' }}</p>
        </div>
        <div v-show="rightView === 'preview'" class="fg-preview-wrap">
          <FigmaPagePreview :files="files" :framework="runFramework || framework" :entry="previewEntry"
                            :run-id="runId" :generating="generating" />
        </div>
        <div class="fg-pane-foot">
          <span v-if="evidence">引用画布 <b>{{ evidence.label }}</b></span>
          <span v-else>等待读取画布</span>
          <span aria-hidden="true">·</span>
          <span>已写出 <b>{{ lines.length }}</b> 行</span>
          <span class="fg-grow"></span>
          <span>产出物 <b>{{ artifact?.id || '—' }}</b></span>
        </div>
      </section>
    </div>
  </div>

  <div v-show="view === 'log'" class="workspace-card">
    <ol v-if="history.length" class="workspace-list">
      <li v-for="(event, index) in history" :key="index"><code>{{ event.time }}</code> · {{ event.message }}</li>
    </ol>
    <p v-else class="empty">读取节点或生成代码后显示运行记录。</p>
  </div>

  <!-- ===== 弹窗：读到的节点属性（原设计稿下的证据条） ===== -->
  <!-- 挂在 .panel 里是安全的：pulse.css 里 #pane-reqdev > .panel 的动画改成 backwards，
       动画结束不再留 transform（否则 .panel 会成为 fixed 的包含块，弹窗不居中、
       遮罩只盖住面板）。 -->
  <div class="fg-modal-mask" :class="{ on: !!modal }" @click="modal = ''"></div>
  <div class="fg-modal evidence" id="fg-modal-evidence" :class="{ on: modal === 'evidence' }"
       role="dialog" aria-modal="true" aria-labelledby="fg-ev-title">
    <div class="fg-modal-head">
      <span class="fg-tag ghost">属性</span>
      <h2 id="fg-ev-title">读到的节点属性</h2>
      <span class="fg-modal-meta">{{ inspections.length }} 个节点 · {{ evidenceLines }} 行</span>
      <button type="button" class="fg-modal-close" aria-label="关闭" @click="modal = ''">×</button>
    </div>
    <div class="fg-modal-body">
      <p class="fg-modal-lead">AI 在内嵌看稿里点选图层后，从 Figma 右栏读到的属性原文（等宽，未加工）。右侧代码里的字号 / 颜色 / 间距，就是从这里翻译出来的。</p>
      <div v-if="inspections.length" class="fg-ev-list">
        <section v-for="(item, index) in inspections" :key="index" class="fg-ev-item">
          <h4>{{ item.label }} <small>{{ (item.panel || []).length }} 行</small></h4>
          <pre class="fg-ev-pre">{{ (item.panel || []).join('\n') }}</pre>
        </section>
      </div>
      <p v-else class="fg-empty">还没有读到节点属性。</p>
    </div>
    <div class="fg-modal-foot"><span>来源：内嵌看稿 · 点选读属性</span></div>
  </div>

  <!-- ===== 弹窗：翻译台账（原底部两块卡片） ===== -->
  <div class="fg-modal ledger" id="fg-modal-ledger" :class="{ on: modal === 'ledger' }"
       role="dialog" aria-modal="true" aria-labelledby="fg-lg-title">
    <div class="fg-modal-head">
      <span class="fg-tag v">台账</span>
      <h2 id="fg-lg-title">翻译台账</h2>
      <span class="fg-modal-meta">{{ mappedCount }} / {{ tokens.length }} 已映射 · 文件 {{ doneFileCount }} / {{ files.length }} · {{ totalLines }} 行</span>
      <button type="button" class="fg-modal-close" aria-label="关闭" @click="modal = ''">×</button>
    </div>
    <div class="fg-modal-body">
      <p class="fg-modal-lead">左边是 AI 从 Figma 属性里认出的<b>设计令牌</b>，右边是它在生成代码里第一次出现的位置；找不到就如实标「未出现」，不编已映射。</p>
      <div v-if="mappedTokens.length" class="fg-ledger-sum">
        <span class="fg-ls-lab">令牌</span>
        <span v-for="token in mappedTokens" :key="token.key" class="fg-ls-chip" :class="{ miss: !token.mapped }">
          <i v-if="token.swatch" :style="{ background: token.swatch }" aria-hidden="true"></i>{{ token.label }} <b>{{ token.mapped ? '✓' : '·' }}</b>
        </span>
      </div>
      <div class="fg-ledger-cards">
        <section class="fg-card" aria-label="设计令牌翻译">
          <h3>设计令牌 → 代码变量 <small>{{ mappedCount }} / {{ tokens.length }} 已映射</small></h3>
          <div v-if="mappedTokens.length" class="fg-toks">
            <div v-for="token in mappedTokens" :key="token.key" class="fg-tok">
              <span v-if="token.swatch" class="fg-sw" :style="{ background: token.swatch }" aria-hidden="true"></span>
              <span v-else class="fg-sw num" aria-hidden="true"></span>
              <b>{{ token.label }}</b>
              <span class="fg-ar" aria-hidden="true">→</span>
              <code v-if="token.mapped" :title="`${token.mapped.path}:${token.mapped.line}`">{{ token.mapped.code }}</code>
              <code v-else class="missing">未在生成代码里出现</code>
              <em v-if="token.mapped" aria-label="已映射">✓</em><em v-else class="miss" aria-label="未映射">·</em>
            </div>
          </div>
          <p v-else class="fg-empty">读取画布属性后，这里会列出 AI 读到的设计令牌与对应代码。</p>
        </section>
        <section class="fg-card" aria-label="文件队列">
          <h3>文件队列 <small>{{ doneFileCount }} / {{ files.length }} · {{ totalLines }} 行</small></h3>
          <div class="fg-prog" aria-hidden="true"><i :style="{ width: queuePercent + '%' }"></i></div>
          <div v-if="files.length" class="fg-filerow">
            <button v-for="(file, index) in files" :key="file.path" type="button" class="fg-fp"
                    :class="chipState(file, index)" @click="filePath = file.path; rightView = 'code'">
              {{ file.path }}
            </button>
          </div>
          <p v-else class="fg-empty">生成代码后，这里会列出要写出的文件队列。</p>
        </section>
      </div>
    </div>
    <div class="fg-modal-foot"><span>口径：令牌只认代码里真实出现过的位置</span></div>
  </div>
</template>
