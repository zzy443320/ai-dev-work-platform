<script setup>
// 顺序由后端按 updated 倒序给出，前端不重排。
import { ChatLineRound } from '@element-plus/icons-vue'
import { relTime } from '../utils/format.js'

defineProps({
  sessions: { type: Array, default: () => [] },
  current: { type: String, default: '' },
  error: { type: String, default: '' },
})

const emit = defineEmits(['open'])
</script>

<template>
  <div class="chat-sessions" id="chat-sessions">
    <span v-if="error" class="muted">会话列表加载失败：{{ error }}</span>
    <span v-else-if="!sessions.length" class="muted">发出第一条消息后，会话会显示在这里。</span>
    <button v-for="s in sessions" :key="s.id" type="button" class="chat-chip"
            :class="{ active: s.id === current }"
            :aria-current="s.id === current ? 'true' : undefined"
            :title="s.title" @click="emit('open', s.id)">
      <el-icon class="chat-chip-icon" aria-hidden="true"><ChatLineRound /></el-icon>
      <span class="chat-chip-title">{{ s.title || '新会话' }}</span>
      <span class="chat-chip-meta">{{ s.count || 0 }} 条 · {{ relTime(s.updated) }}</span>
    </button>
  </div>
</template>
