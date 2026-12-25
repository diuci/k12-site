import { defineConfig } from 'vitepress'
import sites from '../../vendor/diuci-core/config/sites.json'
import { THEME_BOOTSTRAP } from '../../vendor/diuci-core/runtime/theme.mjs'

const base = process.env.SITE_BASE || '/'
const origin = 'https://k12.diuci.com'
const SEAL = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' rx='14' fill='%23c8442e'/%3E%3Ctext x='32' y='45' font-size='40' text-anchor='middle' fill='%23f7f1e3' font-family='serif'%3E%E8%AF%97%3C/text%3E%3C/svg%3E"

const nav = sites.sites.map(site => site.id === 'k12'
  ? { text: site.label, link: '/', activeMatch: '^/$|^/vol/|^/poems/|^/rhetoric/|^/shenglv/|^/mingju/|^/zitie|^/wenyan/|^/grammar/|^/zibian/|^/jieqi/|^/poets/|^/cipai/|^/mengxue/|^/wenhua/|^/reading/|^/literature/|^/classics/' }
  : { text: site.label, link: site.href })

function routePath(page: string) {
  const clean = page.replace(/\\/g, '/').replace(/\.md$/, '').replace(/^index$/, '').replace(/\/index$/, '')
  return '/' + clean
}

// MiniSearch 默认按空白/标点切词，中文篇名与作者会变成一整个超长 token，
// 搜「静夜思」「李白」几乎命中不了。这里按「单个汉字 + 拉丁词」切分；
// VitePress 会把这个函数序列化到客户端，建索引与查询用同一套规则。
function tokenizeZh(text: string): string[] {
  return (text.match(/[\u3400-\u9fff]|[a-z0-9]+/gi) || []).map(t => t.toLowerCase())
}

