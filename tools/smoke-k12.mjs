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
    // 站点口径 499 篇：课内 312（内容仓 313 剔除 1 篇受限作品）+ 课外名篇 187
    if (!state.total?.includes('499') || !state.total?.includes('课外')) problems.push(`${viewport.width}px 首页篇数不是 499 或缺少课外`)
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
    // 首页列出全部篇目，移动端整页高约 15 万 px，超过 Chrome 截图上限（16384，报 Page is too large）；
    // 只截视口内首屏作留档，断言不受影响。
    const docH = await page.evaluate(() => document.documentElement.scrollHeight)
    await page.screenshot({ path: path.join(ROOT, '_shots', `k12-${viewport.width}.png`), fullPage: docH <= 12000 })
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

  // ---- 阶段 2：四个新栏目 + 移动端不横向溢出
  const p2 = await browser.newPage()
  const p2errors = []
  p2.on('pageerror', error => p2errors.push(error.message))
  await p2.setViewport({ width: 1180, height: 900 })
  await p2.goto(`http://127.0.0.1:${port}/rhetoric/`, { waitUntil: 'networkidle0' })
  const rh = await p2.evaluate(() => ({
    cards: document.querySelectorAll('.rhetoric-card').length,
    chips: document.querySelectorAll('#rhetoric-chips .chip').length,
    links: [...document.querySelectorAll('.rhetoric-card')].every(a => a.getAttribute('href')?.startsWith('/rhetoric/'))
  }))
  if (rh.cards !== 45) problems.push(`修辞列表卡片 ${rh.cards} 张（应为 45）`)
  if (rh.chips < 4) problems.push('修辞列表缺少学段筛选')
  if (!rh.links) problems.push('修辞卡片链接不是详情页')
  await p2.click('#rhetoric-chips .chip[data-stage="小学"]')
  const rhFiltered = await p2.evaluate(() => ({
    shown: [...document.querySelectorAll('.rhetoric-card')].filter(c => !c.hidden).length,
    all: document.querySelectorAll('.rhetoric-card').length
  }))
  if (rhFiltered.shown <= 0 || rhFiltered.shown >= rhFiltered.all) problems.push(`修辞学段筛选无效（${rhFiltered.shown}/${rhFiltered.all}）`)
  await p2.goto(`http://127.0.0.1:${port}/rhetoric/rhetoric-huwen.html`, { waitUntil: 'networkidle0' })
  const rhDetail = await p2.evaluate(() => document.querySelector('h1')?.textContent || '')
  if (!rhDetail.includes('互文')) problems.push('修辞详情页标题不正确')
  await p2.goto(`http://127.0.0.1:${port}/shenglv/`, { waitUntil: 'networkidle0' })
  const sl = await p2.evaluate(() => document.querySelectorAll('.sgl-card').length)
  if (sl !== 30) problems.push(`声律启蒙列表 ${sl} 篇（应为 30）`)
  await p2.goto(`http://127.0.0.1:${port}/shenglv/shenglv-01-yidong.html`, { waitUntil: 'networkidle0' })
  const slDetail = await p2.evaluate(() => ({
    h1: document.querySelector('h1')?.textContent || '',
    body: document.querySelector('.sgl-origin')?.textContent || ''
  }))
  if (!slDetail.h1.includes('一东') || !slDetail.body.includes('云') || !slDetail.body.includes('雪')) problems.push('声律启蒙详情页正文不正确')
  await p2.goto(`http://127.0.0.1:${port}/mingju.html`, { waitUntil: 'networkidle0' })
  const mj = await p2.evaluate(() => ({
    items: document.querySelectorAll('.mj-item').length,
    sections: document.querySelectorAll('.mj-section').length,
    bad: [...document.querySelectorAll('.mj-item')].filter(a => !/^\/poems\//.test(a.getAttribute('href') || '')).length
  }))
  if (mj.items !== 555) problems.push(`名句主题页 ${mj.items} 句（应为 555）`)
  if (mj.sections !== 12) problems.push(`名句主题页 ${mj.sections} 个主题（应为 12）`)
  if (mj.bad) problems.push(`名句主题页有 ${mj.bad} 条链接没有指向原诗`)
  await p2.goto(`http://127.0.0.1:${port}/zitie.html`, { waitUntil: 'networkidle0' })
  const zt = await p2.evaluate(() => ({
    cells: document.querySelectorAll('.tz-cell').length,
    sheets: document.querySelectorAll('.zitie-sheet').length,
    textarea: !!document.querySelector('#zt-text')
  }))
  if (!zt.textarea || zt.cells < 10 || zt.sheets < 1) problems.push('田字格页未渲染字帖')
  const p2overflow = await p2.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)
  if (p2overflow) problems.push('新栏目桌面端横向溢出')
  if (p2errors.length) problems.push('新栏目页面错误：' + p2errors.join(';'))
  await p2.close()

  // ---- 阶段 3：文言词语 / 语言知识卡 / 课外名篇
  const p3 = await browser.newPage()
  const p3errors = []
  p3.on('pageerror', error => p3errors.push(error.message))
  await p3.setViewport({ width: 1180, height: 900 })
  await p3.goto(`http://127.0.0.1:${port}/wenyan/`, { waitUntil: 'networkidle0' })
  const wy = await p3.evaluate(() => ({
    links: [...document.querySelectorAll('a')].filter(a => /^\/wenyan\/wy-/.test(a.getAttribute('href') || '')).length,
    sections: document.querySelectorAll('.mj-section').length
  }))
  if (wy.links !== 100) problems.push(`文言词语列表 ${wy.links} 条（应为 100）`)
  if (wy.sections !== 3) problems.push(`文言词语分类 ${wy.sections} 类（应为 3）`)
  await p3.goto(`http://127.0.0.1:${port}/wenyan/wy-xu-01.html`, { waitUntil: 'networkidle0' })
  const wyDetail = await p3.evaluate(() => ({
    h1: document.querySelector('h1')?.textContent || '',
    body: document.querySelector('.xue-article')?.textContent || '',
    poemLink: [...document.querySelectorAll('a')].some(a => /^\/poems\//.test(a.getAttribute('href') || ''))
  }))
  if (!wyDetail.h1.includes('之') || !wyDetail.body.includes('释义') || !wyDetail.poemLink) problems.push('文言词语详情页内容不正确')
  await p3.goto(`http://127.0.0.1:${port}/grammar/`, { waitUntil: 'networkidle0' })
  const gr = await p3.evaluate(() => [...document.querySelectorAll('a')].filter(a => /^\/grammar\/gr-/.test(a.getAttribute('href') || '')).length)
  if (gr !== 20) problems.push(`语言知识卡列表 ${gr} 张（应为 20）`)
  await p3.goto(`http://127.0.0.1:${port}/grammar/gr-yu-01.html`, { waitUntil: 'networkidle0' })
  const grDetail = await p3.evaluate(() => ({
    h1: document.querySelector('h1')?.textContent || '',
    body: document.querySelector('.xue-article')?.textContent || ''
  }))
  if (!grDetail.h1.includes('名词与动词') || !grDetail.body.includes('要点')) problems.push('语言知识卡详情页内容不正确')
  await p3.goto(`http://127.0.0.1:${port}/poems/${encodeURIComponent('课外')}/${encodeURIComponent('唐诗')}/${encodeURIComponent('八阵图')}.html`, { waitUntil: 'networkidle0' })
  const ext = await p3.evaluate(() => ({
    body: document.querySelector('.poem-body')?.textContent || '',
    page: document.body.textContent || ''
  }))
  if (!ext.body.includes('功') || !ext.body.includes('阵')) problems.push('课外名篇《八阵图》正文不可读')
  if (!ext.page.includes('扩展库')) problems.push('课外名篇页缺少扩展库标识')
  if (p3errors.length) problems.push('阶段 3 页面错误：' + p3errors.join(';'))
  await p3.close()

  for (const route of ['/rhetoric/', '/mingju', '/zitie', '/shenglv/', '/wenyan/', '/grammar/', '/jieqi/', '/jieqi/lichun']) {
    const mp = await browser.newPage()
    const errs = []
    mp.on('pageerror', error => errs.push(error.message))
    await mp.setViewport({ width: 390, height: 844 })
    await mp.goto(`http://127.0.0.1:${port}${route}`, { waitUntil: 'networkidle0' })
    const ov = await mp.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)
    if (ov) problems.push(`390px ${route} 横向溢出`)
    if (errs.length) problems.push(`390px ${route} 页面错误：${errs.join(';')}`)
    await mp.close()
  }
} finally {
  await browser.close()
  await new Promise(resolve => server.close(resolve))
}
if (problems.length) {
  console.error(problems.join('\n'))
  process.exit(1)
}
console.log('[k12] 浏览器 smoke 通过：1180 / 820 / 390 / 375px 与篇目页')
