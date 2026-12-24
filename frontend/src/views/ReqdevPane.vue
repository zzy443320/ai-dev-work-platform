<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useTasks } from '../composables/useTasks.js'
import { useParamModel } from '../composables/useParamModel.js'
import { useToast } from '../composables/useToast.js'
import { useReqHandoff } from '../composables/useReqHandoff.js'
import { useArtifacts } from '../composables/useArtifacts.js'
import { isDefaultValue, paramModule } from '../composables/useParamSchema.js'
import ParamLayout from '../components/ParamLayout.vue'
import ParamRail from '../components/ParamRail.vue'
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

const { draft: handoff, take } = useReqHandoff()
watch(handoff, (draft) => {
  if (!draft) return
  const { requirement, notes, source } = take()
  if (requirement) reqDesc.value = requirement
  if (notes) reqNotes.value = notes
  if (source) figmaUrl.value = source
}, { immediate: true })

const params = useParamModel({ figmaUrl, figmaMode, figmaToken, reqDesc, reqContext, reqFramework, reqNotes })

// 2026-12-24（v13/v14 原型落地）：「生成参数」不再常驻顶部，收进右侧抽屉（带遮罩，默认关）。
// 口径与原型一致：抽屉是浮层（打开不让位、不挤画布）；「已改 N」计数与参数轨同源（isDefaultValue）。
const paramsOpen = ref(false)
const pmod = computed(() => paramModule('reqdev') || { fields: [] })
const paramsChanged = computed(() => pmod.value.fields.filter(
  (f) => !isDefaultValue(params.get(f.key), f.default)).length)

function toggleParams() {
  if (!paramsOpen.value) studio.value?.closeModals()
  paramsOpen.value = !paramsOpen.value
}
// 弹窗（属性原文 / 翻译台账）打开时把抽屉收起来，不两层叠着；反之 toggleParams 已先关弹窗
function onEscape(event) {
  if (event.key === 'Escape' && paramsOpen.value) paramsOpen.value = false
}
onMounted(() => window.addEventListener('keydown', onEscape))
onBeforeUnmount(() => window.removeEventListener('keydown', onEscape))

async function openLive(automatic = false) {
  const url = figmaUrl.value.trim()
  if (!url) { toast('先填写 Figma 设计稿链接', 'warn'); return }
  liveOn.value = true
  studio.value?.showBrowser()
  await nextTick()
  // 已有会话的「同地址接用 / 换地址先停再开」统一交给面板 open()：
  // 它会先向后端对齐状态（页面刷新 / 上次遗留会话时前端 running 为 false，
  // 不先同步就会一直撞 409「已在运行」）。
  return livePanel.value?.open(url, automatic)
}

function onInspected(record) {
  const text = (record?.panel || []).join('\n')
  if (text) appendFigmaInspection(`页面「${record.title || ''}」\n${text}`)
}
</script>

<template>
  <ParamLayout name="reqdev" :model="params" inline>
    <section class="panel" id="req-panel">
      <PulseFigmaStudio ref="studio" :source="figmaUrl" :framework="reqFramework" :fetch-design="fetchFigma"
                        :open-browser="openLive" :run-code-task="(onEvent, options) => runTask('reqdev', onEvent, options)"
                        @open-artifact="openArtifact" @modal-open="paramsOpen = false">
        <template #toolbar>
          <button type="button" class="fg-tb-btn fg-tb-params" id="btn-reqdev-params" aria-haspopup="dialog"
                  :aria-expanded="paramsOpen" title="Figma 取稿方式、需求描述与代码风格约定"
                  @click="toggleParams">
            <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 7h16M4 12h16M4 17h16" /><circle cx="9" cy="7" r="2" fill="var(--panel-solid)" /><circle cx="15" cy="12" r="2" fill="var(--panel-solid)" /><circle cx="8" cy="17" r="2" fill="var(--panel-solid)" /></svg>
            生成参数
            <i class="fg-tb-badge" :class="{ z: !paramsChanged }">{{ paramsChanged ? `已改 ${paramsChanged}` : `${pmod.fields.length} 项` }}</i>
          </button>
        </template>
        <template #actions>
          <el-button id="btn-figma" :loading="fetching" :disabled="running" @click="studio.inspect()">拉取设计稿</el-button>
          <el-button id="btn-figma-live" @click="openLive()">内嵌看稿</el-button>
          <el-button v-if="figmaUrl.trim()" :disabled="running || fetching" @click="studio.generate()">仅生成代码</el-button>
          <el-button type="primary" id="btn-reqdev" :disabled="running || fetching"
                     @click="studio.generate(Boolean(figmaUrl.trim()))">
            {{ running ? '运行中…' : figmaUrl.trim() ? '自动取稿并生成' : '生成代码' }}
          </el-button>
        </template>
        <template #source>
          <pre v-if="figmaError" id="figma-tree" class="log" role="alert">{{ figmaError }}</pre>
          <pre v-else id="figma-tree" class="log" data-placeholder="填写 Figma 链接后读取节点。">{{ figmaTree }}</pre>
        </template>
        <template #browser="{ pointer, agentDriving }">
          <LiveBrowserPanel v-if="liveOn" ref="livePanel" :pointer="pointer" :agent-driving="agentDriving"
                            @inspected="onInspected" @stopped="liveOn = false" />
          <template v-else>
            <p class="pulse-agent-message">填写设计稿链接后开始自动取稿，操作画面会显示在这里。</p>
            <el-button class="figma-open-browser" size="small" @click="openLive()">打开内嵌看稿</el-button>
          </template>
        </template>
      </PulseFigmaStudio>
    </section>

    <!-- ===== 抽屉：生成参数（原常驻参数轨整块搬进来） ===== -->
    <div class="fg-dr-mask" :class="{ on: paramsOpen }" aria-hidden="true" @click="paramsOpen = false"></div>
    <aside class="fg-drawer" id="reqdev-params-drawer" :class="{ on: paramsOpen }" role="dialog" aria-modal="true"
           aria-label="生成参数">
      <div class="fg-dr-head">
        <div>
          <h2>生成参数</h2>
          <p>Figma 取稿方式、需求描述与代码风格约定 · 设计稿转代码只是需求开发的一条路径。</p>
        </div>
        <span class="fg-dr-cnt">{{ pmod.fields.length }} 项 · 已改 <b>{{ paramsChanged }}</b></span>
        <button type="button" class="fg-dr-close" aria-label="关闭" @click="paramsOpen = false">×</button>
      </div>
      <div class="fg-dr-body">
        <ParamRail class="fg-dr-rail" name="reqdev" :model="params">
          <template #notes>
            <p class="info-note" id="req-figma-hint">自动取稿时，AI 在浏览器里点选图层。需要登录时可在画面里操作。</p>
          </template>
        </ParamRail>
      </div>
      <div class="fg-dr-foot">
        <small>参数即改即生效 · 下次运行使用当前参数</small>
        <button type="button" class="fg-dr-done" @click="paramsOpen = false">完成</button>
      </div>
    </aside>
  </ParamLayout>
</template>
