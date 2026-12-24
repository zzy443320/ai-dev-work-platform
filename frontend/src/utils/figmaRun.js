// Figma 转代码 · 运行现场的纯函数层（2026-12-24 观感改版，参考原型「双生翻译」）
//
// 三件事：
//   1. 代码行高亮 —— 只做「看得出来的语法着色」，不引第三方高亮库；
//      入参先整体 escape，输出里的标签都是这里拼的，才敢交给 v-html。
//   2. 从 Figma 属性面板文本里认出「设计令牌」（颜色 / px 数值）。
//   3. 把令牌对到生成代码里第一次出现的位置 —— 映射不上就如实显示未映射，
//      不编「已映射」。

const CACHE = new Map()

const KEYWORDS = new Set([
  'import', 'export', 'from', 'default', 'function', 'const', 'let', 'var', 'return',
  'if', 'else', 'for', 'while', 'do', 'await', 'async', 'new', 'class', 'extends',
  'interface', 'type', 'enum', 'as', 'of', 'in', 'true', 'false', 'null', 'undefined',
  'this', 'super', 'switch', 'case', 'break', 'continue', 'try', 'catch', 'finally',
  'throw', 'typeof', 'instanceof', 'void', 'public', 'private', 'protected', 'readonly',
  'static', 'implements', 'declare', 'yield', 'delete', 'satisfies',
])

export function languageOf(path = '') {
  const p = String(path).toLowerCase()
  if (/\.(tsx?|jsx?|mjs|cjs)$/.test(p)) return 'js'
  if (/\.vue$/.test(p)) return 'js'
  if (/\.(css|scss|less)$/.test(p)) return 'css'
  if (/\.html?$/.test(p)) return 'html'
  if (/\.json$/.test(p)) return 'json'
  return 'text'
}

function escapeHtml(text) {
  return text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}

// 注释 | 字符串 | HTML/JSX 标签名 | 数字 | 标识符。按这个顺序在 escape 过的行上扫。
const CODE_RE = /(\/\/.*$|\/\*.*?\*\/)|("(?:[^"\\]|\\.)*"?|'(?:[^'\\]|\\.)*'?|`(?:[^`\\]|\\.)*`?)|(&lt;\/?)([A-Za-z][\w.:-]*)|(\b\d+(?:\.\d+)?\b)|([A-Za-z_$][\w$]*)/g

function colorize(escaped) {
  return escaped.replace(CODE_RE, (match, comment, str, tagOpen, tagName, num, ident, offset, whole) => {
    if (comment) return `<span class="hl-c">${comment}</span>`
    if (str) return `<span class="hl-s">${str}</span>`
    if (tagName) return `${tagOpen}<span class="hl-t">${tagName}</span>`
    if (num) return `<span class="hl-num">${num}</span>`
    if (ident) {
      if (KEYWORDS.has(ident)) return `<span class="hl-k">${ident}</span>`
      let i = offset + ident.length
      while (whole[i] === ' ') i++
      if (whole[i] === '(') return `<span class="hl-f">${ident}</span>`
      return ident
    }
    return match
  })
}

/** 单行 → 可直接 v-html 的 HTML（已 escape）。空行给一个空格保住行高。 */
export function highlightLine(text, lang = 'js') {
  const line = String(text ?? '')
  if (!line.trim()) return ' '
  const key = `${lang}\u0000${line}`
  const hit = CACHE.get(key)
  if (hit !== undefined) return hit
  const html = lang === 'text' ? escapeHtml(line) : colorize(escapeHtml(line))
  if (CACHE.size > 6000) CACHE.clear()
  CACHE.set(key, html)
  return html
}

// ---------------------------------------------------------------------------
// 设计令牌：从 inspection 事件的 panel 文本里认颜色与 px 数值。
// panel 是 Figma 右侧属性栏逐行收来的文本（如 "16px"、"#334455"、"2970FF"），
// 没有结构化字段，所以这里只认「看得准」的两类，其余一律不猜。
// ---------------------------------------------------------------------------

