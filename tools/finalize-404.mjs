import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { renderNotFoundPage, getSite } from '../vendor/diuci-core/render/static.mjs'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const DIST = path.join(ROOT, 'site/.vitepress/dist')
const runtimeDir = path.join(DIST, 'chrome-runtime')
fs.mkdirSync(runtimeDir, { recursive: true })
for (const name of ['navigation.mjs', 'theme.mjs']) {
  fs.copyFileSync(path.join(ROOT, 'vendor/diuci-core/runtime', name), path.join(runtimeDir, name))
}
for (const name of ['tokens.css', 'chrome.css', 'ui.css']) {
  fs.copyFileSync(path.join(ROOT, 'vendor/diuci-core/styles', name), path.join(runtimeDir, name))
}
const site = getSite('k12')
const seal = `data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E%3Crect width='100' height='100' rx='18' fill='%23c8442e'/%3E%3Ctext x='50' y='72' font-size='64' text-anchor='middle' fill='%23fdf8ee' font-family='serif'%3E%E5%AD%A6%3C/text%3E%3C/svg%3E`
const html = renderNotFoundPage({
  currentSite: 'k12',
  title: '这页还没收好',
  description: '链接可能写错了，或者内容已经搬家。可以回到学语文首页，也可以直接搜索全站。',
  canonical: `${site.href}404.html`,
  extraLinks: [
    { href: '/recite', label: '背诵清单' },
    { href: '/guide', label: '家长指南' },
    { href: '/jieqi/', label: '二十四节气' },
    { href: 'https://diuci.com/', label: '回主站' }
  ],
  stylesheets: ['/chrome-runtime/tokens.css', '/chrome-runtime/chrome.css', '/chrome-runtime/ui.css'],
  scripts: ['<script type="module">import { mountChrome } from "/chrome-runtime/navigation.mjs"; mountChrome()</script>'],
  favicon: seal
})
fs.writeFileSync(path.join(DIST, '404.html'), html)
console.log('[k12] 404 已由核心模板生成（含搜索、返回与快捷入口）')