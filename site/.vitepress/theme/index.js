import { h, onMounted, watch, nextTick } from 'vue'
import { useRoute } from 'vitepress'
import DefaultTheme from 'vitepress/theme'
import { SiteHeader, SiteFooter, MobileTabBar } from '../../../vendor/diuci-core/components/index.mjs'
import { bindLearning } from '../../../vendor/diuci-core/runtime/progress.mjs'
import ZitieMaker from './components/ZitieMaker.vue'
import './custom.css'
import '../../../vendor/diuci-core/styles/ui.css'

const READER_KEY = 'diuci.k12.reader.v1'
const SCALES = [0.9, 1, 1.15, 1.3]
const DEFAULT_READER = { scale: 1, wide: false, notes: true }

function loadReader() {
  try {
    const raw = JSON.parse(localStorage.getItem(READER_KEY) || '{}')
    return {
      scale: Math.max(0, Math.min(SCALES.length - 1, Number.isInteger(raw.scale) ? raw.scale : DEFAULT_READER.scale)),
      wide: raw.wide === true,
      notes: raw.notes !== false
    }
  } catch (e) {
    return { ...DEFAULT_READER }
  }
}

function saveReader(state) {
  try { localStorage.setItem(READER_KEY, JSON.stringify(state)) } catch (e) {}
}

function applyReader(doc, state) {
  if (!doc) return
  doc.style.setProperty('--poem-scale', String(SCALES[state.scale] || 1))
  doc.style.setProperty('--poem-leading', state.wide ? '2.35' : '2.05')
  doc.classList.toggle('poem-hide-notes', !state.notes)
  doc.classList.toggle('poem-wide-leading', state.wide)
}

function fixSidebarA11y() {
  document.querySelectorAll('.VPSidebarItem.collapsible .item .caret[role="button"]').forEach(el => {
    el.removeAttribute('role')
    el.removeAttribute('tabindex')
    el.removeAttribute('aria-label')
    el.setAttribute('aria-hidden', 'true')
  })
}

function stopSpeaking(button) {
  try { window.speechSynthesis?.cancel() } catch (e) {}
  if (button) {
    button.setAttribute('aria-pressed', 'false')
    button.textContent = '朗读'
  }
}

function setupPoemTools() {
  const doc = document.querySelector('.vp-doc')
  const box = doc && doc.querySelector('[data-poem-tools]')
  if (!doc || !box || box.dataset.readerBound === '1') {
    if (doc && !box) doc.style.removeProperty('--poem-scale')
    return
  }
  box.dataset.readerBound = '1'
  const state = loadReader()
  applyReader(doc, state)
  const status = box.querySelector('[data-reading-status]')
  const announce = text => { if (status) status.textContent = text }
  const setPressed = (action, on) => {
    const btn = box.querySelector(`[data-reading-action="${action}"]`)
    if (btn) btn.setAttribute('aria-pressed', on ? 'true' : 'false')
  }
  setPressed('leading', state.wide)
  setPressed('notes', !state.notes)
  const speakBtn = box.querySelector('[data-reading-action="speak"]')
  if (speakBtn && !('speechSynthesis' in window)) {
    speakBtn.disabled = true
    speakBtn.title = '当前浏览器不支持朗读'
  }
  box.addEventListener('click', event => {
    const button = event.target.closest('[data-reading-action]')
    if (!button || !box.contains(button)) return
    const action = button.dataset.readingAction
    if (action === 'dec' || action === 'inc') {
      state.scale = Math.max(0, Math.min(SCALES.length - 1, state.scale + (action === 'inc' ? 1 : -1)))
      applyReader(doc, state)
      saveReader(state)
      announce(`字号已调整为 ${Math.round(SCALES[state.scale] * 100)}%`)
    } else if (action === 'leading') {
      state.wide = !state.wide
      setPressed('leading', state.wide)
      applyReader(doc, state)
      saveReader(state)
      announce(state.wide ? '已切换为宽行距' : '已恢复标准行距')
    } else if (action === 'notes') {
      state.notes = !state.notes
      setPressed('notes', !state.notes)
      applyReader(doc, state)
      saveReader(state)
      announce(state.notes ? '已显示注释' : '已隐藏注释')
    } else if (action === 'speak' && speakBtn) {
      if (!('speechSynthesis' in window)) return
      const speaking = button.getAttribute('aria-pressed') === 'true'
      stopSpeaking(button)
      if (speaking) {
        announce('已停止朗读')
        return
      }
      const body = doc.querySelector('.poem-body')
      if (!body) return
      const clone = body.cloneNode(true)
      clone.querySelectorAll('rt, rp').forEach(el => el.remove())
      const text = (clone.textContent || '').replace(/\s+/g, ' ').trim()
      if (!text) return
      try {
        const utter = new SpeechSynthesisUtterance(text)
        utter.lang = 'zh-CN'
        utter.rate = 0.85
        utter.onend = () => { stopSpeaking(button); announce('朗读结束') }
        utter.onerror = () => { stopSpeaking(button); announce('朗读已停止') }
        window.speechSynthesis.speak(utter)
        button.setAttribute('aria-pressed', 'true')
        button.textContent = '停止'
        announce('开始朗读正文')
      } catch (e) {
        stopSpeaking(button)
        announce('当前浏览器暂不支持朗读')
      }
    }
  })
}

const Layout = {
  setup() {
    const route = useRoute()
    const refresh = () => {
      nextTick(() => {
        fixSidebarA11y()
        setupPoemTools()
        bindLearning(document, 'k12')
      })
    }
    onMounted(() => { refresh(); setTimeout(refresh, 80) })
    watch(() => route.path, () => {
      const btn = document.querySelector('[data-reading-action="speak"][aria-pressed="true"]')
      if (btn) stopSpeaking(btn)
      refresh()
      setTimeout(refresh, 80)
    })
    return () => h(DefaultTheme.Layout, null, {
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