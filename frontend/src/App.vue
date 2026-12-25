<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Clock, Moon, Setting, Sunny } from '@element-plus/icons-vue'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import PulseHome from './components/PulseHome.vue'
import RunStats from './components/RunStats.vue'
import ChatPane from './views/ChatPane.vue'
import DefectPane from './views/DefectPane.vue'
import TeamPane from './views/TeamPane.vue'
import ReqPane from './views/ReqPane.vue'
import ReqdevPane from './views/ReqdevPane.vue'
import ApiDebugPane from './views/ApiDebugPane.vue'
import CodeTestPane from './views/CodeTestPane.vue'
import SelfTestPane from './views/SelfTestPane.vue'
import UiwalkPane from './views/UiwalkPane.vue'
import ResourcesPane from './views/ResourcesPane.vue'
import ExtensionsPane from './views/ExtensionsPane.vue'
import ConfigPane from './views/ConfigPane.vue'
import LogsPane from './views/LogsPane.vue'
import SettingsPanel from './views/SettingsPanel.vue'
import ArtifactsPanel from './components/ArtifactsPanel.vue'
import ArtifactModal from './components/ArtifactModal.vue'
import ProposalModal from './components/ProposalModal.vue'
import KbModal from './components/KbModal.vue'
import RunModal from './components/RunModal.vue'
import AiModal from './components/AiModal.vue'
import ChangelogModal from './components/ChangelogModal.vue'
import CommandPalette from './components/CommandPalette.vue'
import { ARTIFACT_TAB_LABEL, DEFAULT_TAB, FILL_TABS, ICON_PATHS, TABS } from './components/tabs.js'
import { useTheme } from './composables/useTheme.js'
import { useConfigDrawer } from './composables/useConfigDrawer.js'
import { useModuleParams } from './composables/useModuleParams.js'
import { useRunStatus } from './composables/useRunStatus.js'
import { useHealth } from './composables/useHealth.js'
import { useRunLease } from './composables/useRunLease.js'
import { useArtifacts } from './composables/useArtifacts.js'
import { useDefect } from './composables/useDefect.js'
import { useTeam } from './composables/useTeam.js'
import { useSettings } from './composables/useSettings.js'
import { useProposalModal } from './composables/useProposalModal.js'
import { useKbModal } from './composables/useKbModal.js'
import { useRunModal } from './composables/useRunModal.js'
import { useChangelog } from './composables/useChangelog.js'
import { usePalette } from './composables/usePalette.js'
import { useHotkeys } from './composables/useHotkeys.js'
import { useLogs } from './composables/useLogs.js'

const tabsByName = Object.fromEntries(TABS.map((tab) => [tab.name, tab]))
const navGroups = [
  { label: '总览', tabs: ['stats', 'chat'] },
  { label: '交付', tabs: ['defect', 'req', 'team'] },
  { label: '工具箱', tabs: ['reqdev', 'apidebug', 'codetest', 'selftest', 'uiwalk', 'resources'] },
  { label: '系统', tabs: ['extensions', 'config', 'logs'] },
]

function readPage() {
  const query = new URLSearchParams(location.search)
  const name = query.get('module')
  if (Object.hasOwn(tabsByName, name)) return name
  return query.get('view') === 'classic' ? DEFAULT_TAB : 'home'
}

const page = ref(readPage())
const activeTab = ref(page.value === 'home' ? DEFAULT_TAB : page.value)
const home = computed(() => page.value === 'home')
const { theme, toggle: toggleTheme, setStyle } = useTheme()
const { open: configOpen, toggle: toggleConfigDrawer } = useConfigDrawer()
const { anyOpenFor, closeFor: closeParamsFor } = useModuleParams()
const { text: runStatusText, kind: runStatusKind } = useRunStatus()
const { health, healthError, loadHealth } = useHealth()
const { run: leaseRun, busy: leaseBusy, shortLine: leaseShortLine, startLeasePoll, stopLeasePoll } = useRunLease()
const { openArtifact, loadArtifacts } = useArtifacts()
const { ensure, loadProposals, running: defectRunning } = useDefect()
const { running: teamRunning } = useTeam()
const { loadSettings } = useSettings()
const { openProposal } = useProposalModal()
const { openCard, openPattern, openDoc } = useKbModal()
const { openRunModal } = useRunModal()
const { hasUnread, init: initChangelog, open: openChangelog } = useChangelog()
const { open: paletteOpen, hide: hidePalette, show: showPalette } = usePalette()
const { attach: attachHotkeys, detach: detachHotkeys } = useHotkeys({ activeTab: page })
// 顶栏日志角标：近 24 小时未忽略的错误数（和日志页共享同一份概览，15s 轻量轮询）
const { openErrors: logOpenErrors, startBadgePolling, stopBadgePolling } = useLogs()

