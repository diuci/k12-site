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
  if (rel === '404.html' || rel === 'offline.html') continue
  if (!html.includes('rel="canonical"')) problems.push(`${rel} 缺少 canonical`)
  if (!html.includes('property="og:title"')) problems.push(`${rel} 缺少 OG title`)
  if (!html.includes('name="twitter:card"')) problems.push(`${rel} 缺少 Twitter card`)
  if (!html.includes('application/ld+json')) problems.push(`${rel} 缺少结构化数据`)
  if (/https:\/\/(moon|ink)\.diuci\.com\//.test(html)) problems.push(`${rel} 仍包含月冕或大作战`)
  if (rel.startsWith('poems/') && !html.includes('https://play.diuci.com/feihua/')) problems.push(`${rel} 缺少飞花令互链`)
  if (rel.startsWith('zibian/') && !html.includes('https://ciju.diuci.com/chengyu/')) problems.push(`${rel} 缺少积累馆成语互链`)
}
const home = fs.readFileSync(path.join(DIST, 'index.html'), 'utf8')
// 篇数从目录算，不写死：P0-01 从目录剔除保护期存疑的一篇后，旧数字立刻会红。
const catalog = JSON.parse(fs.readFileSync(path.join(ROOT, 'site', 'public', 'catalog.json'), 'utf8'))
const countOf = stage => catalog.filter(item => item.stage === stage).length
for (const needle of [
  String(catalog.length), String(countOf('小学')), String(countOf('初中')), String(countOf('高中')), String(countOf('课外')),
  'https://ciju.diuci.com/', '好句', '<title>总览 | 学语文</title>', '课外名篇', '课外', '中文游乐园', '很好玩'
]) if (!home.includes(needle)) problems.push(`首页缺少 ${needle}`)
for (const forbidden of ['253 篇', '>110</span>', '>71</span>', '>72</span>']) if (home.includes(forbidden)) problems.push(`首页仍包含旧数字 ${forbidden}`)
const tabs = [...home.matchAll(/class="([^"]*)"/g)].filter(match => match[1].split(/\s+/).includes('dc-tab')).length
if (tabs !== 5) problems.push(`首页移动底栏为 ${tabs} 项`)
const sitemap = fs.readFileSync(path.join(DIST, 'sitemap.xml'), 'utf8')
if (!sitemap.includes('https://k12.diuci.com/')) problems.push('sitemap 缺少首页')
if (!sitemap.includes('https://k12.diuci.com/poems/')) problems.push('sitemap 缺少篇目页')
// 阶段 2 四栏目：必须真的生成、进 sitemap，首页要有入口
for (const [file, needle] of [
  ['rhetoric/index.html', '修辞卡片'], ['shenglv/index.html', '声律启蒙'],
  ['mingju.html', '名句主题'], ['zitie.html', '田字格字帖']
]) {
  const full = path.join(DIST, file)
  if (!fs.existsSync(full)) { problems.push(`缺少栏目页 ${file}`); continue }
  if (!needle) continue
  if (!fs.readFileSync(full, 'utf8').includes(needle)) problems.push(`${file} 缺少「${needle}」`)
  if (!sitemap.includes('https://k12.diuci.com/' + file.replace(/index\.html$/, '').replace(/\.html$/, ''))) problems.push(`sitemap 缺少 ${file}`)
}
for (const needle of ['修辞卡片', '名句主题', '声律启蒙', '田字格字帖']) if (!home.includes(needle)) problems.push(`首页缺少新栏目入口：${needle}`)
// 阶段 3 两栏目与课外名篇：必须真的生成、进 sitemap，首页要有入口
for (const [file, needle] of [
  ['wenyan/index.html', '文言词语'], ['grammar/index.html', '语言知识卡'], ['zibian/index.html', '字词辨析'],
  ['jieqi/index.html', '二十四节气']
]) {
  const full = path.join(DIST, file)
  if (!fs.existsSync(full)) { problems.push(`缺少栏目页 ${file}`); continue }
  if (!fs.readFileSync(full, 'utf8').includes(needle)) problems.push(`${file} 缺少「${needle}」`)
  if (!sitemap.includes('https://k12.diuci.com/' + file.replace(/index\.html$/, '').replace(/\.html$/, ''))) problems.push(`sitemap 缺少 ${file}`)
}
for (const needle of ['文言词语', '语言知识卡', '字词辨析', '二十四节气']) if (!home.includes(needle)) problems.push(`首页缺少新栏目入口：${needle}`)
const jqIndex = fs.existsSync(path.join(DIST, 'jieqi/index.html')) ? fs.readFileSync(path.join(DIST, 'jieqi/index.html'), 'utf8') : ''
const jqCards = (jqIndex.match(/href="\/jieqi\/[a-z]+"/g) || []).length
if (jqCards !== 24) problems.push(`二十四节气列表为 ${jqCards} 篇（应为 24）`)
const jqSlugs = ['lichun', 'yushui', 'jingzhe', 'chunfen', 'qingming', 'guyu', 'lixia', 'xiaoman', 'mangzhong', 'xiazhi', 'xiaoshu', 'dashu', 'liqiu', 'chushu', 'bailu', 'qiufen', 'hanlu', 'shuangjiang', 'lidong', 'xiaoxue', 'daxue', 'dongzhi', 'xiaohan', 'dahan']
for (const slug of jqSlugs) {
  const full = path.join(DIST, `jieqi/${slug}.html`)
  if (!fs.existsSync(full)) { problems.push(`缺少节气详情页 ${slug}`); continue }
  const html = fs.readFileSync(full, 'utf8')
  if (!html.includes('三候') || !html.includes('习俗') || !html.includes('一句话记忆') || !html.includes('href="/poems/')) problems.push(`节气详情页结构不完整：${slug}`)
  if (!sitemap.includes(`https://k12.diuci.com/jieqi/${slug}`)) problems.push(`sitemap 缺少节气 ${slug}`)
}
for (const [file, needle] of [['jieqi/lichun.html', '东风解冻'], ['jieqi/qingming.html', '清明时节雨纷纷'], ['jieqi/dahan.html', '水泽腹坚']]) {
  const full = path.join(DIST, file)
  if (!fs.existsSync(full) || !fs.readFileSync(full, 'utf8').includes(needle)) problems.push(`节气详情页内容不对：${file}`)
}

