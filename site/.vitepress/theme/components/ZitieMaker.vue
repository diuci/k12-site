<script setup>
import { ref, computed, onMounted } from 'vue'
import { useData } from 'vitepress'

const { site } = useData()
const text = ref('床前明月光疑是地上霜')
const usePinyin = ref(true)
const cols = ref(10)
const style = ref('trace')
const pinyinMap = ref({})
const presets = ref([])
const loaded = ref(false)

const STYLES = [
  { id: 'trace', label: '描红' },
  { id: 'solid', label: '范字' },
  { id: 'blank', label: '空白' }
]

onMounted(async () => {
  const base = site.value.base || '/'
  try {
    const [py, ps] = await Promise.all([
      fetch(base + 'pinyin.json').then(r => (r.ok ? r.json() : {})),
      fetch(base + 'zitie-presets.json').then(r => (r.ok ? r.json() : []))
    ])
    pinyinMap.value = py || {}
    presets.value = Array.isArray(ps) ? ps : []
  } catch (e) {
    // 离线或请求失败时仍可生成不带拼音的字帖
  }
  loaded.value = true
})

const chars = computed(() => [...text.value].filter(ch => /[\u3400-\u9fff]/.test(ch)))
const rows = computed(() => {
  const out = []
  const n = Number(cols.value) || 10
  for (let i = 0; i < chars.value.length; i += n) out.push(chars.value.slice(i, i + n))
  return out
})
const perPage = computed(() => (usePinyin.value ? 8 : 10))
const pages = computed(() => {
  const out = []
  const n = perPage.value
  for (let i = 0; i < rows.value.length; i += n) out.push(rows.value.slice(i, i + n))
  return out.length ? out : [[]]
})
const totalCells = computed(() => chars.value.length)

function pinyinFor(ch) {
  return pinyinMap.value[ch] || ''
}

function applyPreset(event) {
  const idx = Number(event.target.value)
  if (Number.isInteger(idx) && presets.value[idx]) {
    text.value = presets.value[idx].text
    event.target.value = ''
  }
}

function clearText() {
  text.value = ''
}

function printSheet() {
  window.print()
}
</script>

<template>
  <div class="zitie-app">
    <div class="zitie-controls">
      <div class="zt-field zt-field-wide">
        <label for="zt-text">要练的字（只保留汉字，标点自动略去）</label>
        <textarea id="zt-text" v-model="text" rows="2" maxlength="160" placeholder="输入一句话，例如：读书破万卷下笔如有神"></textarea>
      </div>
      <div class="zt-field">
        <label for="zt-preset">或从名句里选一句</label>
        <select id="zt-preset" @change="applyPreset">
          <option value="">— 选择名句 —</option>
          <option v-for="(p, i) in presets" :key="i" :value="i">{{ p.label }}：{{ p.text }}</option>
        </select>
      </div>
      <div class="zt-row">
        <label class="zt-check" for="zt-pinyin"><input id="zt-pinyin" v-model="usePinyin" type="checkbox"> 带拼音</label>
        <label class="zt-inline" for="zt-cols">每行格数
          <select id="zt-cols" v-model.number="cols">
            <option :value="8">8 格</option>
            <option :value="10">10 格</option>
            <option :value="12">12 格</option>
          </select>
        </label>
        <div class="zt-styles" role="group" aria-label="字帖样式">
          <button v-for="s in STYLES" :key="s.id" type="button" class="chip" :class="{ on: style === s.id }" :aria-pressed="style === s.id" @click="style = s.id">{{ s.label }}</button>
        </div>
      </div>
      <div class="zt-actions">
        <button type="button" class="btn btn-p" @click="printSheet">打印字帖（A4）</button>
        <button type="button" class="btn btn-s" @click="clearText">清空重写</button>
        <span class="zt-count" aria-live="polite">共 {{ totalCells }} 个字 · {{ pages.length }} 页</span>
      </div>
    </div>

    <div v-if="totalCells === 0" class="zitie-empty">
      <p>还没有字可排。在上面输入汉字，或从名句里选一句。</p>
    </div>

    <div v-else class="zitie-sheets">
      <section v-for="(page, pi) in pages" :key="pi" class="zitie-sheet" :style="{ '--tz-cols': cols }">
        <header class="tz-sheet-head">
          <h2>田字格字帖</h2>
          <span>学语文 · {{ usePinyin ? '带拼音' : '无拼音' }} · {{ STYLES.find(s => s.id === style)?.label }} · 第 {{ pi + 1 }} / {{ pages.length }} 页</span>
        </header>
        <div class="tz-grid">
          <template v-for="(row, ri) in page" :key="ri">
            <div v-for="(ch, ci) in row" :key="ri + '-' + ci" class="tz-col">
              <div v-if="usePinyin" class="tz-py"><span>{{ pinyinFor(ch) }}</span></div>
              <div class="tz-cell">
                <span v-if="style !== 'blank'" class="tz-char" :class="style === 'trace' ? 'tz-trace' : 'tz-solid'">{{ ch }}</span>
              </div>
            </div>
          </template>
        </div>
        <footer class="tz-sheet-foot">
          <span>日期：__________</span>
          <span>姓名：__________</span>
          <span>评价：☆☆☆☆☆</span>
        </footer>
      </section>
    </div>

    <p class="zitie-tips">提示：点「打印字帖」后会按 A4 纸分页，请在打印对话框里把「边距」设为「无」或「默认」、「缩放」设为 100%。描红是浅灰字，适合直接描；空白格适合默写。</p>
  </div>
</template>