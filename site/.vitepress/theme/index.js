import { h } from 'vue'
import DefaultTheme from 'vitepress/theme'
import { SiteMenu, ThemeToggle, MobileTabBar } from '../../../vendor/diuci-core/components/index.mjs'
import './custom.css'

const Layout = {
  render() {
    return h(DefaultTheme.Layout, null, {
      'nav-bar-content-after': () => h('span', { class: 'dc-nav-actions' }, [
        h(SiteMenu, { currentSite: 'k12', currentHref: '/' }),
        h(ThemeToggle)
      ]),
      'layout-bottom': () => h(MobileTabBar, { currentSite: 'k12' })
    })
  }
}

export default {
  extends: DefaultTheme,
  Layout
}
