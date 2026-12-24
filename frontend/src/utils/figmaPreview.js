export async function previewDocument({ js, css }, token) {
  const literal = value => JSON.stringify(value).replaceAll('<', '\\u003c')
  const script = `
    const report = error => parent.postMessage({ preview: ${literal(token)}, error }, '*');
    addEventListener('error', event => report(String(event.message || '页面运行失败')));
    addEventListener('unhandledrejection', event => report(String(event.reason || '页面运行失败')));
    const styles = document.createElement('style');
    styles.textContent = ${literal(css)};
    document.head.append(styles);
    ${js}
  `.replace(/<\/script/gi, '<\\/script')
  const hash = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(script))
  const allowed = btoa(String.fromCharCode(...new Uint8Array(hash)))
  const policy = `default-src 'none'; script-src 'sha256-${allowed}'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; base-uri 'none'; form-action 'none'`
  return `<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="${policy}"><body><div id="app"></div><script>${script}</script></body></html>`
}