export default defineConfig({
  base,
  srcExclude: ['trad/**'],
  cleanUrls: true,
  lang: 'zh-CN',
  title: '学语文',
  titleTemplate: ':title | 学语文',
  appearance: false,
  description: '学语文：课内必背古诗文与课外名篇扩展阅读，按学段、主题、册次收录，配逐句拼音、注释、译文与赏析；另有修辞卡片、名句主题、声律启蒙、田字格字帖、文言词语、语言知识卡、字词辨析、二十四节气、阅读方法、文学史时间线与名著导读。',
  head: [
    ['link', { rel: 'icon', type: 'image/svg+xml', href: SEAL }],
    ['meta', { name: 'theme-color', content: '#f4ede0' }],
    ['script', {}, THEME_BOOTSTRAP]
  ],
  sitemap: { hostname: origin },
  transformHtml(code) {
    // 注意：不能在 SSR 后删除 VPSkipLink，否则客户端 hydration 会因节点缺失报错；
    // 保留该链接并把跳转目标对齐到 #main-content，由 CSS 隐藏（全站统一跳过链接由 SiteHeader 提供）。
    return code
      .replace(/<a href="#VPContent"/g, '<a href="#main-content"')
      .replace(/<div class="caret" role="button" aria-label="toggle section" tabindex="0"/g, '<div class="caret" aria-hidden="true"')
      .replace(/<div class="VPContent([^"]*)" id="VPContent"/, '<div class="VPContent$1" id="main-content" tabindex="-1"')
  },
  transformHead(context) {
    if (context.pageData.isNotFound) return
    const pathname = routePath(context.page)
    const canonical = origin + pathname
    const title = context.title || '学语文'
    const description = context.description || '学语文：小学到高中古诗文阅读、注释、译文与赏析。'
    const jsonLd = {
      '@context': 'https://schema.org',
      '@type': pathname.startsWith('/poems/') ? 'Article' : 'WebPage',
      name: title,
      description,
      url: canonical,
      inLanguage: 'zh-CN',
      isPartOf: { '@type': 'WebSite', name: '学语文', url: origin + '/' }
    }
    return [
      ['link', { rel: 'canonical', href: canonical }],
      ['meta', { property: 'og:type', content: 'website' }],
      ['meta', { property: 'og:site_name', content: '学语文' }],
      ['meta', { property: 'og:title', content: title }],
      ['meta', { property: 'og:description', content: description }],
      ['meta', { property: 'og:url', content: canonical }],
      ['meta', { name: 'twitter:card', content: 'summary' }],
      ['meta', { name: 'twitter:title', content: title }],
      ['meta', { name: 'twitter:description', content: description }],
      ['script', { type: 'application/ld+json' }, JSON.stringify(jsonLd).replace(/</g, '\\u003c')]
    ]
  },
  themeConfig: {
    logo: { src: SEAL, alt: '学语文' },
    sidebarMenuLabel: '目录',
    returnToTopLabel: '回到顶部',
    outlineTitle: '本页目录',
    nav,
    // 首页承诺 Ctrl/⌘+K 可搜篇名、作者、诗句，这里把承诺落实为本地搜索。
    // 不依赖英文分词：tokenizeZh 让中文逐字入索引，AND 组合避免单字泛命中刷屏。
    search: {
      provider: 'local',
      options: {
        detailedView: true,
        miniSearch: {
          options: { tokenize: tokenizeZh },
          searchOptions: {
            fuzzy: 0.1,
            prefix: true,
            combineWith: 'AND',
            boost: { title: 6, titles: 2, text: 1 },
          },
        },
      },
    },
    sidebar: [
      {
        text: '开始',
        items: [
          { text: '总览', link: '/' },
          { text: '高考默写', link: '/gaokao' },
          { text: '背诵清单', link: '/recite' },
          { text: '打印版', link: '/print' },
          { text: '家长指南', link: '/guide' }
        ]
      },
      {
        text: '学语文',
        collapsed: false,
        items: [
          { text: '修辞卡片', link: '/rhetoric/' },
          { text: '名句主题', link: '/mingju' },
          { text: '声律启蒙', link: '/shenglv/' },
          { text: '田字格字帖', link: '/zitie' },
          { text: '文言词语', link: '/wenyan/' },
          { text: '语言知识卡', link: '/grammar/' },
          { text: '字词辨析', link: '/zibian/' },
          { text: '二十四节气', link: '/jieqi/' },
          { text: '诗人小传', link: '/poets/' },
          { text: '词牌格律', link: '/cipai/' },
          { text: '蒙学经典', link: '/mengxue/' },
          { text: '文化常识', link: '/wenhua/' },
          { text: '阅读方法', link: '/reading/' },
          { text: '文学史时间线', link: '/literature/' },
          { text: '名著导读', link: '/classics/' },
          { text: '故事馆（积累馆）', link: 'https://ciju.diuci.com/gushi/' }
        ]
      },
      {
        text: '小学',
        collapsed: false,
        items: [
          { text: '一年级上册', link: '/vol/小学/一年级上册' },
          { text: '一年级下册', link: '/vol/小学/一年级下册' },
          { text: '二年级上册', link: '/vol/小学/二年级上册' },
          { text: '二年级下册', link: '/vol/小学/二年级下册' },
          { text: '三年级上册', link: '/vol/小学/三年级上册' },
          { text: '三年级下册', link: '/vol/小学/三年级下册' },
          { text: '四年级上册', link: '/vol/小学/四年级上册' },
          { text: '四年级下册', link: '/vol/小学/四年级下册' },
          { text: '五年级上册', link: '/vol/小学/五年级上册' },
          { text: '五年级下册', link: '/vol/小学/五年级下册' },
          { text: '六年级上册', link: '/vol/小学/六年级上册' },
          { text: '六年级下册', link: '/vol/小学/六年级下册' }
        ]
      },
      {
        text: '初中',
        collapsed: false,
        items: [
          { text: '七年级上册', link: '/vol/初中/七年级上册' },
          { text: '七年级下册', link: '/vol/初中/七年级下册' },
          { text: '七年级下册课外诵读', link: '/vol/初中/七年级下册课外诵读' },
          { text: '八年级上册', link: '/vol/初中/八年级上册' },
          { text: '八年级下册', link: '/vol/初中/八年级下册' },
          { text: '八年级上册课外诵读', link: '/vol/初中/八年级上册课外诵读' },
          { text: '八年级下册课外诵读', link: '/vol/初中/八年级下册课外诵读' },
          { text: '九年级上册', link: '/vol/初中/九年级上册' },
          { text: '九年级下册', link: '/vol/初中/九年级下册' }
        ]
      },
      {
        text: '高中',
        collapsed: false,
        items: [
          { text: '必修上册', link: '/vol/高中/必修上册' },
          { text: '必修下册', link: '/vol/高中/必修下册' },
          { text: '选择性必修上册', link: '/vol/高中/选择性必修上册' },
          { text: '选择性必修中册', link: '/vol/高中/选择性必修中册' },
          { text: '选择性必修下册', link: '/vol/高中/选择性必修下册' },
          { text: '选修（2026起默写）', link: '/vol/高中/选修（2026起默写）' }
        ]
      },
      {
        text: '课外名篇',
        collapsed: false,
        items: [
          { text: '唐诗', link: '/vol/课外/唐诗' },
          { text: '宋词', link: '/vol/课外/宋词' },
          { text: '诗经楚辞', link: '/vol/课外/诗经楚辞' },
          { text: '汉魏六朝', link: '/vol/课外/汉魏六朝' },
          { text: '元曲', link: '/vol/课外/元曲' }
        ]
      }
    ],
    outline: { level: [2, 3], label: '本页目录' },
    lastUpdated: {},
    docFooter: { prev: '上一篇', next: '下一篇' }
  }
})