const aiModalVisible = ref(false)
const artifactLabel = computed(() => ARTIFACT_TAB_LABEL[activeTab.value] || '')
const paneFill = computed(() => FILL_TABS.includes(activeTab.value))
const paramsOpen = computed(() => anyOpenFor(activeTab.value))
const statusClass = computed(() => {
  if (healthError.value) return 'error'
  if (leaseBusy.value || defectRunning.value || teamRunning.value) return 'running'
  return runStatusKind.value
})
const statusText = computed(() => {
  if (healthError.value) return '连接失败'
  if (leaseBusy.value) return leaseShortLine.value
  if (teamRunning.value) return '长任务作业运行中'
  return runStatusText.value || '就绪'
})
const logBadge = computed(() => (logOpenErrors.value > 99 ? '99+' : String(logOpenErrors.value)))
const healthText = computed(() => {
  if (healthError.value) return healthError.value
  if (!health.value) return '正在连接'
  const { ai_mode, repo_exists } = health.value
  return 'AI: ' + (ai_mode || '未知') + ' · 仓库: ' + (repo_exists ? '已配置' : '未配置')
})
const kbdHint = /Mac|iPhone|iPad|iPod/.test(navigator.userAgentData?.platform || navigator.platform)
  ? '⌘K' : 'Ctrl+K'

function selectPage(name, updateHistory = true) {
  if (name !== 'home' && !Object.hasOwn(tabsByName, name)) return
  if (page.value === name) return
  configOpen.value = false
  page.value = name
  if (name !== 'home') activeTab.value = name
  if (updateHistory) {
    const url = new URL(location.href)
    url.searchParams.delete('view')
    if (name === 'home') url.searchParams.delete('module')
    else url.searchParams.set('module', name)
    history.pushState(null, '', url)
  }
  window.scrollTo(0, 0)
}

function onPopState() { selectPage(readPage(), false) }
function expandRunLog(payload) { openRunModal(payload?.title || '运行结果', payload?.html || '') }
function openKbCard(card) { openCard(card?.category, card?.id) }
function onEscape(event) {
  if (event.key !== 'Escape' || event.defaultPrevented) return
  if (paletteOpen.value) hidePalette()
  else if (configOpen.value) configOpen.value = false
  else if (!home.value && paramsOpen.value) closeParamsFor(activeTab.value)
}

watch(page, (name) => {
  if (name === 'home') loadProposals()
  if (name === 'defect') ensure()
  if (ARTIFACT_TAB_LABEL[name]) loadArtifacts(name)
}, { immediate: true })

// 兼容命令面板和已有的工作台快捷键。
window.switchTab = selectPage
window.toggleTheme = toggleTheme
window.setThemeStyle = setStyle
window.openAiModal = () => { aiModalVisible.value = true }

onMounted(() => {
  loadHealth()
  loadSettings()
  initChangelog()
  startLeasePoll()
  startBadgePolling()
  window.addEventListener('keydown', onEscape)
  window.addEventListener('popstate', onPopState)
  attachHotkeys()
})
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onEscape)
  window.removeEventListener('popstate', onPopState)
  detachHotkeys()
  stopLeasePoll()
  stopBadgePolling()
})
</script>

