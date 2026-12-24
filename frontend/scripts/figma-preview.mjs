import { build } from 'esbuild'
import { compileScript, compileStyle, compileTemplate, parse } from '@vue/compiler-sfc'
import { readFileSync } from 'node:fs'
import { posix } from 'node:path'
import { fileURLToPath } from 'node:url'

const runtimeRoot = fileURLToPath(new URL('../', import.meta.url))
const runtimes = new Set(['vue', 'react', 'react-dom', 'react-dom/client', 'react/jsx-runtime', 'react/jsx-dev-runtime'])
const loaders = { '.ts': 'ts', '.tsx': 'tsx', '.jsx': 'jsx', '.js': 'jsx', '.mjs': 'js', '.css': 'css', '.json': 'json' }
const componentFile = /\.(vue|tsx|jsx|ts|js|mjs)$/i

function vueSource(source, file, files) {
  const { descriptor, errors } = parse(source, { filename: file })
  if (errors.length) throw errors[0]
  const id = 'data-v-' + Buffer.from(file).toString('hex')
  const scoped = descriptor.styles.some(style => style.scoped)
  const virtualFs = {
    fileExists: path => files.has(path),
    readFile: path => files.get(path),
  }
  const script = descriptor.script || descriptor.scriptSetup
    ? compileScript(descriptor, { id, genDefaultAs: '__component', fs: virtualFs })
    : null
  let contents = script?.content || 'const __component = {}'
  if (descriptor.template) {
    const template = compileTemplate({
      source: descriptor.template.content, filename: file, id, scoped, transformAssetUrls: false,
      compilerOptions: { bindingMetadata: script?.bindings },
    })
    if (template.errors.length) throw new Error(String(template.errors[0]))
    contents += '\n' + template.code + '\n__component.render = render;'
  }
  const styles = descriptor.styles.map(style => {
    if (style.src || (style.lang && style.lang !== 'css') || style.module) {
      throw new Error('预览支持组件内的普通 CSS。')
    }
    const result = compileStyle({ source: style.content, filename: file, id, scoped: style.scoped })
    if (result.errors.length) throw result.errors[0]
    return result.code
  }).join('\n')
  if (scoped) contents += '\n__component.__scopeId = ' + JSON.stringify(id) + ';'
  if (styles) contents += '\nimport ' + JSON.stringify('./' + posix.basename(file) + '.preview.css') + ';'
  contents += '\nexport default __component;'
  return { contents, styles, loader: loaders['.' + (script?.lang || 'js')] || 'js' }
}

async function compile({ files: input, framework, entry }) {
  const files = new Map()
  for (const { path, content } of input) {
    const file = path.replace(/\\/g, '/')
    if (!file || file.startsWith('/') || file.includes(':') || file.split('/').includes('..')) {
      throw new Error('预览文件路径必须在产出物内。')
    }
    files.set('/' + posix.normalize(file), content)
  }
  const isVue = framework.startsWith('Vue 3')
  if (!isVue && !framework.startsWith('React')) throw new Error('页面预览支持 Vue 3 和 React 组件。')
  const available = [...files.keys()].filter(file => componentFile.test(file))
  const preferred = available.find(file => /\/(App|Page|Index)\.(vue|tsx|jsx)$/i.test(file))
    || (isVue && available.find(file => file.endsWith('.vue')))
    || available.find(file => /\.(tsx|jsx)$/i.test(file)) || available[0]
  const component = entry ? '/' + entry.replace(/\\/g, '/') : preferred
  if (!component || !files.has(component)) throw new Error('等待生成预览入口组件。')
  const root = isVue
    ? "import { createApp } from 'vue'; createApp(Component).mount('#app');"
    : "import { createRoot } from 'react-dom/client'; createRoot(document.getElementById('app')).render(<Component />);"
  const entrySource = 'import Component from ' + JSON.stringify(component) + ';\n' + root
  const compiled = new Map()

  const result = await build({
    entryPoints: ['figma-preview-entry'],
    bundle: true, write: false, outdir: 'preview', jsx: 'automatic', format: 'iife',
    legalComments: 'none', minify: true, logLevel: 'silent',
    define: { 'process.env.NODE_ENV': '"production"' },
    plugins: [{
      name: 'preview-files',
      setup(builder) {
        builder.onResolve({ filter: /.*/ }, args => {
          if (args.kind === 'entry-point') return { path: '/preview.jsx', namespace: 'preview-entry' }
          if (args.namespace !== 'preview-entry' && args.namespace !== 'preview-source') return
          if (runtimes.has(args.path)) {
            return builder.resolve(args.path, { resolveDir: runtimeRoot, namespace: 'file', kind: args.kind })
          }
          if (!args.path.startsWith('.') && !args.path.startsWith('/')) {
            return { errors: [{ text: '预览不包含依赖 ' + args.path }] }
          }
          const path = posix.resolve(posix.dirname(args.importer || '/'), args.path)
          if (path.endsWith('.vue.preview.css') && compiled.has(path.slice(0, -12))) {
            return { path, namespace: 'preview-css' }
          }
          const extensions = ['.vue', ...Object.keys(loaders)]
          const file = [path, ...extensions.map(ext => path + ext), ...extensions.map(ext => path + '/index' + ext)]
            .find(candidate => files.has(candidate))
          if (!file) return { errors: [{ text: '预览缺少文件 ' + args.path }] }
          return { path: file, namespace: 'preview-source' }
        })
        builder.onLoad({ filter: /.*/, namespace: 'preview-entry' }, () => ({
          contents: entrySource, loader: 'jsx',
        }))
        builder.onLoad({ filter: /.*/, namespace: 'preview-css' }, ({ path }) => ({
          contents: compiled.get(path.slice(0, -12)).styles, loader: 'css',
        }))
        builder.onLoad({ filter: /.*/, namespace: 'preview-source' }, ({ path }) => {
          if (path.endsWith('.vue')) {
            const { contents, styles, loader } = vueSource(files.get(path), path, files)
            compiled.set(path, { styles })
            return { contents, loader }
          }
          const loader = loaders[posix.extname(path)]
          if (!loader) return { errors: [{ text: '预览不支持文件类型 ' + path }] }
          return { contents: files.get(path), loader }
        })
      },
    }],
  })
  return {
    js: result.outputFiles.find(file => file.path.endsWith('.js')).text,
    css: result.outputFiles.find(file => file.path.endsWith('.css'))?.text || '',
  }
}

try {
  console.log(JSON.stringify(await compile(JSON.parse(readFileSync(0, 'utf8')))))
} catch (problem) {
  console.log(JSON.stringify({ error: problem.errors?.[0]?.text || problem.message || String(problem) }))
}
