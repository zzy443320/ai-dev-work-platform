<script setup>
import { computed, ref, onMounted, onBeforeUnmount } from 'vue'
import { useDefect } from '../composables/useDefect.js'
import { TABS } from './tabs.js'
import { isOpenStatus } from '../utils/labels.js'

const props = defineProps({
  running: Boolean,
  run: { type: Object, default: () => ({}) },
  status: { type: String, default: '' },
})
defineEmits(['navigate', 'open-proposal'])

const { proposals, proposalsError, openCount } = useDefect()
const review = computed(() => proposals.value
  .filter(({ status }) => isOpenStatus(status) || status === 'apply_failed')
  .slice()
  .sort((a, b) => String(b.updated || b.created || '').localeCompare(String(a.updated || a.created || '')))
  .slice(0, 4))
const shortcuts = TABS.filter(({ name }) => ['chat', 'req', 'reqdev', 'apidebug', 'selftest', 'team'].includes(name))
const reviewStatus = { pending: '待审批', proposed: '待审批', gate_failed: '闸门未通过', invalid: '待处理', apply_failed: '采纳失败' }

const canvas = ref(null)
const particles = Array.from({ length: 740 }, (_, index) => {
  const y = 1 - (index + .5) / 370
  const radius = Math.sqrt(1 - y * y)
  const angle = index * 2.399963
  return [Math.cos(angle) * radius, y, Math.sin(angle) * radius]
})
let frame, sizeObserver, motion, intersectObserver
let visible = true
let width = 0, height = 0, previous = 0

function draw(time) {
  const context = canvas.value?.getContext('2d')
  if (!context || !width || !height) return
  const density = Math.min(devicePixelRatio || 1, 2)
  context.setTransform(density, 0, 0, density, 0, 0)
  context.clearRect(0, 0, width, height)
  const x = width * .53, y = height * .51, r = Math.min(width * .35, height * .36)
  const spin = time * .00032
  const cos = Math.cos(spin), sin = Math.sin(spin)
  for (let ring = 0; ring < 3; ring++) {
    context.beginPath()
    context.strokeStyle = 'rgba(255,137,82,.24)'
    context.ellipse(x, y, r * (1.12 + ring * .15), r * (.33 + ring * .18), -.42, 0, Math.PI * 2)
    context.stroke()
  }
  for (const [px, py, pz] of particles) {
    const depth = px * sin + pz * cos
    const wave = Math.max(0, Math.sin(py * 10 + time * .002))
    context.fillStyle = `rgba(255,${Math.round(113 + wave * 70)},75,${.31 + depth * .23 + wave * .17})`
    context.beginPath()
    context.arc(x + (px * cos - pz * sin) * r, y + (py * .943 + depth * .33) * r,
      .65 + (depth + 1) * .38, 0, Math.PI * 2)
    context.fill()
  }
}

function animate(time) {
  if (time - previous >= 34) {
    draw(time)
    previous = time
  }
  frame = requestAnimationFrame(animate)
}
function syncMotion() {
  cancelAnimationFrame(frame)
  if (motion.matches || !visible) draw(900)
  else frame = requestAnimationFrame(animate)
}
function resize() {
  if (!canvas.value) return
  const box = canvas.value.getBoundingClientRect()
  width = box.width
  height = box.height
  const density = Math.min(devicePixelRatio || 1, 2)
  canvas.value.width = Math.round(width * density)
  canvas.value.height = Math.round(height * density)
  draw(900)
}
onMounted(() => {
  motion = matchMedia('(prefers-reduced-motion: reduce)')
  motion.addEventListener('change', syncMotion)
  sizeObserver = new ResizeObserver(resize)
  sizeObserver.observe(canvas.value)
  intersectObserver = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; syncMotion() })
  intersectObserver.observe(canvas.value)
  resize()
  syncMotion()
})
onBeforeUnmount(() => {
  cancelAnimationFrame(frame)
  sizeObserver?.disconnect()
  intersectObserver?.disconnect()
  motion?.removeEventListener('change', syncMotion)
})
</script>

<template>
  <div class="pulse-home">
    <section class="pulse-hero">
      <div class="pulse-hero-copy">
        <div class="pulse-eyebrow"><i></i> 交付工作台</div>
        <h1>今天要推进<br>哪项交付<span>？</span></h1>
        <p>从待办接手工单，跟踪取证、复验和人工审阅。</p>
        <div class="pulse-home-actions">
          <el-button type="primary" @click="$emit('navigate', 'defect')">打开缺陷修复 ↗</el-button>
          <el-button @click="$emit('navigate', 'chat')">进入问答</el-button>
        </div>
      </div>
      <div class="pulse-orbit" aria-hidden="true"><canvas ref="canvas" /><span>AGENT SIGNAL</span></div>
    </section>

    <div class="pulse-deck">
      <section class="pulse-surface">
        <header><h2>待审阅提案 <small v-if="!proposalsError">{{ openCount }}</small></h2>
          <button class="pulse-link" type="button" @click="$emit('navigate', 'defect')">查看队列 ↗</button>
        </header>
        <p v-if="proposalsError" class="pulse-empty" role="status">无法读取提案：{{ proposalsError }}</p>
        <p v-else-if="!review.length" class="pulse-empty">当前没有待审阅的提案。</p>
        <button v-for="proposal in review" :key="proposal.id" type="button" class="pulse-review"
                @click="$emit('open-proposal', proposal.id)">
          <span><strong>{{ proposal.title || proposal.defect_id || proposal.id }}</strong>
            <small>{{ proposal.defect_id || proposal.id }}</small></span>
          <span>{{ reviewStatus[proposal.status] || proposal.status }}</span>
        </button>
      </section>
      <div class="pulse-side-deck">
        <section class="pulse-surface">
          <header><h2>运行现场</h2><span class="pulse-signal" :class="{ active: running }">{{ status }}</span></header>
          <p v-if="props.run?.running" class="pulse-run-summary">{{ props.run.stage_detail || props.run.stage || props.run.label || '正在运行' }}</p>
          <div class="pulse-shortcuts">
            <button v-for="item in shortcuts" :key="item.name" type="button" @click="$emit('navigate', item.name)">
              {{ item.label }} <span aria-hidden="true">↗</span>
            </button>
          </div>
        </section>
      </div>
    </div>
  </div>
</template>
