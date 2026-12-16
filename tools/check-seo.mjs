import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const DIST = path.join(ROOT, 'site', '.vitepress', 'dist')
const problems = []

function walk(dir) {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap(entry => {
    const full = path.join(dir, entry.name)
    return entry.isDirectory() ? walk(full) : [full]
  })
}

const pages = walk(DIST).filter(file => file.endsWith('.html'))
for (const file of pages) {
  const html = fs.readFileSync(file, 'utf8')
  const rel = path.relative(DIST, file).split(path.sep).join('/')
  if (rel === '404.html') continue
  if (!html.includes('rel="canonical"')) problems.push(`${rel} 缺少 canonical`)
  if (!html.includes('property="og:title"')) problems.push(`${rel} 缺少 OG title`)
  if (!html.includes('name="twitter:card"')) problems.push(`${rel} 缺少 Twitter card`)
  if (!html.includes('application/ld+json')) problems.push(`${rel} 缺少结构化数据`)
  if (/https:\/\/(moon|ink)\.diuci\.com\//.test(html)) problems.push(`${rel} 仍包含月冕或大作战`)
}
const home = fs.readFileSync(path.join(DIST, 'index.html'), 'utf8')
// 篇数从目录算，不写死：P0-01 从目录剔除保护期存疑的一篇后，旧数字立刻会红。
const catalog = JSON.parse(fs.readFileSync(path.join(ROOT, 'site', 'public', 'catalog.json'), 'utf8'))
const countOf = stage => catalog.filter(item => item.stage === stage).length
for (const needle of [
  String(catalog.length), String(countOf('小学')), String(countOf('初中')), String(countOf('高中')),
  'https://ciju.diuci.com/', '>攒</span>', '积累馆', '<title>总览 | 学语文</title>'
]) if (!home.includes(needle)) problems.push(`首页缺少 ${needle}`)
for (const forbidden of ['253 篇', '>110</span>', '>71</span>', '>72</span>']) if (home.includes(forbidden)) problems.push(`首页仍包含旧数字 ${forbidden}`)
const tabs = [...home.matchAll(/class="([^"]*)"/g)].filter(match => match[1].split(/\s+/).includes('dc-tab')).length
if (tabs !== 5) problems.push(`首页移动底栏为 ${tabs} 项`)
const sitemap = fs.readFileSync(path.join(DIST, 'sitemap.xml'), 'utf8')
if (!sitemap.includes('https://k12.diuci.com/')) problems.push('sitemap 缺少首页')
if (!sitemap.includes('https://k12.diuci.com/poems/')) problems.push('sitemap 缺少篇目页')
// 指南声明排除的篇目不能进 sitemap（路径在 xml 里是 URL 编码的）
if (sitemap.includes(encodeURIComponent('满江红'))) problems.push('sitemap 仍包含指南声明排除的《满江红》')
const robots = fs.readFileSync(path.join(DIST, 'robots.txt'), 'utf8')
if (!robots.includes('Sitemap: https://k12.diuci.com/sitemap.xml')) problems.push('robots 缺少 sitemap')
if (problems.length) {
  console.error(problems.slice(0, 80).join('\n'))
  if (problems.length > 80) console.error(`……另有 ${problems.length - 80} 项`)
  process.exit(1)
}
console.log(`[k12] SEO 契约通过：${pages.length} 个 HTML 页面`)
