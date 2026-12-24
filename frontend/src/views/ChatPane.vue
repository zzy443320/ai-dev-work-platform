<script setup>
// 问答页签（#pane-chat）。旧版 index.html:170-233 + app.js:3830-4337 的等价迁移。
//
// 与前一个页签（统计）不同的两处：
//   1. 有长驻副作用（消息流、附件上传），所以逻辑全放 useChat composable，
//      组件只做「事件 → composable 方法」的映射；
//   2. 有 DOM 时序要求：新消息到达要自动滚到底，但「用户在往上翻历史」时不能抢滚动，
//      这一条旧版用 chatNearBottom() 判定，这里原样保留。
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
  ArrowRight, Box, ChatLineRound, Close, Connection, EditPen, Expand, Fold, MoreFilled,
  Paperclip, Plus, Promotion, QuestionFilled, Warning,
} from '@element-plus/icons-vue'
import { useChat } from '../composables/useChat.js'
import { useArtifacts } from '../composables/useArtifacts.js'
import { useChatRails } from '../composables/useChatRails.js'
import ArtifactsPanel from '../components/ArtifactsPanel.vue'
import ChatSessions from '../components/ChatSessions.vue'
import ChatMessage from '../components/ChatMessage.vue'
import ChatPending from '../components/ChatPending.vue'
import ChatAttachBar from '../components/ChatAttachBar.vue'
import { wireKbLinks } from '../utils/format.js'

// 注意：必须解构，不能写成 `const c = useChat()` 再到模板里用 `c.xxx`。
// `<script setup>` 只对**顶层绑定**的 ref 做模板自动解包；`c` 是个普通对象，
// `c.useRepo` 在模板里拿到的是 ref 对象本身，`v-model="c.useRepo"` 会绑错东西
// （表现就是勾选框能点、但 localStorage 永远不写）。这个坑在统计页签没踩到，
// 是因为那里本来就是解构的。
const {
  // 偏好
  useRepo, allowPatch, persistPrefs,
  // 会话
  sessions, sessionsError, current, messages,
  loadSessions, openSession, newSession, clearSession, deleteSession,
  // 发送
  busy, draft, liveTools, status, toolsText,
  send: send0, stop,
  // 附件
  pendingAtts, uploading, removeAtt, uploadFiles, onPaste, onDrop: onDropFiles,
  sendDisabled,
} = useChat()

const textEl = ref(null)
const fileEl = ref(null)
const streamEl = ref(null)
const dropEl = ref(null)
const historyExpandEl = ref(null)
const historyFoldEl = ref(null)
const dragging = ref(false)
const references = ref([])
const samples = [
  { icon: Connection, label: '了解项目', text: '这个项目的路由是怎么配的？' },
  { icon: Warning, label: '排查报错', text: '这个报错可能是什么原因？' },
  { icon: EditPen, label: '起草改动', text: '怎样给组件补上加载状态？' },
]
const sessionTitle = computed(() => sessions.value.find((item) => item.id === current.value)?.title || '新会话')
const sessionArtifacts = computed(() => [...new Map(messages.value.flatMap(({ meta }) =>
  meta?.artifact ? [[meta.artifact, { id: meta.artifact, title: meta.artifactTitle || meta.artifact }]] : [],
)).values()].reverse())

// 会话历史、线索面板和使用说明的开合状态。
// 模块级单例 + localStorage 记忆，见 useChatRails。
const { historyCollapsed, artOpen, helpOpen,
        toggleHistory, toggleArt, toggleHelp, closeFloats } = useChatRails()

async function changeHistoryVisibility() {
  toggleHistory()
  await nextTick()
  const toggle = historyCollapsed.value ? historyExpandEl.value : historyFoldEl.value
  toggle?.focus()
}

// 产出物计数给标题栏按钮上的小角标用（useArtifacts 是单例，与抽屉下面板同一份数据）
// loadArtifacts 也取自这里：问答生成提案后要刷新那份共享列表（见 send()）。
const { listFor, loadArtifacts } = useArtifacts()
const artifactBadge = computed(() => listFor('chat').badge)
const artifactCount = computed(() => sessionArtifacts.value.length)

const emit = defineEmits(['open-artifact', 'open-kb-doc'])

watch(messages, () => {
  const links = streamEl.value?.querySelectorAll('.chat-msg.ai a[data-kb-link]') || []
  references.value = [...new Map([...links].map((link) => {
    const path = link.dataset.kbLink
    return [path, { path, title: link.textContent.trim() || path }]
  })).values()]
}, { deep: true, flush: 'post' })

