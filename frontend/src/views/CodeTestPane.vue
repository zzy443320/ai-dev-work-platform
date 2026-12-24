<script setup>
import { computed, ref } from 'vue'
import { useTasks } from '../composables/useTasks.js'
import { useParamModel } from '../composables/useParamModel.js'
import { useTaskOutput } from '../composables/useTaskOutput.js'
import ParamLayout from '../components/ParamLayout.vue'
import WorkspaceViews from '../components/WorkspaceViews.vue'
import TaskOutputFiles from '../components/TaskOutputFiles.vue'

const {
  testFile, testFramework, testFocus, testLoading, testPreview, testError, testPreviewPath,
  loadTestFile, running, runTask,
} = useTasks()
const params = useParamModel({ testFile, testFramework, testFocus })
const { artifact, artifactId, files, checklist, loading, error, generate, review } = useTaskOutput('codetest', runTask)
const view = ref('files')
const generatedPath = ref('')
const previewStale = computed(() => !!testPreviewPath.value && testPreviewPath.value !== testFile.value.trim())
const views = [{ value: 'files', label: '源码与测试' }, { value: 'checks', label: '覆盖清单' }]

async function onPreview() {
  view.value = 'files'
  await loadTestFile()
}

async function onGenerate() {
  const path = testFile.value.trim()
  if (!path) { await loadTestFile(); return }
  const needsPreview = !testPreview.value || previewStale.value
  const preview = needsPreview ? loadTestFile() : null
  if (await generate()) {
    generatedPath.value = path
    view.value = 'files'
  }
  await preview
}
</script>

<template>
  <ParamLayout name="codetest" :model="params">
    <template #actions>
      <el-button id="btn-test-load" :loading="testLoading" @click="onPreview">预览文件</el-button>
      <el-button type="primary" id="btn-codetest" :disabled="running" :loading="loading"
                 @click="onGenerate">生成测试代码</el-button>
    </template>
    <section class="panel workspace-section" id="test-panel">
      <div class="panel-head"><h2>代码测试</h2></div>
      <WorkspaceViews v-model="view" label="代码测试视图" :options="views" />
      <p v-if="error" class="workspace-status" role="alert">{{ error }}</p>
      <div v-show="view === 'files'" class="workspace-columns">
        <section class="workspace-card">
          <h3>目标源码</h3>
          <p v-if="testLoading" class="workspace-status" role="status">读取中…</p>
          <p v-if="previewStale" class="workspace-status">路径已改动，预览仍来自 <code>{{ testPreviewPath }}</code>。</p>
          <pre v-if="testError" id="test-preview" class="log" role="alert">{{ testError }}</pre>
          <pre v-else id="test-preview" class="log" data-placeholder="填写仓库内路径后预览目标文件。" v-html="testPreview" />
        </section>
        <section class="workspace-card">
          <h3>生成的测试文件</h3>
          <p v-if="generatedPath" class="workspace-status"><code>{{ generatedPath }}</code> · 待核对执行结果</p>
          <TaskOutputFiles :files="files" />
          <el-button v-if="artifactId" class="workspace-status" @click="review">审阅产出物</el-button>
        </section>
      </div>
      <div v-show="view === 'checks'" class="workspace-panel-stack">
        <p v-if="artifact?.summary">{{ artifact.summary }}</p>
        <div v-if="artifact?.cases?.length" class="workspace-table">
          <table class="st-table">
            <thead><tr><th>用例</th><th>覆盖内容</th></tr></thead>
            <tbody><tr v-for="(entry, index) in artifact.cases" :key="index"><td>{{ entry.name }}</td><td>{{ entry.purpose }}</td></tr></tbody>
          </table>
        </div>
        <ul v-if="checklist.length" class="workspace-list"><li v-for="(item, index) in checklist" :key="index">{{ item }}</li></ul>
        <p v-else class="empty">生成测试后查看覆盖建议和执行命令。</p>
      </div>
    </section>
  </ParamLayout>
</template>
