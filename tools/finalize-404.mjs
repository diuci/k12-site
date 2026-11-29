import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const DIST = path.join(ROOT, 'site/.vitepress/dist')
const index = fs.readFileSync(path.join(DIST, 'index.html'), 'utf8')

function extractTag(html, tag, className) {
  const start = html.indexOf(`<${tag} class="${className}"`)
  if (start < 0) throw new Error(`index.html 缺少 ${className}`)
  const token = new RegExp(`<${tag}\\b[^>]*>|</${tag}>`, 'g')
  token.lastIndex = start
  let depth = 0
  for (let match; (match = token.exec(html));) {
    if (match[0].startsWith('</')) depth--
    else depth++
    if (depth === 0) return html.slice(start, token.lastIndex)
  }
  throw new Error(`${className} 标签未闭合`)
}

const runtimeDir = path.join(DIST, 'chrome-runtime')
fs.mkdirSync(runtimeDir, { recursive: true })
for (const name of ['navigation.mjs', 'theme.mjs']) fs.copyFileSync(path.join(ROOT, 'vendor/diuci-core/runtime', name), path.join(runtimeDir, name))
const header = extractTag(index, 'nav', 'dc-nav')
const footer = extractTag(index, 'footer', 'dc-foot')
const tabs = extractTag(index, 'nav', 'dc-tabbar')
const content = `${header}<main class="dc-page-in not-found-page"><div class="card"><h1>这页还没收好</h1><p>链接可能写错了，或者内容已经搬家。</p><a class="dc-button" href="/">回到学古诗首页</a></div></main>${footer}${tabs}`
const file = path.join(DIST, '404.html')
const html = fs.readFileSync(file, 'utf8')
if (!html.includes('<div id="app"></div>')) throw new Error('404.html 结构异常')
const runtime = '<script type="module">import { mountChrome } from "/chrome-runtime/navigation.mjs";mountChrome()</script>'
const output = html
  .replace('<div id="app"></div>', `<div id="app">${content}</div>`)
  .replace(/<script\b[^>]*type="module"[^>]*>[\s\S]*?<\/script>/g, '')
  .replace(/<link\b[^>]*rel="modulepreload"[^>]*>/g, '')
  .replace('</body>', runtime + '</body>')
fs.writeFileSync(file, output)
console.log('[k12] 404 已注入统一顶栏与页脚')
