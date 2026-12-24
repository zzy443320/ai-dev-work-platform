// 问答页签的「会话历史侧栏 + 两个浮层入口」的开合状态 —— 模块级单例。
//
// 为什么不放组件里：ChatPane 是 el-tab-pane 的子组件，切走再切回来会**重新挂载**，
// 局部 ref 会被重置成默认值（用户刚收起的侧栏又弹开）。共享状态按项目惯例放模块级
// 单例（见 useConfigDrawer / useLayout），需要的话用 localStorage 记忆。
//
import { ref, watch } from 'vue'

const KEY = 'chat-rails'
const saved = (() => {
  try {
    return typeof localStorage !== 'undefined' ? JSON.parse(localStorage.getItem(KEY) || '{}') : {}
  } catch {
    return {}
  }
})()

const historyCollapsed = ref(saved.history === true)
const artOpen = ref(saved.art === true)
/** 使用说明浮窗。「打开看看」是一次性动作，关掉就该忘掉，所以**不持久化**。 */
const helpOpen = ref(false)

watch([historyCollapsed, artOpen], ([h, a]) => {
  try {
    localStorage.setItem(KEY, JSON.stringify({ history: h, art: a }))
  } catch {
    /* 隐私模式存不进去就算了，不影响功能 */
  }
})

export function useChatRails() {
  return {
    historyCollapsed,
    artOpen,
    helpOpen,
    toggleHistory: () => { historyCollapsed.value = !historyCollapsed.value },
    toggleArt: () => { artOpen.value = !artOpen.value },
    toggleHelp: () => { helpOpen.value = !helpOpen.value },
    /** 点遮罩 / Esc：两个浮层一起收 */
    closeFloats: () => { artOpen.value = false; helpOpen.value = false },
  }
}
