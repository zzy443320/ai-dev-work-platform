<script setup>
defineProps({
  label: { type: String, required: true },
  options: { type: Array, required: true },
})
const selected = defineModel({ type: String, required: true })
</script>

<template>
  <div class="workspace-views" role="group" :aria-label="label">
    <button v-for="option in options" :key="option.value" type="button"
            :aria-pressed="selected === option.value" @click="selected = option.value">
      {{ option.label }}
      <span v-if="option.count != null" class="workspace-count">{{ option.count }}</span>
    </button>
  </div>
</template>
