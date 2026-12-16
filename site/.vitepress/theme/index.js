import { h } from 'vue'
import DefaultTheme from 'vitepress/theme'
import { SiteHeader, SiteFooter, MobileTabBar } from '../../../vendor/diuci-core/components/index.mjs'
import ZitieMaker from './components/ZitieMaker.vue'
import './custom.css'
import '../../../vendor/diuci-core/styles/ui.css'

const Layout = {
  render() {
    return h(DefaultTheme.Layout, null, {
      'layout-top': () => h(SiteHeader, { currentSite: 'k12' }),
      'layout-bottom': () => [h(SiteFooter), h(MobileTabBar, { currentSite: 'k12' })]
    })
  }
}

export default {
  extends: DefaultTheme,
  Layout,
  enhanceApp({ app }) {
    app.component('ZitieMaker', ZitieMaker)
  }
}
