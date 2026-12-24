<script setup>
defineProps({ files: { type: Array, required: true } })
</script>

<template>
  <div v-if="files.length" class="workspace-files">
    <details v-for="file in files" :key="file.path">
      <summary><code>{{ file.path }}</code></summary>
      <p v-if="file.description" class="workspace-status">{{ file.description }}</p>
      <pre v-if="file.content" class="log">{{ file.content }}</pre>
      <p v-else class="workspace-status">在产出物详情中查看完整变更。</p>
    </details>
  </div>
  <p v-else class="empty">暂无生成文件。</p>
</template>
