import { h } from 'vue'
import DefaultTheme from 'vitepress/theme'
import { SiteHeader, SiteFooter, MobileTabBar } from '../../../vendor/diuci-core/components/index.mjs'
import './custom.css'
import '../../../vendor/diuci-core/styles/ui.css'

function toolButton(label, path, selector) {
  return h('button', {
    class: 'dc-tool-btn dc-vitepress-tool',
    type: 'button',
    title: label,
    'aria-label': label,
    onClick: () => document.querySelector(selector)?.click()
  }, h('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true' }, h('path', { d: path })))
}

const Layout = {
  render() {
    return h(DefaultTheme.Layout, null, {
      'layout-top': () => h(SiteHeader, { currentSite: 'k12' }, {
        tools: () => h('div', { class: 'dc-nav-tools' }, [
          toolButton('搜索', 'M21 21l-4.35-4.35M19 11a8 8 0 1 1-16 0 8 8 0 0 1 16 0', '.VPNavBarSearch button'),
          toolButton('目录', 'M4 6h16M4 12h16M4 18h16', '.VPNavBarHamburger')
        ])
      }),
      'layout-bottom': () => [
        h(SiteFooter, {
          currentSite: 'k12',
          leftHtml: '<a href="https://diuci.com/">丢词夺理 diuci.com</a> · 313 篇古诗文 · 原文公有领域 · 注释 CC BY 4.0 · 代码 MIT'
        }),
        h(MobileTabBar, { currentSite: 'k12' })
      ]
    })
  }
}

export default {
  extends: DefaultTheme,
  Layout
}