/**
 * 吸附式跟随：stick=true 时输出增长自动滚到最新；用户往上翻历史就解除吸附，
 * 翻回底部再恢复。旧版在每次内容变化时用一次性 nearBottom() 判断 —— 模型一次
 * 吐出一大段（>140px）就会误判「用户在翻历史」，之后再也不跟随，表现就是
 * 「大模型输出后不会自动滚到最新」。吸附状态只在用户真实滚动时变化，不受
 * 单次输出体量影响。
 */
const stick = ref(true)
/** 距底部多少像素内算「贴着底」 */
const BOTTOM_EPS = 60

/** 用户滚动 #chat-stream 时更新吸附状态（程序滚到底也会触发本事件，方向一致无副作用） */
function onStreamScroll() {
  const box = streamEl.value
  if (!box) return
  stick.value = box.scrollHeight - box.scrollTop - box.clientHeight < BOTTOM_EPS
}

/** 吸附时把消息区滚到底 */
function scrollStream() {
  const box = streamEl.value
  if (box && stick.value) box.scrollTop = box.scrollHeight
}

// 消息 / 草稿 / 状态变化后：吸附则跟随，否则保持用户当前阅读位置
watch(
  () => [messages.value.length, draft.out, draft.think, liveTools.value.length,
         status.value, toolsText.value],
  async () => {
    await nextTick()
    scrollStream()
  }
)

async function send() {
  const el = textEl.value
  const text = (el && el.value) || ''
  stick.value = true // 刚发消息必然要看最新回复
  const res = await send0(text)
  if (el) el.value = ''
  await nextTick()
  scrollStream()
  // 这次问答生成了改动提案 → 产出物浮窗里的列表立刻刷新。
  // 不刷的表现：浮窗里停在发送前的空列表，得切页签才看得到新提案。
  // 刻意**不自动弹开浮窗**：浮窗带遮罩，自动弹会打断对话（用户正要看回答，却被
  // 一层遮罩盖住）；标题栏按钮上的计数角标足以提示「有新的产出物」。
  if (res && res.artifact) await loadArtifacts('chat')
}

function onKeydown(e) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    send()
  }
}

/** 空态建议问题：点一下直接替用户提问（填进输入框 → 走同一条 send 链路） */
async function askSample(text) {
  const el = textEl.value
  if (!el || busy.value) return
  el.value = text
  await send()
}

function pickFile() {
  const fi = fileEl.value
  if (fi) fi.click()
}

function onFileChange(e) {
  const fi = e.target
  uploadFiles(fi.files)
  fi.value = '' // 清空，同一个文件再选一次也要能触发 change
}

/* 拖拽：dragover 必须 preventDefault，否则 drop 事件根本不会触发 */
function onDragEnter(e) {
  if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy'
  dragging.value = true
}

function onDragOver(e) {
  if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy'
  dragging.value = true
}

function onDragLeave(e) {
  // 只有真正离开本元素时才收高亮（子元素间移动也会触发 dragleave）
  const el = dropEl.value
  if (el && e.relatedTarget && el.contains(e.relatedTarget)) return
  dragging.value = false
}

function onDrop(e) {
  dragging.value = false
  onDropFiles(e)
}

async function openArtifact(id) {
  emit('open-artifact', id)
}

/** Esc 收起浮层（浮层没有焦点陷阱，键盘用户也得能关掉） */
function onEsc(e) {
  if (e.key === 'Escape') closeFloats()
}

onMounted(async () => {
  await loadSessions()
  // markdown 里的站内相对链接（分类/缺陷.md）交给上层路由到知识库弹窗
  wireKbLinks(streamEl.value, (rel) => emit('open-kb-doc', rel))
  window.addEventListener('keydown', onEsc)
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onEsc)
})
</script>

