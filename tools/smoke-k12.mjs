import fs from 'node:fs'
import http from 'node:http'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import puppeteer from 'puppeteer-core'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const DIST = path.join(ROOT, 'site', '.vitepress', 'dist')
const CHROME = ['C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe', 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'].find(file => fs.existsSync(file))
if (!CHROME) throw new Error('找不到 Chrome/Edge')
const MIME = { '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'text/javascript', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png', '.txt': 'text/plain', '.xml': 'application/xml', '.woff2': 'font/woff2' }
const server = http.createServer((req, res) => {
  const pathname = decodeURIComponent(new URL(req.url, 'http://localhost').pathname)
  let file = path.resolve(DIST, '.' + pathname)
  if (fs.existsSync(file) && fs.statSync(file).isDirectory()) file = path.join(file, 'index.html')
  if (!file.startsWith(DIST + path.sep) || !fs.existsSync(file) || !fs.statSync(file).isFile()) {
    res.writeHead(404).end('not found')
    return
  }
  res.writeHead(200, { 'Content-Type': MIME[path.extname(file)] || 'application/octet-stream' })
  fs.createReadStream(file).pipe(res)
})
await new Promise(resolve => server.listen(0, '127.0.0.1', resolve))
const port = server.address().port
const browser = await puppeteer.launch({ executablePath: CHROME, headless: 'new', args: ['--no-sandbox', '--disable-dev-shm-usage'] })
const problems = []
try {
  for (const viewport of [{ width: 1180, height: 900 }, { width: 820, height: 900 }, { width: 390, height: 844 }, { width: 375, height: 812 }]) {
    const page = await browser.newPage()
    const errors = []
    const external = []
    page.on('pageerror', error => errors.push(error.message))
    page.on('request', request => {
      if (!request.url().startsWith(`http://127.0.0.1:${port}/`) && !request.url().startsWith('data:')) external.push(request.url())
    })
    await page.setViewport(viewport)
    await page.goto(`http://127.0.0.1:${port}/`, { waitUntil: 'networkidle0' })
    const state = await page.evaluate(() => ({
      title: document.title,
      canonical: document.querySelector('link[rel="canonical"]')?.href,
      tabs: [...document.querySelectorAll('.dc-tab')].length,
      nav: [...document.querySelectorAll('.VPNavBarMenuLink')].map(a => a.textContent.trim()),
      overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth,
      hasCiju: [...document.querySelectorAll('a')].some(a => a.href === 'https://ciju.diuci.com/'),
      hasExcluded: [...document.querySelectorAll('a')].some(a => /(moon|ink)\.diuci\.com/.test(a.href)),
      total: document.querySelector('.hero-stats')?.textContent
    }))
    if (state.tabs !== 5) problems.push(`${viewport.width}px 底栏 ${state.tabs} 项`)
    if (!state.nav.some(text => text.includes('积累馆'))) problems.push(`${viewport.width}px 顶栏缺少积累馆`)
    if (state.overflow) problems.push(`${viewport.width}px 横向溢出`)
    if (!state.hasCiju) problems.push(`${viewport.width}px 缺少词句入口`)
    if (state.hasExcluded) problems.push(`${viewport.width}px 仍包含月冕或大作战`)
    // 站点口径 312 篇：内容仓 313 篇，构建层剔除 1 篇受限作品（秋瑾《满江红》，见改进计划 P0-01）
    if (!state.total?.includes('312')) problems.push(`${viewport.width}px 首页篇数不是 312`)
    if (errors.length) problems.push(`${viewport.width}px 页面错误：${errors.join(';')}`)
    if (external.length) problems.push(`${viewport.width}px 外部请求：${[...new Set(external)].join(',')}`)
    if (viewport.width <= 1080) {
      await page.click('.dc-menu-btn')
      const opened = await page.$eval('.dc-menu', el => !el.hidden)
      if (!opened) problems.push(`${viewport.width}px 菜单无法打开`)
      await page.keyboard.press('Escape')
      const closed = await page.$eval('.dc-menu', el => el.hidden)
      if (!closed) problems.push(`${viewport.width}px Escape 无法关闭菜单`)
    }
    const before = await page.$eval('html', el => el.dataset.theme)
    await page.click('.dc-theme-btn')
    const after = await page.$eval('html', el => el.dataset.theme)
    if (before === after) problems.push(`${viewport.width}px 主题无法切换`)
    await page.screenshot({ path: path.join(ROOT, '_shots', `k12-${viewport.width}.png`), fullPage: true })
    await page.close()
  }
  const page = await browser.newPage()
  await page.setViewport({ width: 1180, height: 900 })
  await page.goto(`http://127.0.0.1:${port}/poems/%E5%B0%8F%E5%AD%A6/%E4%B8%80%E5%B9%B4%E7%BA%A7%E4%B8%8A%E5%86%8C/%E5%92%8F%E9%B9%85.html`, { waitUntil: 'networkidle0' })
  const poem = await page.evaluate(() => ({
    canonical: document.querySelector('link[rel="canonical"]')?.href,
    jsonLd: document.querySelector('script[type="application/ld+json"]')?.textContent,
    body: document.querySelector('.poem-body')?.textContent
  }))
  if (!poem.canonical || !decodeURI(poem.canonical).endsWith('/poems/小学/一年级上册/咏鹅')) problems.push('篇目页 canonical 路径错误')
  if (!poem.jsonLd?.includes('"@type":"Article"')) problems.push('篇目页缺少 Article 结构化数据')
  if (!poem.body?.includes('鹅')) problems.push('篇目页正文不可读')
  await page.close()
} finally {
  await browser.close()
  await new Promise(resolve => server.close(resolve))
}
if (problems.length) {
  console.error(problems.join('\n'))
  process.exit(1)
}
console.log('[k12] 浏览器 smoke 通过：1180 / 820 / 390 / 375px 与篇目页')