const zbIndex = fs.existsSync(path.join(DIST, 'zibian/index.html')) ? fs.readFileSync(path.join(DIST, 'zibian/index.html'), 'utf8') : ''
const zbItems = (zbIndex.match(/class="card"/g) || []).length
if (zbItems < 60) problems.push(`字词辨析列表为 ${zbItems} 组（应为 60）`)
for (const [file, needle] of [['zibian/xj-01.html', '辨析'], ['zibian/dy-01.html', '记忆口诀'], ['zibian/yc-01.html', '例句']]) {
  const full = path.join(DIST, file)
  if (!fs.existsSync(full) || !fs.readFileSync(full, 'utf8').includes(needle)) problems.push(`字词辨析详情页缺失或内容不对：${file}`)
}
const wyIndex = fs.existsSync(path.join(DIST, 'wenyan/index.html')) ? fs.readFileSync(path.join(DIST, 'wenyan/index.html'), 'utf8') : ''
const wyItems = (wyIndex.match(/href="\/wenyan\/wy-/g) || []).length
if (wyItems !== 300) problems.push(`文言词语列表为 ${wyItems} 条（应为 300）`)
const grIndex = fs.existsSync(path.join(DIST, 'grammar/index.html')) ? fs.readFileSync(path.join(DIST, 'grammar/index.html'), 'utf8') : ''
const grItems = (grIndex.match(/href="\/grammar\/gr-/g) || []).length
if (grItems !== 70) problems.push(`语言知识卡列表为 ${grItems} 张（应为 70）`)
for (const [file, needle] of [['wenyan/wy-xu-01.html', '释义'], ['grammar/gr-yu-01.html', '要点']]) {
  const full = path.join(DIST, file)
  if (!fs.existsSync(full) || !fs.readFileSync(full, 'utf8').includes(needle)) problems.push(`详情页缺失或内容不对：${file}`)
}
if (countOf('课外') !== 887) problems.push(`目录课外名篇为 ${countOf('课外')} 篇（应为 887）`)
if (!sitemap.includes(encodeURIComponent('课外'))) problems.push('sitemap 缺少课外名篇')
if (home.includes('{{')) problems.push('首页仍有未替换的模板占位符')
const rhetoricIndex = fs.existsSync(path.join(DIST, 'rhetoric/index.html')) ? fs.readFileSync(path.join(DIST, 'rhetoric/index.html'), 'utf8') : ''
const rhetoricCards = (rhetoricIndex.match(/class="card rhetoric-card"/g) || []).length
if (rhetoricCards !== 45) problems.push(`修辞卡片列表为 ${rhetoricCards} 张（应为 45）`)
const shenglvIndex = fs.existsSync(path.join(DIST, 'shenglv/index.html')) ? fs.readFileSync(path.join(DIST, 'shenglv/index.html'), 'utf8') : ''
const shenglvCards = (shenglvIndex.match(/class="card sgl-card"/g) || []).length
if (shenglvCards !== 30) problems.push(`声律启蒙列表为 ${shenglvCards} 篇（应为 30）`)
const mingjuHtml = fs.existsSync(path.join(DIST, 'mingju.html')) ? fs.readFileSync(path.join(DIST, 'mingju.html'), 'utf8') : ''
const mingjuItems = (mingjuHtml.match(/class="mj-item"/g) || []).length
if (mingjuItems !== 555) problems.push(`名句主题页为 ${mingjuItems} 句（应为 555）`)
if ((mingjuHtml.match(/href="#top"/g) || []).length && !mingjuHtml.includes('id="top"')) problems.push('名句主题页有「回到主题」链接但缺少 id="top" 锚点')
const ztHtml = fs.existsSync(path.join(DIST, 'zitie.html')) ? fs.readFileSync(path.join(DIST, 'zitie.html'), 'utf8') : ''
if (!ztHtml.includes('zitie-sheet') || !ztHtml.includes('zt-text')) problems.push('田字格页缺少字帖/输入控件')
// 指南声明排除的篇目（秋瑾《满江红》，保护期未结束）不能进 sitemap；岳飞《满江红》属课外扩展库公版篇目，不受此限
if (!sitemap.includes('初中/九年级下册/满江红'.split('/').map(encodeURIComponent).join('/'))) problems.push('sitemap 缺少已进入公有领域的秋瑾《满江红》')
const robots = fs.readFileSync(path.join(DIST, 'robots.txt'), 'utf8')
if (!robots.includes('Sitemap: https://k12.diuci.com/sitemap.xml')) problems.push('robots 缺少 sitemap')
if (problems.length) {
  console.error(problems.slice(0, 80).join('\n'))
  if (problems.length > 80) console.error(`……另有 ${problems.length - 80} 项`)
  process.exit(1)
}
console.log(`[k12] SEO 契约通过：${pages.length} 个 HTML 页面`)