<template>
  <el-config-provider :locale="zhCn">
    <div class="pulse-app" :class="{ 'pulse-has-chat': page === 'chat' }">
      <header class="pulse-topbar">
        <button type="button" class="pulse-brand" aria-label="工作台首页" @click="selectPage('home')">
          <span class="pulse-mark" aria-hidden="true">◉</span>
          <span><strong>PULSE<span>.</span></strong><small>AI 研发驾驶舱</small></span>
        </button>
        <span class="pulse-breadcrumb">研发空间 <i>/</i> {{ home ? '工作台' : tabsByName[page]?.label }}</span>
        <div class="pulse-tools">
          <span class="pulse-health" id="health" :title="healthText">{{ healthText }}</span>
          <button type="button" class="omni" id="btn-palette" aria-label="搜索模块、动作、工单"
                  @click="showPalette()">
            <span class="omni-ph">搜索模块、动作、工单…</span>
            <kbd class="kbd" id="kbd-palette">{{ kbdHint }}</kbd>
          </button>
          <el-tag id="status" class="status-tag" :type="statusClass === 'error' ? 'danger' : statusClass === 'running' ? 'warning' : 'info'"
                  effect="plain" :class="{ 'is-pulsing': statusClass === 'running' }">{{ statusText }}</el-tag>
          <el-button id="logs-btn" class="icon-btn" text circle
                     :aria-label="logOpenErrors ? `日志：${logOpenErrors} 条近 24 小时错误` : '日志'"
                     :title="logOpenErrors ? `日志：${logOpenErrors} 条近 24 小时错误` : '日志：事件追踪'"
                     @click="selectPage('logs')">
            <el-icon class="log-ico"><svg viewBox="0 0 24 24" aria-hidden="true" v-html="ICON_PATHS.logs" /></el-icon>
            <span class="log-dot" id="logs-dot" aria-hidden="true" :class="{ hidden: !logOpenErrors }">{{ logBadge }}</span>
          </el-button>
          <el-button id="sidebar-toggle" class="icon-btn" text circle
                     :aria-label="configOpen ? '关闭配置抽屉' : '打开配置抽屉'"
                     :aria-expanded="configOpen" @click="toggleConfigDrawer"><el-icon><Setting /></el-icon></el-button>
          <el-button id="changelog-btn" class="icon-btn" text circle aria-label="更新日志" @click="openChangelog">
            <el-icon><Clock /></el-icon>
            <span class="ch-dot" id="changelog-dot" aria-hidden="true" :class="{ hidden: !hasUnread }" />
          </el-button>
          <el-button id="theme-toggle" class="icon-btn" text circle :aria-label="theme === 'dark' ? '切换到浅色' : '切换到深色'"
                     @click="toggleTheme"><el-icon><Moon v-if="theme === 'dark'" /><Sunny v-else /></el-icon></el-button>
        </div>
      </header>

      <div class="pulse-mobile">
        <label>模块
          <select :value="page" aria-label="切换工作台模块" @change="selectPage($event.target.value)">
            <option value="home">工作台首页</option>
            <option v-for="tab in TABS" :key="tab.name" :value="tab.name">{{ tab.label }}</option>
          </select>
        </label>
      </div>

      <div class="pulse-body">
        <nav class="pulse-nav" aria-label="工作台模块">
          <button type="button" class="pulse-nav-item" :aria-current="home ? 'page' : undefined" @click="selectPage('home')">
            <span class="pulse-nav-glyph" aria-hidden="true">✦</span>工作台首页
          </button>
          <div v-for="group in navGroups" :key="group.label" class="pulse-nav-group">
            <p>{{ group.label }}</p>
            <button v-for="name in group.tabs" :key="name" type="button" class="pulse-nav-item"
                    :aria-current="page === name ? 'page' : undefined" @click="selectPage(name)">
              <svg viewBox="0 0 24 24" aria-hidden="true" v-html="ICON_PATHS[tabsByName[name].icon]" />
              {{ tabsByName[name].label }}
              <span v-if="name === 'logs' && logOpenErrors" class="lg-nav-badge"
                    :title="`近 24 小时 ${logOpenErrors} 条错误`">{{ logBadge }}</span>
            </button>
          </div>
        </nav>

        <div class="layout layout-single pulse-main" :class="{ 'config-open': configOpen }">
          <main class="col-main" :class="{ 'pane-fill': !home && paneFill, 'params-open': !home && paramsOpen }">
            <PulseHome v-if="home" :running="statusClass === 'running'" :run="leaseRun" :status="statusText"
                       @navigate="selectPage" @open-proposal="openProposal" />
            <template v-else>
              <el-tabs id="tabs" v-model="activeTab">
                <el-tab-pane v-for="tab in TABS" :id="'pane-' + tab.name" :key="tab.name" :name="tab.name"
                             :label="tab.label" lazy class="tabpane" :class="{ active: activeTab === tab.name }">
                  <RunStats v-if="tab.name === 'stats'" />
                  <ChatPane v-else-if="tab.name === 'chat'" @open-artifact="openArtifact" @open-kb-doc="openDoc" />
                  <DefectPane v-else-if="tab.name === 'defect'" @open-proposal="openProposal" @open-kb-card="openKbCard"
                              @open-kb-pattern="openPattern" @expand-log="expandRunLog" />
                  <TeamPane v-else-if="tab.name === 'team'" @open-artifact="openArtifact" />
                  <ReqPane v-else-if="tab.name === 'req'" />
                  <ReqdevPane v-else-if="tab.name === 'reqdev'" />
                  <ApiDebugPane v-else-if="tab.name === 'apidebug'" />
                  <CodeTestPane v-else-if="tab.name === 'codetest'" />
                  <SelfTestPane v-else-if="tab.name === 'selftest'" />
                  <UiwalkPane v-else-if="tab.name === 'uiwalk'" />
                  <ResourcesPane v-else-if="tab.name === 'resources'" />
                  <ExtensionsPane v-else-if="tab.name === 'extensions'" />
                  <ConfigPane v-else-if="tab.name === 'config'" />
                  <LogsPane v-else-if="tab.name === 'logs'" />
                </el-tab-pane>
              </el-tabs>
              <ArtifactsPanel :label="artifactLabel" :kind="activeTab" :visible="!!artifactLabel && activeTab !== 'chat'" @open="openArtifact" />
            </template>
          </main>
          <SettingsPanel />
        </div>
      </div>
    </div>

    <div class="config-mask" id="config-mask" v-show="configOpen" @click="configOpen = false" />
    <ArtifactModal />
    <ProposalModal />
    <KbModal />
    <RunModal />
    <AiModal :visible="aiModalVisible" @close="aiModalVisible = false" />
    <ChangelogModal />
    <CommandPalette />
  </el-config-provider>
</template>
