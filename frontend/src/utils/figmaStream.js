function readString(text, start) {
  let end = start + 1
  for (; end < text.length; end++) {
    if (text[end] === '"') return { value: JSON.parse(text.slice(start, end + 1)), end: end + 1, closed: true }
    if (text[end] !== '\\') continue
    if (text[end + 1] === 'u') {
      if (!/^[\da-f]{4}$/i.test(text.slice(end + 2, end + 6))) break
      end += 5
    } else {
      if (end + 1 >= text.length) break
      end++
    }
  }
  return { value: JSON.parse(text.slice(start, end) + '"'), end, closed: false }
}

/** Streamed JSON is only a preview. The saved artifact supplies the final files. */
export function previewFigmaFiles(text) {
  const start = /"files"\s*:\s*\[/.exec(text)
  if (!start) return []
  const files = []
  const tokens = /[{}\]"]/g
  tokens.lastIndex = start.index + start[0].length
  let current = null
  let depth = 0
  let match
  try {
    while ((match = tokens.exec(text))) {
      const mark = match[0]
      if (mark === ']' && depth === 0) break
      if (mark === '{' && depth++ === 0) {
        current = { path: '', content: '' }
        files.push(current)
      } else if (mark === '}') {
        depth--
      } else if (mark === '"') {
        const key = readString(text, match.index)
        tokens.lastIndex = key.end
        if (!key.closed) break
        if (depth !== 1 || !['path', 'content'].includes(key.value)) continue
        const separator = /^\s*:\s*"/.exec(text.slice(key.end))
        if (!separator) continue
        const value = readString(text, key.end + separator[0].length - 1)
        current[key.value] = value.value
        tokens.lastIndex = value.end
        if (!value.closed) break
      }
    }
  } catch {
    // Incomplete or malformed model output can be replaced by the final artifact.
  }
  return files.filter((file) => file.path)
}
