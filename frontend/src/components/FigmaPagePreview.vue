<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { api } from '../api/client.js'
import { previewDocument } from '../utils/figmaPreview.js'

const props = defineProps({
  files: { type: Array, required: true },
  framework: { type: String, required: true },
  entry: { type: String, default: '' },
  runId: { type: Number, required: true },
  generating: Boolean,
})
const frame = ref(null)
const page = ref('')
const error = ref('')
const runtimeError = ref('')
const compiling = ref(false)
let timer
let pending
let token
let submitted = ''

function reset() {
  clearTimeout(timer)
  timer = undefined
  pending?.abort()
  pending = undefined
  token = undefined
  submitted = page.value = error.value = runtimeError.value = ''
  compiling.value = false
}

function schedule() {
  if (timer || pending || !props.files.some(file => file.path && file.content)) return
  timer = setTimeout(render, props.generating ? 1000 : 50)
}

async function render() {
  timer = undefined
  const files = props.files.filter(file => file.path && file.content && !file.edits?.length)
    .map(({ path, content }) => ({ path, content }))
  const payload = { framework: props.framework, entry: props.entry, files }
  const signature = JSON.stringify(payload)
  if (!files.length || signature === submitted) return
  submitted = signature
  const controller = new AbortController()
  pending = controller
  compiling.value = true
  try {
    const output = await api.figmaPreview(payload, controller.signal)
    const id = crypto.randomUUID()
    const document = await previewDocument(output, id)
    if (pending !== controller) return
    token = id
    page.value = document
    error.value = runtimeError.value = ''
  } catch (problem) {
    if (pending === controller) error.value = problem?.message || String(problem)
  } finally {
    if (pending === controller) {
      compiling.value = false
      pending = undefined
      if (props.files.some(file => file.path && file.content)) schedule()
    }
  }
}

function onMessage(event) {
  if (!token || event.source !== frame.value?.contentWindow || event.data?.preview !== token) return
  runtimeError.value = String(event.data.error || '').slice(0, 500)
}

watch(() => props.runId, reset)
watch(() => [props.files, props.framework, props.entry, props.generating], schedule, { immediate: true })
onMounted(() => window.addEventListener('message', onMessage))
onBeforeUnmount(() => {
  reset()
  window.removeEventListener('message', onMessage)
})
</script>

<template>
  <section class="figma-preview" aria-label="页面预览">
    <div class="figma-column-head"><h3>页面预览</h3><small v-if="compiling">更新中…</small></div>
    <iframe v-if="page" ref="frame" :srcdoc="page" title="生成组件的页面预览"
            sandbox="allow-scripts" referrerpolicy="no-referrer" />
    <p v-if="runtimeError || (!generating && error)" class="pulse-agent-message" role="alert">
      {{ runtimeError || error }}
    </p>
    <p v-else-if="!page" class="pulse-agent-message">
      {{ compiling ? '正在编译当前代码…' : '预览会在组件代码可运行后更新。' }}
    </p>
  </section>
</template>
