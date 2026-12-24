<script setup>
import { nextTick, ref, watch } from 'vue'
import { useTasks } from '../composables/useTasks.js'
import { useParamModel } from '../composables/useParamModel.js'
import { useToast } from '../composables/useToast.js'
import { useReqHandoff } from '../composables/useReqHandoff.js'
import { useArtifacts } from '../composables/useArtifacts.js'
import ParamLayout from '../components/ParamLayout.vue'
import LiveBrowserPanel from '../components/LiveBrowserPanel.vue'
import PulseFigmaStudio from '../components/PulseFigmaStudio.vue'

const {
  figmaMode, fetching, figmaTree, figmaError, fetchFigma, appendFigmaInspection,
  figmaUrl, figmaToken, reqFramework, reqDesc, reqContext, reqNotes, running, runTask,
} = useTasks()
const { toast } = useToast()
const { openArtifact } = useArtifacts()
const studio = ref(null)
const liveOn = ref(false)
const livePanel = ref(null)
let openedSession

const { draft: handoff, take } = useReqHandoff()
watch(handoff, (draft) => {
  if (!draft) return
  const { requirement, notes, source } = take()
  if (requirement) reqDesc.value = requirement
  if (notes) reqNotes.value = notes
  if (source) figmaUrl.value = source
}, { immediate: true })

const params = useParamModel({ figmaUrl, figmaMode, figmaToken, reqDesc, reqContext, reqFramework, reqNotes })

async function openLive(automatic = false) {
  const url = figmaUrl.value.trim()
  if (!url) { toast('先填写 Figma 设计稿链接', 'warn'); return }
  liveOn.value = true
  studio.value?.showBrowser()
  await nextTick()
  const current = livePanel.value?.session
  const figmaDesign = automatic || current?.design_url === url
  if (livePanel.value?.running && current?.id && current.id === openedSession &&
      ((current.design_url || current.url) !== url || (automatic && !current.design_url))) {
    await livePanel.value.close()
    liveOn.value = true
    await nextTick()
  }
  const opened = await livePanel.value?.open(url, figmaDesign)
  if (opened) openedSession = opened.id
  return opened
}

function onInspected(record) {
  const text = (record?.panel || []).join('\n')
  if (text) appendFigmaInspection(`页面「${record.title || ''}」\n${text}`)
}
</script>

<template>
  <ParamLayout name="reqdev" :model="params" position="start">
    <template #actions>
      <el-button id="btn-figma" :loading="fetching" :disabled="running" @click="studio.inspect()">拉取设计稿</el-button>
      <el-button id="btn-figma-live" @click="openLive()">内嵌看稿</el-button>
      <el-button v-if="figmaUrl.trim()" :disabled="running || fetching" @click="studio.generate()">仅生成代码</el-button>
      <el-button type="primary" id="btn-reqdev" :disabled="running || fetching"
                 @click="studio.generate(Boolean(figmaUrl.trim()))">
        {{ running ? '运行中…' : figmaUrl.trim() ? '自动取稿并生成' : '生成代码' }}
      </el-button>
    </template>
    <template #notes>
      <p class="info-note" id="req-figma-hint">自动取稿时，AI 在浏览器里点选图层。需要登录时可在画面里操作。</p>
    </template>
    <section class="panel" id="req-panel">
      <div class="panel-head"><h2>Figma 转代码</h2></div>
      <PulseFigmaStudio ref="studio" :source="figmaUrl" :framework="reqFramework" :fetch-design="fetchFigma"
                        :open-browser="openLive" :run-code-task="(onEvent, options) => runTask('reqdev', onEvent, options)"
                        @open-artifact="openArtifact">
        <template #source>
          <pre v-if="figmaError" id="figma-tree" class="log" role="alert">{{ figmaError }}</pre>
          <pre v-else id="figma-tree" class="log" data-placeholder="填写 Figma 链接后读取节点。">{{ figmaTree }}</pre>
        </template>
        <template #browser="{ pointer, agentDriving }">
          <LiveBrowserPanel v-if="liveOn" ref="livePanel" :pointer="pointer" :agent-driving="agentDriving"
                            @inspected="onInspected" @stopped="liveOn = false" />
          <template v-else>
            <div class="figma-column-head"><h3>Figma 操作</h3></div>
            <p class="pulse-agent-message">填写设计稿链接后开始自动取稿，操作画面会显示在这里。</p>
            <el-button class="figma-open-browser" size="small" @click="openLive()">打开内嵌看稿</el-button>
          </template>
        </template>
      </PulseFigmaStudio>
    </section>
  </ParamLayout>
</template>
