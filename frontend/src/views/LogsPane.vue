<script setup>
// 日志页签（#pane-logs，2026-12-25）：事件追踪与报错记录。
//
// 版式与信息层级来自效果原型 ui-v16（日志 · 事件追踪）：顶部概览（报错优先）→
// 左筛选 / 中事件流 / 右详情。数据只认 `/api/logs` 读到的本机 logs/events.jsonl；
// 原型里的示例事件不在这里出现。页面常驻实时轮询（6s），可在右上角暂停。
//
// 交互约定：点事件行打开右侧详情（同链路时间线 / 上下文 / 原始详情 / 复制与忽略）；
// 未选中时详情栏收起、事件流占满（`.no-ix`）。
import { computed, onBeforeUnmount, onMounted } from 'vue'
import {
  useLogs, LOG_SOURCE_LABELS, LOG_MODULE_LABELS, LOG_LEVELS, LOG_RANGES,
} from '../composables/useLogs.js'

const {
  events, selectedId, level, source, range, query, trace, live, ignored, flashId,
  loading, loadError, clearArmed,
  visibleEvents, levelOptions, sourceOptions, codeTotals, dayGroups,
  selectedEvent, chainEvents, ctxEntries, summaryView,
  startPagePolling, stopPagePolling,
  hms, fullTime, weekday, relTime,
  selectEvent, closeInspector, onlyTrace, clearTrace, resetFilters,
  toggleIgnore, copyDetail, copyCode, exportLogs, requestClear, toggleLive,
} = useLogs()

onMounted(startPagePolling)
onBeforeUnmount(stopPagePolling)

const summary = computed(() => summaryView.value)
const levelShort = (lv) => (LOG_LEVELS[lv] || LOG_LEVELS.info).short

/** 错误分布小柱图：有数才给高度（18%~100%），0 走 .z 的 2px 底线 */
function barStyle(count) {
  if (!count || !summary.value) return {}
  const h = Math.round(18 + (82 * count) / summary.value.maxB)
  return { height: `${h}%` }
}

const countText = computed(() => {
  const shown = visibleEvents.value.length
  const all = events.value.length
  return shown === all ? `共 ${shown} 条` : `筛选 ${shown} / 共 ${all} 条`
})
</script>

