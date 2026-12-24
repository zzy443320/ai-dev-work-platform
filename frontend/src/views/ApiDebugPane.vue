<script setup>
import { computed, ref, watch } from 'vue'
import { useTasks } from '../composables/useTasks.js'
import { useParamModel } from '../composables/useParamModel.js'
import { useTaskOutput } from '../composables/useTaskOutput.js'
import { useReqHandoff } from '../composables/useReqHandoff.js'
import ParamLayout from '../components/ParamLayout.vue'
import WorkspaceViews from '../components/WorkspaceViews.vue'
import TaskOutputFiles from '../components/TaskOutputFiles.vue'

const { apiDoc, apiBase, apiFramework, apiContext, apiNotes, running, runTask } = useTasks()
const params = useParamModel({ apiDoc, apiBase, apiFramework, apiContext, apiNotes })
const { artifact, artifactId, files, checklist, error, loading, generate, review } = useTaskOutput('apidebug', runTask)
const { apiDraft } = useReqHandoff()
const handedOff = ref('')

watch(apiDraft, (draft) => {
  if (!draft) return
  handedOff.value = draft
  apiDraft.value = ''
}, { immediate: true })

const views = [
  { value: 'source', label: '契约原文' },
  { value: 'plan', label: '对接方案' },
  { value: 'checks', label: '联调清单' },
]
const view = ref('source')
const apiDocChars = computed(() => apiDoc.value.trim().length)
const inputSignature = computed(() => JSON.stringify([apiDoc.value, apiBase.value, apiFramework.value, apiContext.value, apiNotes.value]))
const lastSignature = ref('')

async function onGenerate() {
  const signature = inputSignature.value
  if (await generate()) {
    lastSignature.value = signature
    view.value = 'plan'
  }
}

function useHandoff() {
  apiNotes.value = [apiNotes.value.trim(), handedOff.value].filter(Boolean).join('\n\n')
  handedOff.value = ''
}
</script>

<template>
  <ParamLayout name="apidebug" :model="params" position="start">
    <template #actions>
      <el-button type="primary" id="btn-apidebug" :loading="loading" :disabled="running"
                 @click="onGenerate">生成联调方案</el-button>
    </template>

    <section class="panel workspace-section" id="api-panel">
      <div class="panel-head"><h2>接口联调</h2></div>
      <div v-if="handedOff" class="info-note">
        <details><summary>需求开发交接内容</summary><pre class="log">{{ handedOff }}</pre></details>
        <el-button size="small" @click="useHandoff">带入联调备注</el-button>
      </div>
      <WorkspaceViews v-model="view" label="接口方案视图" :options="views" />
      <p v-if="error" class="workspace-status" role="alert">{{ error }}</p>
      <p v-if="lastSignature && lastSignature !== inputSignature" class="workspace-status">输入已改动，当前方案对应上次提交的内容。</p>
      <div v-show="view === 'source'" class="api-stage">
        <div class="src-caption">
          <span class="src-title">接口文档原文</span>
          <span v-if="apiDocChars" class="src-state ok">{{ apiDocChars }} 字符</span>
        </div>
        <pre id="api-stage" class="log" data-placeholder="粘贴 Swagger/OpenAPI、Markdown 或 curl 示例。">{{ apiDoc }}</pre>
      </div>
      <div v-show="view === 'plan'">
        <div v-if="artifact" class="workspace-panel-stack">
          <p v-if="artifact.summary">{{ artifact.summary }}</p>
          <div v-if="artifact.endpoints?.length" class="workspace-table">
            <table class="st-table">
              <thead><tr><th>方法</th><th>接口</th><th>说明</th></tr></thead>
              <tbody><tr v-for="(endpoint, index) in artifact.endpoints" :key="index">
                <td>{{ endpoint.method }}</td><td><code>{{ endpoint.path }}</code></td><td>{{ endpoint.note }}</td>
              </tr></tbody>
            </table>
          </div>
          <pre v-if="artifact.plan" class="log">{{ artifact.plan }}</pre>
          <TaskOutputFiles :files="files" />
          <details v-if="artifact.mock_data"><summary>查看 Mock 数据</summary><pre class="log">{{ artifact.mock_data }}</pre></details>
        </div>
        <p v-else class="empty">生成后在这里核对对接步骤和文件。</p>
      </div>
      <div v-show="view === 'checks'">
        <ul v-if="checklist.length" class="workspace-list"><li v-for="(line, index) in checklist" :key="index">{{ line }}</li></ul>
        <p v-else class="empty">暂无联调清单。</p>
        <p v-if="artifact" class="workspace-status">此清单由接口文档生成。实际联调结果需另行记录。</p>
      </div>
      <el-button v-if="artifactId" class="workspace-status" @click="review">审阅产出物</el-button>
    </section>
  </ParamLayout>
</template>