<template>
  <section class="chat-pane" aria-label="问答">
    <div class="chat-grid workspace-chat" :class="{ 'rail-history-collapsed': historyCollapsed, 'show-chat-sources': artOpen }">
      <aside class="chat-rail" id="chat-rail-history" aria-label="会话历史" :class="{ collapsed: historyCollapsed }">
        <button type="button" class="rail-expand" id="chat-history-expand" ref="historyExpandEl"
                title="展开会话历史" aria-label="展开会话历史" aria-controls="chat-sessions"
                aria-expanded="false" @click="changeHistoryVisibility">
          <el-icon><Expand /></el-icon><span>会话历史</span>
        </button>

        <div class="rail-card">
          <div class="rail-card-head">
            <span class="rail-card-title">会话历史</span>
            <button type="button" class="rail-fold" id="chat-history-fold" ref="historyFoldEl"
                    title="收起会话历史" aria-label="收起会话历史" aria-controls="chat-sessions"
                    aria-expanded="true" @click="changeHistoryVisibility">
              <el-icon><Fold /></el-icon>
            </button>
          </div>
          <el-button id="btn-chat-new" :icon="Plus" @click="newSession()">新建会话</el-button>
          <ChatSessions class="vertical" :sessions="sessions" :current="current"
                        :error="sessionsError" @open="openSession" />
        </div>
      </aside>

      <div class="chat-main">
        <header class="chat-main-head">
          <div class="chat-heading">
            <h2 :title="sessionTitle">{{ sessionTitle }}</h2>
            <p class="chat-head-hint" id="chat-head-hint">只读仓库 · 改动经人工采纳后写入</p>
          </div>
          <div class="chat-actions">
            <el-button id="btn-chat-artifacts" :icon="Box" :class="{ 'is-on': artOpen }"
                       aria-controls="chat-art-drawer" :aria-expanded="artOpen" title="查看会话引用与产出物"
                       @click="toggleArt">
              线索与产出物
              <span class="mini-count" id="chat-art-count"
                    :class="{ alert: artifactBadge.alert, hidden: !artifactCount }">{{ artifactCount }}</span>
            </el-button>
            <el-button id="btn-chat-help" :icon="QuestionFilled" :class="{ 'is-on': helpOpen }"
                       title="使用说明" aria-label="使用说明" aria-controls="chat-help-pop"
                       :aria-expanded="helpOpen" @click="toggleHelp" />
            <el-dropdown v-if="current" trigger="click" placement="bottom-end">
              <el-button :icon="MoreFilled" title="会话操作" aria-label="会话操作" />
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item id="btn-chat-clear" @click="clearSession()">清空消息</el-dropdown-item>
                  <el-dropdown-item id="btn-chat-del" divided @click="deleteSession()">删除会话</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </div>
        </header>

        <div class="chat-box">
          <div id="chat-stream" ref="streamEl" class="chat-stream" @scroll="onStreamScroll">
            <div v-if="!messages.length && !busy" class="chat-empty">
              <span class="chat-empty-logo" aria-hidden="true"><el-icon><ChatLineRound /></el-icon></span>
              <h3 class="chat-empty-title">有什么想问的？</h3>
              <p class="chat-empty-note">从项目代码入手，也可以附上截图或日志来排查问题。</p>
              <div class="chat-empty-tips">
                <button v-for="sample in samples" :key="sample.label" type="button" class="chat-tip"
                        @click="askSample(sample.text)">
                  <el-icon class="chat-tip-icon"><component :is="sample.icon" /></el-icon>
                  <span class="chat-tip-label">{{ sample.label }}</span>
                  <el-icon class="chat-tip-arrow"><ArrowRight /></el-icon>
                  <span class="chat-tip-text">{{ sample.text }}</span>
                </button>
              </div>
            </div>

            <ChatMessage v-for="(m, i) in messages" :key="i" :msg="m"
                         @open-artifact="openArtifact" />
            <ChatPending v-if="busy" :think="draft.think" :out="draft.out" :tools="liveTools" />

            <!-- 运行状态行：放进消息流内部（空闲时整个隐藏），不再用一条带分隔线的
                 状态条横在消息区与输入框中间 —— 那条分隔带就是把「会话区」和
                 「对话框」隔开的东西。 -->
            <div class="chat-live" id="chat-live" :class="{ hidden: !status && !toolsText }">
              <span class="chat-status" id="chat-status">{{ status }}</span>
              <span class="muted" id="chat-tools">{{ toolsText }}</span>
            </div>
          </div>

          <!-- 输入区嵌在聊天容器内（.chat-box）底部，视觉上与消息区一体 -->
          <div class="chat-input" id="chat-input">
            <div class="chat-drop" id="chat-drop" ref="dropEl" :class="{ dragging }"
                 @dragenter.prevent="onDragEnter" @dragover.prevent="onDragOver"
                 @dragleave.prevent="onDragLeave" @drop.prevent="onDrop">
              <div class="chat-attach" id="chat-attach">
                <ChatAttachBar :atts="pendingAtts" :uploading="uploading" @remove="removeAtt" />
              </div>
              <!-- 保留原生 textarea：id 被 Playwright fill/press/读 value，且 send() 直接读 el.value -->
              <textarea id="chat-text" ref="textEl" rows="2" aria-label="输入问题"
                        placeholder="输入问题，或粘贴代码、日志和截图…"
                        @keydown="onKeydown" @paste="onPaste" />
              <div class="chat-attach-bar">
                <!-- 保留原生 file input：Element 的 el-upload 事件模型与原生差别大，硬套会丢 paste/drop 链路 -->
                <input type="file" id="chat-file" ref="fileEl" multiple class="hidden"
                       accept="image/*,.pdf,.txt,.log,.md,.csv,.json,.xml,.yml,.yaml,.ts,.tsx,.js,.jsx,.vue,.css,.scss,.py,.java,.go,.sh,.sql,.ini,.conf,.patch,.diff"
                       @change="onFileChange">
                <el-button id="btn-chat-upload" text :icon="Paperclip" title="上传或拖入附件"
                           @click="pickFile">添加附件</el-button>
                <span class="chat-attach-hint muted" id="chat-attach-hint"
                      :class="{ hidden: !!pendingAtts.length }">支持拖入文件</span>
                <!-- 发送/停止收进输入卡片内部的右下角（主流 AI 对话的输入条形态） -->
                <span class="chat-send-area">
                  <el-button id="btn-chat-stop" size="small" :class="{ hidden: !busy }"
                             title="断开当前输出（服务端会跑完这一次调用，结果仍会存进会话）"
                             @click="stop()">停止</el-button>
                  <el-button type="primary" id="btn-chat-send" :icon="Promotion" :disabled="sendDisabled"
                             @click="send">发送</el-button>
                </span>
              </div>
            </div>
            <div class="chat-input-options">
              <label class="switch" title="允许在仓库中只读搜索代码">
                <input type="checkbox" id="chat-use-repo" v-model="useRepo" @change="persistPrefs">
                <span class="track" /><span class="switch-label">允许查仓库</span>
              </label>
              <label class="switch" title="允许生成改动提案，人工采纳后才写入仓库">
                <input type="checkbox" id="chat-allow-patch" v-model="allowPatch" @change="persistPrefs">
                <span class="track" /><span class="switch-label">可出改动提案</span>
              </label>
              <span class="chat-input-keys"><kbd>Enter</kbd> 发送 <kbd>Shift + Enter</kbd> 换行</span>
            </div>
          </div>
        </div>
      </div>
      <aside class="workspace-chat-sources" id="chat-art-drawer" aria-label="会话线索与产出物">
        <div class="chat-float-head">
          <span class="chat-float-title"><el-icon><Box /></el-icon>线索与产出物</span>
          <button type="button" class="chat-float-close" id="chat-art-close"
                  title="收起线索与产出物" aria-label="收起线索与产出物" @click="toggleArt">
            <el-icon><Close /></el-icon>
          </button>
        </div>
        <h3>知识库引用</h3>
        <ul v-if="references.length" class="workspace-list">
          <li v-for="item in references" :key="item.path">
            <button type="button" class="workspace-pick" @click="emit('open-kb-doc', item.path)">{{ item.title }}</button>
          </li>
        </ul>
        <p v-else class="workspace-status">当前会话暂无知识库引用。</p>
        <h3>本会话产出物</h3>
        <ul v-if="sessionArtifacts.length" class="workspace-list">
          <li v-for="item in sessionArtifacts" :key="item.id">
            <button type="button" class="workspace-pick" @click="openArtifact(item.id)">{{ item.title }}</button>
          </li>
        </ul>
        <p v-else class="workspace-status">当前会话暂无产出物。</p>
        <details>
          <summary>所有问答产出物</summary>
          <ArtifactsPanel label="问答" kind="chat" :visible="true" id-suffix="chat" @open="openArtifact" />
        </details>
      </aside>
    </div>

    <div class="chat-float-mask" id="chat-float-mask" :class="{ hidden: !helpOpen }" @click="closeFloats" />

    <div class="chat-help" id="chat-help-pop" :class="{ hidden: !helpOpen }"
         role="dialog" aria-label="使用说明">
      <div class="chat-float-head">
        <span class="chat-float-title"><el-icon><QuestionFilled /></el-icon>使用说明</span>
        <button type="button" class="chat-float-close" id="chat-help-close"
                title="关闭使用说明" aria-label="关闭使用说明" @click="toggleHelp">
          <el-icon><Close /></el-icon>
        </button>
      </div>
      <!-- hidden 而不是 v-if：用例按 #pane-chat .info-note 取 <br> 数量 -->
      <div class="info-note">
        问答<b>只读仓库</b>：AI 用列目录 / 读文件 / 正则搜索自己找证据，引用代码会带 <code>文件路径:行号</code>。<br>
        支持<b>粘贴截图</b>（Ctrl/⌘+V）与<b>上传文件</b>：图片会发给模型看图，文本类文件（日志、代码、配置）会作为附件读入。<br>
        改动提案保存在会话的「产出物」中，人工采纳才会写工作区。<br>
        会话保存在 <code>chat_sessions/</code>，附件保存在 <code>attachments/</code>，随时可以回看。
      </div>
    </div>
  </section>
</template>