<template>
  <section class="lg-pane" id="logs-pane" aria-label="日志">
    <header class="lg-head">
      <div>
        <p class="lg-overline">LOGS · EVENT TRACE · 本机记录</p>
        <h1>日志 <em>·</em> 事件追踪<span class="lg-sub">报错优先 · 每条事件都能顺藤摸到它的链路</span></h1>
      </div>
      <div class="lg-actions">
        <button type="button" class="lg-live" :class="{ off: !live }" id="lg-live-btn"
                title="实时记录：新事件自动落在最上面（每 6 秒拉一次）" @click="toggleLive">
          <i></i><span>{{ live ? '实时记录中' : '已暂停记录' }}</span>
        </button>
        <button type="button" class="lg-btn" id="lg-export-btn" @click="exportLogs">导出 JSONL</button>
        <button type="button" class="lg-btn" :class="{ primary: clearArmed }" id="lg-clear-btn"
                @click="requestClear">{{ clearArmed ? '再点一次确认清空' : '清空…' }}</button>
      </div>
    </header>

    <div v-if="loadError" class="lg-error" id="lg-error" role="status">
      读取事件日志失败：{{ loadError }}（稍后自动重试）
    </div>

    <section class="lg-summary" aria-label="错误概览">
      <template v-if="summary">
        <div class="lg-tile" :class="{ danger: summary.err24 > 0 }">
          <span class="k">近 24 小时错误</span>
          <span class="v">{{ summary.err24 }} <small>条</small></span>
          <span class="note" :class="{ up: summary.diff > 0 }">{{ summary.diffText }}</span>
        </div>
        <div class="lg-tile">
          <span class="k">近 24 小时警告</span>
          <span class="v">{{ summary.warn24 }} <small>条</small></span>
          <span class="note">占近 24 小时事件 {{ summary.warnPct }}%（{{ summary.warn24 }} / {{ summary.in24 }}）</span>
        </div>
        <div class="lg-tile">
          <span class="k">事件总数</span>
          <span class="v">{{ summary.total }} <small>条</small></span>
          <span class="note">{{ summary.ignoredCount ? `已忽略 ${summary.ignoredCount} 条 · ` : '' }}全部时间</span>
        </div>
        <div class="lg-tile">
          <span class="k">最常报错事件码</span>
          <span class="v sm"><template v-if="summary.topN">{{ summary.topCode }} <span class="nw">× {{ summary.topN }}</span></template><template v-else>—</template></span>
          <span class="note">错误事件里出现最多</span>
        </div>
        <div class="lg-pulse">
          <div class="pt">
            <span class="k">近 24 小时错误分布</span>
            <small>每小时 · 峰值 {{ summary.maxB }} 条</small>
          </div>
          <div class="lg-pulse-bars">
            <i v-for="(c, i) in summary.buckets" :key="i" :class="{ z: !c }" :style="barStyle(c)"></i>
          </div>
          <div class="lg-pulse-axis"><span>-24h</span><span>-12h</span><span>现在</span></div>
        </div>
      </template>
      <div v-else class="lg-summary-empty">{{ loading ? '正在读取事件日志…' : '暂无概览数据' }}</div>
    </section>

    <div class="lg-workspace" :class="{ 'no-ix': !selectedEvent }">
      <aside class="lg-rail" aria-label="筛选">
        <div>
          <h4>级别</h4>
          <div>
            <button v-for="opt in levelOptions" :key="opt.key" type="button"
                    class="lg-opt" :class="{ on: level === opt.key }" :data-lv="opt.key"
                    @click="level = opt.key">
              <span class="dot" :class="opt.key"></span>{{ opt.label }}
              <span class="n">{{ opt.count }}</span>
            </button>
          </div>
        </div>
        <div>
          <h4>来源</h4>
          <div>
            <button v-for="opt in sourceOptions" :key="opt.key" type="button"
                    class="lg-opt" :class="{ on: source === opt.key }" :data-src="opt.key"
                    @click="source = opt.key">
              {{ opt.label }}<span class="n">{{ opt.count }}</span>
            </button>
          </div>
        </div>
        <div>
          <h4>时间</h4>
          <div class="lg-seg">
            <button v-for="r in LOG_RANGES" :key="r.key" type="button" :data-range="r.key"
                    :class="{ on: range === r.key }" @click="range = r.key">{{ r.label }}</button>
          </div>
        </div>
        <div>
          <h4>关键词</h4>
          <input id="lg-search" v-model="query" type="search"
                 placeholder="标题 / 事件码 / 链路 id" autocomplete="off" />
        </div>
        <div class="lg-rail-foot">
          <div v-if="trace" class="lg-trace-chip" id="lg-trace-chip">
            链路 {{ trace }}
            <button type="button" title="退出链路筛选" @click="clearTrace">×</button>
          </div>
          <button type="button" class="lg-ghost" id="lg-reset-btn" @click="resetFilters">清空筛选</button>
          <p class="lg-hint">
            只读本机 <code>logs/events.jsonl</code>；报错事件由服务端异常捕获与前端
            <code>window.onerror</code> 写入，不出这台电脑。
          </p>
        </div>
      </aside>

      <section class="lg-stream-wrap" aria-label="事件流">
        <div class="lg-stream-head">
          <strong>事件流</strong>
          <span class="cnt">{{ countText }}</span>
          <div class="right">
            <span><b>新 → 旧</b></span>
            <span id="lg-live-hint">{{ live ? '实时 · 每 6 秒拉新' : '已暂停' }}</span>
          </div>
        </div>
        <div class="lg-stream" id="lg-stream">
          <template v-if="visibleEvents.length">
            <template v-for="g in dayGroups" :key="g.key">
              <div class="lg-day-sep"><em>{{ g.label }}</em><i></i><em>{{ g.items.length }} 条</em></div>
              <button v-for="ev in g.items" :key="ev.id" type="button" class="lg-ev"
                      :class="[`lv-${ev.level}`, { sel: selectedId === ev.id, ignored: ignored.has(ev.id), flash: flashId === ev.id }]"
                      :data-id="ev.id" @click="selectEvent(ev)">
                <span class="lg-ev-time">{{ hms(ev.ts) }}</span>
                <span class="lg-lv-chip" :class="ev.level">{{ levelShort(ev.level) }}</span>
                <span class="lg-ev-body">
                  <span class="lg-ev-title">{{ ev.title }}</span>
                  <span class="lg-ev-meta">
                    <code>{{ ev.code }}</code>
                    <span>{{ LOG_SOURCE_LABELS[ev.source] || ev.source }}</span>
                    <template v-if="ev.module">
                      <span class="sep">·</span><span>{{ LOG_MODULE_LABELS[ev.module] || ev.module }}</span>
                    </template>
                    <template v-if="ev.trace">
                      <span class="sep">·</span><span class="lg-ev-trace">{{ ev.trace }}</span>
                    </template>
                  </span>
                </span>
                <span class="lg-ev-right">
                  <span v-if="(codeTotals[ev.code] || 0) > 1" class="lg-ev-res">同码 ×{{ codeTotals[ev.code] }}</span>
                  <span v-if="ignored.has(ev.id)" class="lg-ev-res">已忽略</span>
                  <svg viewBox="0 0 24 24"><path d="M9 6l6 6-6 6" /></svg>
                </span>
              </button>
            </template>
          </template>
          <div v-else class="lg-stream-empty">
            {{ loading ? '正在读取事件日志…'
              : (events.length ? '当前筛选下没有事件。可放宽时间范围，或点左下角「清空筛选」。'
                : '还没有任何事件。运行一次任务、或让服务端捕获到异常后，会在这里出现。') }}
          </div>
        </div>
      </section>

      <aside v-if="selectedEvent" class="lg-inspector" id="lg-inspector" aria-label="事件详情">
        <div class="lg-ix-top">
          <code>{{ selectedEvent.code }}</code>
          <span class="src">
            {{ LOG_SOURCE_LABELS[selectedEvent.source] || selectedEvent.source
            }}{{ selectedEvent.module ? ' · ' + (LOG_MODULE_LABELS[selectedEvent.module] || selectedEvent.module) : '' }}
          </span>
          <button type="button" class="close" title="关闭详情" @click="closeInspector">×</button>
        </div>
        <div class="lg-ix-scroll">
          <h2>{{ selectedEvent.title }}</h2>
          <div class="lg-ix-when">
            {{ fullTime(selectedEvent.ts) }} · {{ weekday(selectedEvent.ts) }} · {{ relTime(selectedEvent.ts) }}
            <template v-if="selectedEvent.trace">
              · 链路 <button type="button" class="lg-trace-link"
                          @click="onlyTrace(selectedEvent.trace)">{{ selectedEvent.trace }}</button>
            </template>
          </div>
          <div v-if="selectedEvent.hint" class="lg-ix-tip">{{ selectedEvent.hint }}</div>
          <div v-if="chainEvents.length > 1" class="lg-ix-sec">
            <h3>同链路事件 <small>{{ chainEvents.length }} 条 · 由早到晚</small></h3>
            <ul class="lg-chain">
              <li v-for="c in chainEvents" :key="c.id" :class="[`lv-${c.level}`, { cur: c.id === selectedEvent.id }]">
                <span class="cs-dot"></span>
                <button type="button" class="cs-body" @click="selectEvent(c)">
                  <time>{{ hms(c.ts) }}</time>
                  <span class="cs-t">{{ c.title }}</span>
                  <span v-if="c.id === selectedEvent.id" class="cs-flag">本条</span>
                </button>
              </li>
            </ul>
          </div>
          <div class="lg-ix-sec">
            <h3>上下文 <small>{{ ctxEntries.length }} 项</small></h3>
            <dl v-if="ctxEntries.length" class="lg-ctx">
              <template v-for="pair in ctxEntries" :key="pair[0]">
                <dt>{{ pair[0] }}</dt><dd>{{ pair[1] }}</dd>
              </template>
            </dl>
            <p v-else class="lg-dim">（这条事件没有结构化上下文）</p>
          </div>
          <div class="lg-ix-sec">
            <h3>原始详情 <small>只读</small></h3>
            <pre class="lg-raw">{{ selectedEvent.detail || '（这条事件没有落原始详情，只保存了结构化上下文。）' }}</pre>
          </div>
        </div>
        <div class="lg-ix-actions">
          <button type="button" class="lg-btn primary" id="lg-copy-detail" @click="copyDetail(selectedEvent)">复制详情</button>
          <button type="button" class="lg-btn" @click="copyCode(selectedEvent.code)">复制事件码</button>
          <button v-if="selectedEvent.trace" type="button" class="lg-btn" @click="onlyTrace(selectedEvent.trace)">只看该链路</button>
          <button type="button" class="lg-btn" @click="toggleIgnore(selectedEvent.id)">
            {{ ignored.has(selectedEvent.id) ? '取消忽略' : '忽略此条' }}
          </button>
        </div>
      </aside>
    </div>
  </section>
</template>