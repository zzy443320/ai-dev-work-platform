<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { api } from '../api/client.js'
import { previewFigmaFiles } from '../utils/figmaStream.js'
import WorkspaceViews from './WorkspaceViews.vue'
import FigmaPagePreview from './FigmaPagePreview.vue'

const props = defineProps({
  source: { type: String, default: '' },
  framework: { type: String, required: true },
  fetchDesign: { type: Function, required: true },
  openBrowser: { type: Function, required: true },
  runCodeTask: { type: Function, required: true },
})
const emit = defineEmits(['open-artifact'])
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
const phase = ref('')
const status = ref('')
const previewEntry = ref('')
const runId = ref(0)
const runFramework = ref('')
let frame = 0
let buffer = ''
let workflow

const layers = computed(() => (design.value?.nodes || []).slice(0, 32))
const activeLayer = computed(() => layers.value[selected.value])
const properties = {
  layoutMode: '布局', itemSpacing: '间距', cornerRadius: '圆角', paddingTop: '上内边距',
  paddingRight: '右内边距', paddingBottom: '下内边距', paddingLeft: '左内边距',
}
const files = computed(() => savedFiles.value ?? previewFigmaFiles(raw.value))
const currentFile = computed(() => files.value.find((file) => file.path === filePath.value) || files.value[0])
const lines = computed(() => (currentFile.value?.content || '').split('\n'))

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
    buffer += event.text
    if (!frame) frame = requestAnimationFrame(() => { frame = 0; raw.value = buffer })
  } else if (event.type === 'reset') {
    buffer = raw.value = ''
    runId.value++
  } else if (event.type === 'phase') {
    phase.value = event.phase
    status.value = event.message
    log(event.message)
  } else if (event.type === 'pointer') {
    pointer.value = event
    if (event.action === 'click') status.value = `正在读取「${event.label}」`
  } else if (event.type === 'inspection') {
    evidence.value = event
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
}

async function generate(automatic = false) {
  view.value = 'workflow'
  if (loading.value || generating.value) return
  clearOutput()
  runFramework.value = props.framework
  generating.value = true
  const controller = new AbortController()
  workflow = controller
  const signal = controller.signal
  phase.value = automatic ? 'opening' : 'generation'
  status.value = automatic ? '正在打开 Figma' : '正在生成代码'
  log(status.value)
  try {
    const figmaSession = automatic ? await props.openBrowser(true) : null
    if (signal.aborted) return
    if (automatic && !figmaSession?.id) throw new Error('Figma 浏览器未连接，请检查左侧会话。')
    const result = await props.runCodeTask(event => {
      if (!signal.aborted) onEvent(event)
    }, { figmaSession, signal })
    if (signal.aborted || result?.cancelled) return
    if (!result?.artifact?.id) throw new Error(result?.error || '请先读取设计稿或填写需求描述。')
    artifact.value = { ...result.artifact, mode: result.ai_mode }
    const record = await api.artifact(result.artifact.id)
    if (signal.aborted) return
    savedFiles.value = record.files || []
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
    phase.value = ''
    pointer.value = null
    workflow = undefined
  }
}

function stop() {
  if (!workflow || workflow.signal.aborted) return
  workflow.abort()
  status.value = '已停止'
  log(status.value)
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
onBeforeUnmount(() => { workflow?.abort(); cancelAnimationFrame(frame) })
defineExpose({ inspect, generate, stop, showBrowser: () => { view.value = 'workflow' } })
</script>

<template>
  <WorkspaceViews v-model="view" label="Figma 工作台视图" :options="views" />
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

  <div v-show="view === 'workflow'">
    <div class="panel-head">
      <span role="status">{{ status || '等待运行' }}</span>
      <el-button v-if="generating" size="small" @click="stop">停止运行</el-button>
      <el-button v-if="artifact" type="primary" size="small" @click="emit('open-artifact', artifact.id)">审阅产出物</el-button>
    </div>
    <p v-if="codeError" class="pulse-agent-message" role="alert">{{ codeError }}</p>
    <div class="figma-workflow-grid">
      <section class="figma-workflow-browser" aria-label="Figma 操作">
        <slot name="browser" :pointer="pointer" :agent-driving="phase === 'inspection'" />
        <details v-if="evidence" class="figma-evidence" open>
          <summary>{{ evidence.label }} · 节点属性</summary>
          <pre>{{ evidence.panel.join('\n') }}</pre>
        </details>
      </section>
      <section class="figma-workflow-code" aria-label="生成代码">
        <div class="figma-column-head"><h3>生成代码</h3><small v-if="phase === 'generation'">实时输出</small></div>
        <nav v-if="files.length" class="pulse-agent-tree" aria-label="代码文件">
        <button v-for="file in files" :key="file.path" type="button"
                :aria-pressed="file.path === currentFile?.path" @click="filePath = file.path">{{ file.path }}</button>
        </nav>
        <div v-if="files.length" class="pulse-agent-code" ref="codeBody">
          <template v-if="currentFile?.content">
            <div v-for="(line, index) in lines" :key="index" class="pulse-code-line"><i aria-hidden="true">{{ index + 1 }}</i><code>{{ line }}</code></div>
          </template>
          <p v-else class="pulse-agent-message">正在等待文件正文。</p>
        </div>
        <p v-else class="pulse-agent-message">{{ generating ? '正在等待代码输出…' : '代码生成后会在这里显示。' }}</p>
      </section>
      <FigmaPagePreview :files="files" :framework="runFramework || framework" :entry="previewEntry"
                        :run-id="runId" :generating="generating" />
    </div>
  </div>

  <div v-show="view === 'log'" class="workspace-card">
    <ol v-if="history.length" class="workspace-list">
      <li v-for="(event, index) in history" :key="index"><code>{{ event.time }}</code> · {{ event.message }}</li>
    </ol>
    <p v-else class="empty">读取节点或生成代码后显示运行记录。</p>
  </div>
</template>