const BARE_HEX = /^\s*#?([0-9a-fA-F]{6})\s*$/
const INLINE_HEX = /#[0-9a-fA-F]{6}\b/g
const INLINE_PX = /\b(\d+(?:\.\d+)?)px\b/g

function addToken(map, kind, raw) {
  const norm = kind === 'color' ? raw.toUpperCase() : raw
  const key = `${kind}:${norm}`
  if (map.has(key)) return
  map.set(key, {
    key,
    kind,
    raw: norm,
    label: norm,
    swatch: kind === 'color' && /^#[0-9a-fA-F]{6}$/.test(norm) ? norm : null,
  })
}

const BARE_NUM = /^\s*(\d+(?:\.\d+)?)\s*$/
const UNIT_LABEL = /(radius|corner|spacing|padding|gap|margin|font|size|width|height|圆角|间距|内边距|字号|宽|高)/i

/** inspections: [{ label, panel: string[] }] → 去重后的令牌（颜色在前，数值在后，最多 6 个） */
export function extractTokens(inspections = []) {
  const colors = new Map()
  const numbers = new Map()
  for (const item of inspections || []) {
    let prev = ''
    for (const line of item.panel || []) {
      const text = String(line ?? '')
      const bare = BARE_HEX.exec(text)
      if (bare) addToken(colors, 'color', `#${bare[1].toUpperCase()}`)
      for (const m of text.match(INLINE_HEX) || []) addToken(colors, 'color', m.toUpperCase())
      for (const m of text.match(INLINE_PX) || []) addToken(numbers, 'number', m)
      // Figma 右栏的圆角 / 间距类数值常常不带单位：靠上一行的标签认它
      const num = BARE_NUM.exec(text)
      if (num && UNIT_LABEL.test(prev)) addToken(numbers, 'number', `${num[1]}px`)
      prev = text
    }
  }
  return [...colors.values(), ...numbers.values()].slice(0, 6)
}

function escapeRegExp(text) {
  return text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

function snippet(line, index, length) {
  const start = Math.max(0, index - 14)
  const end = Math.min(line.length, index + length + 26)
  const text = line.slice(start, end).trim()
  return (start > 0 ? '…' : '') + text + (end < line.length ? '…' : '')
}

const STYLE_PROP = 'gap|padding[\\w-]*|margin[\\w-]*|radius|borderRadius|border-radius'
  + '|fontSize|font-size|height|width|size|spacing|itemSpacing|top|left|right|bottom'

function findInLine(line, raw, kind) {
  if (kind === 'color') {
    const hex = raw.replace('#', '')
    const m = new RegExp(`(?<![0-9a-fA-F])#?${escapeRegExp(hex)}(?![0-9a-fA-F])`, 'i').exec(line)
    return m ? snippet(line, m.index, m[0].length) : ''
  }
  const value = raw.replace(/\s*px$/, '')
  // 先认带单位的（12px），再认「样式属性: 12」这种无单位的写法；
  // 单独一个 12 不算数 ——「全部 12」里的 12 不是设计令牌。
  let m = new RegExp(`(?<![\\w.])${escapeRegExp(value)}px\\b`).exec(line)
  if (!m) {
    m = new RegExp(`(?:${STYLE_PROP})\\s*[:=]\\s*${escapeRegExp(value)}(?![\\w.])`, 'i').exec(line)
  }
  if (!m) return ''
  const at = m[0].toLowerCase().lastIndexOf(value.toLowerCase())
  return snippet(line, m.index + Math.max(0, at), value.length)
}

/** 令牌 → 生成代码里第一次出现的位置；找不到就是 mapped: null */
export function mapTokens(tokens, files) {
  return (tokens || []).map((token) => {
    for (const file of files || []) {
      const lines = String(file.content || '').split('\n')
      for (let i = 0; i < lines.length; i++) {
        const code = findInLine(lines[i], token.raw, token.kind)
        if (code) return { ...token, mapped: { path: file.path, line: i + 1, code } }
      }
    }
    return { ...token, mapped: null }
  })
}