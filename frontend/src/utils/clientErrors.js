// 前端报错上报：window.onerror / unhandledrejection / Vue 运行时错误 → POST /api/logs/client。
//
// 为什么：界面上的报错原先只在浏览器控制台里，用户看不到、重启就没了；「日志」模块
// 要把前端报错和服务端事件放进同一条时间线，才能回答「这个错是前端还是后端」。
//
// 约定：
//   - 只报真正的运行时错误；资源加载失败（无 message）不报，免得噪音
//   - 同一条消息 4 秒内只报一次（循环报错时不刷屏）
//   - 上报失败静默 —— 观测代码绝不能反过来影响界面
//   - 不主动“造”错误：只有真实抛出的异常才会上报
export function installClientErrorCapture(app) {
  const seen = new Map()

  function currentModule() {
    try {
      return new URLSearchParams(location.search).get('module') || ''
    } catch (e) {
      return ''
    }
  }

  function report(payload) {
    try {
      const key = `${payload.code}|${payload.title}`
      const now = Date.now()
      if (seen.has(key) && now - seen.get(key) < 4000) return
      seen.set(key, now)
      if (seen.size > 60) seen.clear()
      fetch('/api/logs/client', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
        keepalive: true,
      }).catch(() => {})
    } catch (e) {
      /* 上报本身绝不能影响界面 */
    }
  }

  window.addEventListener('error', (event) => {
    const err = event && event.error
    const msg = String((event && event.message) || (err && err.message) || '').trim()
    if (!msg) return
    report({
      level: 'error',
      code: 'UI_EXCEPTION',
      title: msg.slice(0, 300),
      module: currentModule(),
      ctx: {
        '页面': location.pathname + location.search,
        '文件': String((event && event.filename) || '').split(/[\\/]/).slice(-2).join('/'),
        '行': (event && event.lineno) || 0,
        '列': (event && event.colno) || 0,
      },
      detail: err && err.stack ? String(err.stack) : '',
    })
  })

  window.addEventListener('unhandledrejection', (event) => {
    const reason = event && event.reason
    const msg = String((reason && (reason.message || reason)) || '').trim() || '未处理的 Promise 拒绝'
    report({
      level: 'error',
      code: 'UI_REJECTION',
      title: msg.slice(0, 300),
      module: currentModule(),
      ctx: {
        '页面': location.pathname + location.search,
        '类型': (reason && reason.name) || typeof reason,
      },
      detail: reason && reason.stack ? String(reason.stack) : '',
    })
  })

  if (app && app.config) {
    app.config.errorHandler = (err, _instance, info) => {
      const msg = (err && err.message) || String(err || '')
      report({
        level: 'error',
        code: 'UI_VUE_ERROR',
        title: (msg || 'Vue 运行时错误').slice(0, 300),
        module: currentModule(),
        ctx: { '页面': location.pathname + location.search, '位置': String(info || '') },
        detail: err && err.stack ? String(err.stack) : '',
      })
      // Vue 默认会 console.error；设了自定义 errorHandler 后自己补上，别让控制台变安静
      console.error(err)
    }
  }
}