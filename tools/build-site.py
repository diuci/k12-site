#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 poems/*.md 转成 VitePress 站点页面。

单篇 .md 已经是「人读的文章」，但它缺少站点需要的东西：拼音、玩法标签、
面包屑导航。本脚本在不改动 poems/ 的前提下，生成 site/ 下的站点副本。

产出：
  site/.vitepress/catalog.json      篇目总目录（供筛选/搜索用）
  site/.vitepress/theme/*.css       样式（诗词排版、打印版）
  site/poems/<学段>/<册次>/<篇名>.md ← 站点页面
  site/index.md                首页（自动生成，含三轴筛选数据）
  site/print.md                    A4 打印版（全部篇目纯文本）

用法：
    python tools/build-site.py
"""

import json
import os
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from people_data import poet_slug, cipai_slug

ROOT = Path(os.environ.get('CONTENT_ROOT') or Path(__file__).resolve().parent.parent)
POEMS = ROOT / 'poems'
SITE = Path(__file__).resolve().parent.parent / 'site'
DATA = ROOT / 'data' / 'poems.json'
# 出处核对与台账：页底那句「这篇核对到什么程度」必须从这两份数据当场算，
# 写死在代码里的数字一定会过期——页脚那句「共 253 篇」就是这么烂掉的。
TSRC = ROOT / 'data' / 'text-sources.json'
LEDGER = ROOT / 'data' / 'ledger.json'
SRCHECK = ROOT / 'data' / 'source-check.json'

SITE_POEMS = SITE / 'poems'
# 册次列表页：site/vol/<学段>/<册次>.md
# 与单篇页面分开目录，侧栏分类项指向这里。
SITE_VOL = SITE / 'vol'

# 指南声明不收录的篇目：site/guide.md 明确写了秋瑾《满江红》因保护期未结束
# 不收录全文。内容仓那篇的 frontmatter 仍标着 license: public-domain，
# 但我们不在没有证据的情况下替它改许可，也不改内容仓——只在站点构建层剔除：
# 不生成篇目页，catalog.json / 背诵清单 / 打印版 / 册次页 / sitemap 自然同步。
# id 取自 poems/初中/九年级下册/满江红.md 的 frontmatter。
SITE_EXCLUDE_IDS = frozenset()  # 秋瑾《满江红》1907 年卒，保护期 1957 年底届满，2026-10-06 已更正为公版收录


def die(msg):
    print('[site] ERROR: ' + msg, file=sys.stderr)
    sys.exit(1)


# ---------------------------------------------------------------- 拼音
# 站点给孩子用，加拼音能显著降低阅读门槛。这里用「汉字 → 拼音」的小表，
# 只覆盖篇目里出现的字；查不到的留空（不报错），可后续补全。
#数据来源：GB/T 16159-2012《汉字拼音方案》常用字表
BT = chr(96)
PINYIN = {}


def load_pinyin():
    """从 data/pinyin.txt 读「汉字 拼音」对照表（每行一个），缺失则跳过。"""
    p = ROOT / 'data' / 'pinyin.txt'
    if not p.exists():
        return 0
    n = 0
    for line in p.read_text(encoding='utf-8').splitlines():
        parts = line.split()
        if len(parts) == 2 and len(parts[0]) == 1:
            PINYIN[parts[0]] = parts[1]
            n += 1
    return n


def with_pinyin(text):
    """给一行汉字加拼音（HTML ruby 注音）。查不到的字不注，留原样。"""
    if not PINYIN:
        return text
    out = []
    for ch in text:
        if ch in PINYIN:
            out.append('<ruby>%s<rp>（</rp><rt>%s</rt><rp>）</rp></ruby>'
                       % (ch, PINYIN[ch]))
        else:
            out.append(ch)
    return ''.join(out)


def body_html(text):
    """正文每一行自己包进 <p>，行与行之间不留空行。

    markdown-it 只在空行处结束一段原始 HTML。`<div class="poem-body">` 后面到第一个空行
    为止是原始 HTML——那些行直接挂在 div 上，吃 VitePress 默认的 16px；空行之后的每一联
    被当成普通段落包进 <p>，吃本站的 1.3rem。于是同一首诗「上两句小、后两句大」。
    整块自己包成 <p>、中间不留空行，整块就都是同一种结构、同一种字号。
    以 > 开头的行是考证说明（出处 / 收录判断），剥掉 > 包成 .fq，样式统一、明显不是正文。
    """
    out = []
    for raw in text.split(chr(10)):
        line = raw.strip()
        if not line:
            continue
        if line.startswith('>'):
            out.append('<p class="fq">%s</p>' % line.lstrip('>').strip())
        else:
            out.append('<p>%s</p>' % line)
    if not out:
        die('正文包成 <p> 之后是空的——这一页会生成出一个没有内容的正文块')
    return chr(10).join(out)


# ---------------------------------------------------------------- 解析
def with_pinyin_pair(simp, trad, where=''):
    """繁体行的注音按位置取自简体行。
    派生是逐字对应的（繁简表里每一条左右长度都相同，无一例外），
    所以繁体第 k 个字就是简体第 k 个字的那个字，拼音照它给。
    按行配：md 里正文行之间夹着空行，派生出来的行没有空行，整段比长度必然对不上。"""
    if not PINYIN:
        return trad
    NL = chr(10)          # 换行符写死在这里，免得补丁把转义弄反
    sl = [x for x in simp.split(NL) if x.strip()]
    out, si = [], 0
    for line in trad.split(NL):
        if not line.strip():
            out.append(line)
            continue
        if si >= len(sl):
            die('繁体注音配不上：%s 繁体比简体多出内容行' % where)
        s = sl[si]
        si += 1
        if len(s) != len(line):
            die('繁体注音配不上：%s 简体行「%s」%d 字，繁体行「%s」%d 字'
                % (where, s, len(s), line, len(line)))
        out.append(''.join('<ruby>%s<rp>（</rp><rt>%s</rt><rp>）</rp></ruby>' % (b, PINYIN[a])
                           if a in PINYIN else b for a, b in zip(s, line)))
    if si != len(sl):
        die('繁体注音配不上：%s 简体还有 %d 行没配上' % (where, len(sl) - si))
    return NL.join(out)


def parse_poem(md_path):
    """读单篇 md，拆出 frontmatter 各字段与正文各节。"""
    text = md_path.read_text(encoding='utf-8')
    parts = text.split('---', 2)
    if len(parts) < 3:
        die('%s: frontmatter 未闭合' % md_path.name)
    fm_text, body = parts[1], parts[2]

    fm = {}
    key = None
    for raw in fm_text.splitlines():
        if not raw.strip():
            continue
        m = re.match(r'^(\w+):\s*(.*)$', raw)
        if m:
            key = m.group(1)
            v = m.group(2).strip()
            fm[key] = parse_scalar(v)
        elif raw.lstrip().startswith('- ') and key:
            fm.setdefault(key, [])
            if isinstance(fm[key], list):
                fm[key].append(raw.lstrip()[2:].strip())

    # 正文按 H2 分节。注意两种结构：
    #   小学：H1 之后**没有** H2 包裹，正文直接跟在元信息引用行后
    #   初中/高中：正文包在「## 必背全文」/「## 必背名句」里
    # 所以 H1 之后、首个 H2 之前的内容也要收集，作为无标题的正文段。
    sections = {}
    cur = None
    buf = []
    seen_h1 = False

    def flush():
        # 必须判 strip() 之后的结果，不能只判 buf 非空。
        # 初中/高中结构里，H1 与首个 H2 之间隔着空行，于是 buf=['',''] 是「非空的」，
        # 但拼出来是空串——如果照样存进去，sections 里就会多出一个空的 '正文'。
        # 后面挑正文节时按插入顺序遍历，空的 '正文' 排在 '必背名句' 前面就被选中了，
        # 结果整页正文渲染成空 div（253 篇里有 148 篇中招）。
        if cur is not None and buf:
            t = '\n'.join(buf).strip()
            if t:
                sections[cur] = t

    for raw in body.splitlines():
        s = raw.strip()
        if s.startswith('# '):
            flush()
            cur, buf = None, []
            seen_h1 = True
            continue
        if not seen_h1:
            continue
        if s.startswith('## '):
            flush()
            cur = s[3:].strip()
            buf = []
            continue
        if s.startswith('>'):
            continue                    # 元信息引用行
        if cur is None:
            # 首个 H2 之前的内容 = 正文（小学结构）
            cur = '正文'
        buf.append(raw)
    flush()

    title_line = ''
    m = re.search(r'^#\s+(.+)$', body, re.M)
    if m:
        title_line = m.group(1).strip()

    return fm, sections, title_line


def parse_scalar(v):
    if v in ('null', '~', ''):
        return None
    if v == 'true':
        return True
    if v == 'false':
        return False
    if v.startswith('[') and v.endswith(']'):
        inner = v[1:-1].strip()
        if not inner:
            return []
        return [x.strip().strip('\'"') for x in inner.split(',')]
    if re.match(r'^-?\d+$', v):
        return int(v)
    if re.match(r'^-?\d+\.\d+$', v):
        return float(v)
    if v.startswith('{') and v.endswith('}'):
        out = {}
        for part in re.findall(r'(\w+):\s*([^,}]+)', v[1:-1]):
            out[part[0]] = part[1].strip().strip('\'"')
        return out
    return v


# ---------------------------------------------------------------- 渲染
RECITE_LABEL = {
    'full': '全文背诵',
    'section': '背诵段落',
    'line': '背诵名句',
    'none': '理解为主',
}

# 教材收录状态：内容仓 data/volume-findings.json 算出来的事实，站点必须显示出来。
# 「课标要背但教材没有这一课」是学生会踩的坑，藏着不说是坑学生。
TS_LABEL = {
    '统编教材未收（课标要求）': '教材未收 · 课标要背',
    '统编教材收的是同名另一篇': '教材同名不同篇',
    '统编教材收在别的课里': '教材收在别的课里',
    '统编教材收了一部分（课标要求更多）': '教材只收了一部分',
    # 内容仓新加的两档：不配标签，这一篇在页面上就是一片空白
    '统编教材收了（只有一条来源）': '教材收了 · 只核到一条来源',
    '统编教材里没找到这一课': '教材里没找到这一课',
    '课外名篇（扩展库）': '课外名篇 · 扩展库',
}
# 课标把它列在高中 40 首里，统编教材却把它放在小学/初中某一册。
# 仓里只有一份（挂在教材实际所在的那一册），站点必须在高考默写表里也列出来，并写明实际在哪一册。
STAGE_CROSS = {
    'shanjuqiuming': {
        'group': '诗词曲', 'no': 9,
        'note': '课标高中 40 首里的第 9 首；统编教材实际把它放在五年级上册第 21 课《古诗三首》。'
    },
    'chaotianzi': {
        'group': '诗词曲', 'no': 40,
        'note': '课标高中 40 首里的第 40 首；统编教材实际把它放在九年级下册第六单元「课外古诗词诵读」。'
    },
}

GK_GROUPS = [
    ('必修', '文言文 · 必修部分', '2023 年起'),
    ('选择性必修', '文言文 · 选择性必修部分', '2023 年起'),
    ('选修', '文言文 · 选修部分', '2026 年起新增'),
    ('诗词曲', '诗词曲', '2023 年起'),
]

TS_NOTE = {
    '统编教材未收（课标要求）': '课标要求背诵，但统编教材的课文目录里没有这一篇——按教材上课要自己补。',
    '统编教材收的是同名另一篇': '教材里有一篇同名课文，但那是另一篇内容；这一篇按课标收录。',
    '统编教材收在别的课里': '这一篇统编教材收了，只是篇名和课标不一样——按标题在目录里找不到，但课确实有。',
    '统编教材收了一部分（课标要求更多）': '统编教材收了这篇的一部分，课标要求的比教材收的多——缺的那部分照课标补，不许拿教材目录当「不用背」。',
    '统编教材收了（只有一条来源）': '统编教材的语文园地页里有这一篇，可我们只核到一条来源（第三方镜像目录）——「教材收了」这句话还没有第二条独立来源撑着，所以这里只登记、不当成已确认。',
    '统编教材里没找到这一课': '统编教材的课文目录、以及我们抽到的语文园地页里，都没找到这一篇；它也不在课标 135 篇里。这一句说的是「我们没找到」，不是「教材没有」——查过什么记在内容仓 data/absence-checks.json。',
    '课外名篇（扩展库）': '课外名篇，不属于统编教材课文，也不计入课标篇目；原文据维基文库公版合集，简注与简析为本站自产，作为课外拓展阅读。',
}


def ts_label_problems(statuses):
    """每一种教材收录状态都必须有标签和说明。
    配不上的那一篇，页面上什么都不显示——学生看到的是一片空白，比说错更难发现。"""
    out = []
    for st in statuses:
        if not st or st == '统编教材收录':
            continue
        if st not in TS_LABEL:
            out.append('状态「%s」没有标签（这一档在页面上等于不说）' % st)
        if st not in TS_NOTE:
            out.append('状态「%s」没有说明' % st)
    return out


def highlight_recite(text, recite_lines):
    """全文里，把要背的那几句标出来。

    按句子切，不按整行切：一篇文言文的整行里往往既有必背句也有不背的部分，
    整行标粗等于告诉学生「这段全背」，那是错的。
    """
    keys = []
    for ln in recite_lines:
        for part in re.split(r'[。！？；]', ln):
            k = re.sub(r'[^0-9A-Za-z\u4e00-\u9fff]', '', part)
            if len(k) >= 4:
                keys.append(k)
    if not keys:
        return text
    out = []
    for line in text.split('\n'):
        s = line.strip()
        if not s or s.startswith('>'):
            out.append(line)
            continue
        segs = []
        # 只在句末标点之后断，会把「惠子曰：『子非鱼，安知鱼之乐？』」整段一起标粗——
        # 「惠子曰」不是要背的内容，却被标成要背。引号开头也断一刀，说话人留在粗段外面。
        for part in re.split(r'(?<=[。！？；])(?!」|』)|(?<=[。！？；][」』])|(?=「)', s):
            # 【端正好】【滚绣毬】这类是曲牌名：是要背的内容之外的标签。
            # 连着正文一起算键，「【端正好】碧云天。」就对不上「碧云天，黄花地」，必背句会被漏标。
            k = re.sub(r'[^0-9A-Za-z\u4e00-\u9fff]', '', re.sub(r'【[^】]*】', '', part))
            # 三个方向都要试。只试 key in k 会漏一种写法：全文按句读断行（客至把「舍南舍北皆春水，」单独成行），
            # 这时整行的键比必背句的键短，它是必背句的一部分。
            if k and any(k == key or key in k or k in key for key in keys):
                segs.append('<b class="rh">%s</b>' % part)
            else:
                segs.append(part)
        out.append(''.join(segs))
    return '\n'.join(out)

STAGE_ORDER = ['小学', '初中', '高中', '课外']


# 这些节在别处已经渲染过了，通用块不能再渲染一遍。
RENDERED_ELSEWHERE = {'必背名句', '必背全文', '全文', '正文', '注释', '译文', '赏析', '玩法数据'}


def render_page(fm, sections, title_line, catalog_entry, trow=None, simp_sections=None):
    """生成单篇站点页面。trow 给了就是繁体版：正文与注释译文来自派生产物，
    界面词过同一台派生机；sections 传繁体文本，simp_sections 传对应的简体文本（只为注音）。"""
    sid = fm.get('id')
    title = fm.get('title')
    author = fm.get('author')
    dyn = fm.get('dynasty')
    form = fm.get('form')
    stage = fm.get('stage')
    volume = fm.get('volume')
    theme = fm.get('theme') or []
    tech = fm.get('technique') or []
    recite = fm.get('recite')

    T = trow is not None
    lab = (trow.get('labels_trad') or {}) if T else {}

    def u(s):
        # v4 起仅简体：trow 恒为 None（繁体页生成已下线），直通原文
        return s

    def lg(k, d=None):
        v = lab.get(k)
        return v if v is not None else (d if d is not None else fm.get(k))

    theme_show = lab.get('theme') or theme
    tech_show = lab.get('technique') or tech
    ptitle = lg('title', title)

    L = []
    L.append('---')
    L.append('title: %s' % ptitle)
    L.append('description: %s · %s · %s' % (lg('author', author), lg('dynasty', dyn), ptitle))
    L.append('outline: [2, 3]')
    L.append('---')
    L.append('')

    # ---- 题头信息卡
    L.append('<div class="poem-head">')
    L.append('  <h1 class="poem-title">%s</h1>' % ptitle)
    L.append('  <div class="poem-meta">')
    L.append('    <span class="m-author">%s</span>' % lg('author', author))
    L.append('    <span class="m-dyn">%s</span>' % lg('dynasty', dyn))
    L.append('    <span class="m-form">%s</span>' % lg('form', form))
    L.append('    <span class="m-stage">%s</span>' % lg('stage', stage))
    L.append('    <span class="m-vol">%s</span>' % lg('volume', volume))
    L.append('  </div>')
    ts = fm.get('textbookStatus')
    # 标签区：背诵要求（若有）+ 教材收录状态 + 主题 + 手法，任一存在就渲染
    if recite or theme or tech or TS_LABEL.get(ts):
        L.append('  <div class="poem-tags">')
        if recite:
            rec_label = '全文诵读' if fm.get('collection') == 'extension' and recite == 'full' else RECITE_LABEL.get(recite, recite)
            L.append('    <span class="tag tag-recite">%s</span>' % u(rec_label))
        for t in theme_show:
            L.append('    <span class="tag">%s</span>' % t)
        for t in tech_show:
            L.append('    <span class="tag tag-tech">%s</span>' % t)
        if TS_LABEL.get(ts):
            L.append('    <span class="tag tag-tb">%s</span>' % u(TS_LABEL[ts]))
        L.append('  </div>')
    L.append('</div>')
    L.append('')

    # ---- 阅读工具：字号 / 行距 / 注释 / 朗读 / 收藏（由主题脚本驱动，纯本地） ----
    fav_obj = {
        'type': 'poem',
        'id': sid,
        'title': ptitle,
        'url': catalog_entry.get('url') or '',
        'sub': '%s · %s' % (author or '', dyn or ''),
    }
    fav_attr = json.dumps(fav_obj, ensure_ascii=False).replace("'", '&#39;')
    L.append('<div class="poem-tools dc-toolbar" role="group" aria-label="阅读工具" data-poem-tools>')
    L.append('  <button type="button" class="dc-btn-soft" data-reading-action="dec" aria-label="A- 减小字号" title="减小字号">A-</button>')
    L.append('  <button type="button" class="dc-btn-soft" data-reading-action="inc" aria-label="A+ 增大字号" title="增大字号">A+</button>')
    L.append('  <button type="button" class="dc-btn-soft" data-reading-action="leading" aria-pressed="false" title="切换行距">行距</button>')
    L.append('  <button type="button" class="dc-btn-soft" data-reading-action="notes" aria-pressed="false" title="显示或隐藏注释">注释</button>')
    if not T:
        L.append('  <button type="button" class="dc-btn-soft" data-reading-action="speak" aria-pressed="false" title="朗读正文">朗读</button>')
    L.append('  <button type="button" class="dc-btn-soft dc-fav-btn" data-dc-fav=\'%s\' aria-pressed="false" title="收藏这一篇">收藏</button>' % fav_attr)
    L.append('  <button type="button" class="dc-btn-soft dc-fav-btn" data-dc-review=\'%s\' data-dc-review-text aria-pressed="false" title="加入复习队列">要复习</button>' % fav_attr)
    L.append('  <span class="dc-sr-only" role="status" aria-live="polite" data-reading-status></span>')
    L.append('</div>')
    L.append('')

    # ---- 繁简切换：每一篇都双向可达，切换不换内容，只换字形 ----
    other = catalog_entry.get('url') if T else catalog_entry.get('urlTrad')
    if other:
        L.append('<div class="script-switch">')
        L.append('  <a class="ss-link" href="%s">%s</a>'
                 % (other, u('繁體版') if not T else u('简体版')))
        L.append('  <span class="ss-note">%s</span>' % (u('同一份内容，另一种字形') if not T else '同一份內容，另一種字形'))
        L.append('</div>')
        L.append('')

    # ---- 正文（必背全文/名句，或小学的无标题正文）
    main_key = None
    for k in sections:
        # 顺带再挡一次：宁可挑一个真有内容的节，也不要挑到空节。
        if (k.startswith('必背') or k == '正文') and sections.get(k, '').strip():
            main_key = k
            break
    if main_key is None:
        # 兜底：小学以外偶尔有不叫「必背*」的正文节名，宁可取第一个有内容的节
        for k, v in sections.items():
            if v.strip() and k not in ('注释', '译文', '赏析', '玩法数据'):
                main_key = k
                break
    if main_key and not sections[main_key].strip():
        raise SystemExit('[build-site] %s：正文节「%s」是空的，生成出来会是一个空 div' % (rel, main_key))
    if main_key:
        L.append('<div class="poem-body">')
        if T:
            L.append(body_html(with_pinyin_pair((simp_sections or {}).get(main_key, ''), sections[main_key],
                                      '%s·正文' % title)))
        else:
            L.append(body_html(with_pinyin(sections[main_key])))
        L.append('</div>')
        L.append('')

    # ---- 全文：仓里收全了的篇目，把整篇也放出来，并标出其中要背的那几句
    full_txt = (sections.get('全文') or sections.get('必背全文') or '').strip()
    if full_txt and main_key and full_txt != sections.get(main_key, '').strip():
        recite_lines = [x.strip() for x in sections.get(main_key, '').split('\n') if x.strip()]
        L.append('<div class="poem-full">')
        L.append('  <h2 class="full-h">%s<span class="full-sub">%s</span></h2>'
                 % (u('全文'), u('加粗的是要背的部分')))
        L.append('  <div class="full-body">')
        L.append(body_html(highlight_recite(full_txt, recite_lines)))
        L.append('  </div>')
        L.append('</div>')
        L.append('')

    # ---- 教材收录状态说明
    if TS_NOTE.get(ts):
        covered = fm.get('textbookCoveredBy')
        note = u(TS_NOTE[ts])
        if covered:
            note += u('它在教材里的这些课：') + (u(covered) if T else covered) + u('。')
        L.append('<p class="tb-note">%s</p>' % note)
        L.append('')

    # ---- 高考默写范围：属不属于默写范围、属哪一组、哪一年开始考
    cross = STAGE_CROSS.get(sid)
    gk_group = catalog_entry.get('gaokaoGroup') or (cross or {}).get('group')
    if gk_group:
        gk_no = catalog_entry.get('gaokaoNo') or (cross or {}).get('no')
        gk_since = catalog_entry.get('gaokaoSince') or 2023
        gk_name = {g: n for g, n, _ in GK_GROUPS}.get(gk_group, gk_group)
        L.append('<p class="gk-note">%s</p>'
                 % (u('高考默写范围 · {g} · 第 {n} 篇 · {y} 年起考')
                    .format(g=u(gk_name), n=gk_no, y=gk_since)))
        L.append('')
    if cross:
        L.append('<p class="tb-note">%s</p>'
                 % (u(cross['note'])
                    + u(' 仓里只有一份，挂在教材实际所在的那一册，不重复挂到高中。')))
        L.append('')

    # ---- 注释 / 译文 / 赏析
    plain = {
        '注释': 'note', '译文': 'trans', '赏析': 'appr',
    }
    for sec, css in plain.items():
        body_txt = sections.get(sec, '')
        if not body_txt:
            continue
        if '待补' in body_txt and len(body_txt.strip()) < 40:
            L.append('<div class="pending">')
            L.append('  <h2>%s</h2>' % sec)
            L.append('  <p class="pending-note">%s 正在编写中</p>' % sec)
            L.append('</div>')
            continue
        L.append('<div class="poem-%s%s">' % (css, ' poem-notes' if css == 'note' else ''))
        L.append('<h2>%s</h2>' % u(sec))
        L.append('')

        L.append(body_txt)
        L.append('</div>')
        L.append('')
    # ---- 收录范围 / 异文：版本与教材差异的考证，必须让学生看得到
    shown = set()
    for sec, css in (('收录范围', 'scope'), ('异文', 'variant')):
        body_txt = sections.get(sec, '')
        if not body_txt.strip():
            continue
        shown.add(sec)
        L.append('<div class="poem-%s">' % css)
        L.append('<h2>%s</h2>' % u(sec))
        L.append('')
        if sec == '异文':
            # 默认口径要写在页面上，不能只在文档里：237 条异文没有「取舍」，不是漏写，
            # 是默认就不改正文。（这个默认有护栏核对：内容仓 check-variant-defaults.py。）
            L.append('> %s' % u('默认：下面只登记别的版本怎么写，**仓内正文不改**，用字以统编教材与来源页主文为准。'))
            L.append('> %s' % u('写了「取舍」的条目，才是这一处真做过选择。'))
            L.append('')
        L.append(body_txt)
        L.append('</div>')
        L.append('')
    # 仓里写了的小节，站点一个都不许漏。之前「考点 / 旧文本裁定 / 出处核对 / 教材所选四章 /
    # 收录范围（第六段…）」这些节在仓里存在、页面上却完全看不见——考证写在只有 git 里能看到的
    # 文件里，等于没写。剩下的节一律按通用块渲染，不再靠一份名单去猜。
    for sec, body in sections.items():
        if sec in shown or sec in RENDERED_ELSEWHERE or not body.strip():
            continue
        shown.add(sec)
        L.append('<div class="poem-note">')
        L.append('<h2>%s</h2>' % u(sec))
        L.append('')
        L.append(body)
        L.append('</div>')
        L.append('')

    # ---- 玩法数据
    game = sections.get('玩法数据', '')
    if game and not T:        # 玩法数据是给游戏用的机器数据，不在页面上摆两份
        L.append('<div class="poem-game">')
        L.append('<h2>玩法数据</h2>')
        L.append('')
        L.append(game)
        L.append('</div>')

    # ---- 出处核对：没对上的句子逐句写明页里怎么写的、差在哪（内容仓生成，站点只搬）
    sc = _sc_map().get(sid)
    if sc and sc.get('items'):
        L.append('<div class="poem-sourcecheck">')
        L.append('<h2>%s</h2>' % u('出处核对'))
        L.append('')
        # 来源页与仓内正文不是同一文本的篇目：逐句对不上是「来源页是另一部书」，不是正文没核过。
        # 这一条必须当场写出来，别让读者把「0 句对上」读成「这篇没核过」。
        _diff_text = {
            'hongmenyan': '这一篇在维基文库的来源页是《三字鉴》（三字格式讲鸿门宴的故事），不是《史记·项羽本纪》。逐句对不上是因为来源页不是同一本书，不是正文没核过。仓内正文照《史记》排、识典《史记》卷七核对过，详见上方「异文」节。',
            'suwuzhuan': '这一篇在维基文库的来源页是《前汉纪·孝昭皇帝纪》（另一部史书里较短的苏武事迹），不是《汉书·李广苏建传》。逐句只对 9 句是同一原因。仓内正文照《汉书》排、识典《汉书》卷五十四核对过，详见上方「异文」节。',
        }
        if sid in _diff_text:
            L.append('> %s' % u(_diff_text[sid]))
            L.append('')
        L.append(u('正文 {l} 句里 {h} 句逐句对上了独立来源页。没对上的 {m} 句，逐句写明页里怎么写的、差在哪：')
                 .format(l=sc['lines'], h=sc['hit'], m=len(sc['items'])))
        if T:
            L.append('')
            L.append('> %s' % u('下面的引文保持简体：这一节比的是简体正文与来源页，不是繁体排版。'))
        L.append('')
        for it in sc['items']:
            L.append('- %s%s%s —— **%s** %s' % (BT, it['line'], BT, it['grade'], it['note']))
        L.append('')
        L.append(u('来源页：{p}').format(p=sc['page']))
        L.append('')
        L.append(u('（A 只差写法：同一个字的另一种写法；B 页里写作别的样子：版本差异；C 页里没找到。）'))
        L.append('</div>')
        L.append('')

    # ---- 学语文互链：相关修辞卡片 + 本诗进名句索引的句子
    rel_html = poem_related_html(sid, title, tech_show, '\n'.join(sections.values()), (catalog_entry or {}).get('author') or '', (catalog_entry or {}).get('theme') or [])
    if rel_html:
        L.append(rel_html.rstrip())
        L.append('')

    # ---- 页底核对状态：这一句是「我们核对到什么程度」，不是装饰
    L.append('<div class="poem-check">')
    L.append('  <span class="pc-text">%s</span>' % check_note(sid, trad=T, fm=fm))
    L.append('  <a class="pc-link" href="%s">%s</a>'
             % ('/trad/' if T else '/accuracy', u('我们是怎么核对的、可能错在哪')))
    L.append('</div>')

    L.append('<div class="poem-foot">')
    L.append('  <a class="back" href="%s">%s</a>' % ('/trad/' if T else '/', u('← 返回总览')))
    L.append('  <span class="src">%s%s ｜ %s%s%s</span>'
             % (u('来源：'), u(fm.get('source', '')), u('许可：'), u(fm.get('license', '')),
                (' ｜ <a href="%s" rel="noopener" target="_blank">公版来源页</a>' % esc(fm.get('sourceUrl')))
                if fm.get('sourceUrl') else ''))
    L.append('</div>')

    return '\n'.join(L) + '\n'


# ---------------------------------------------------------------- 出处核对状态
_SRC = None
_LED = None


def _src_map():
    global _SRC
    if _SRC is None:
        _SRC = {}
        if TSRC.exists():
            for r in json.loads(TSRC.read_text(encoding='utf-8')).get('results', []):
                _SRC[r['id']] = r
    return _SRC


def _led_map():
    global _LED
    if _LED is None:
        _LED = {}
        if LEDGER.exists():
            for r in json.loads(LEDGER.read_text(encoding='utf-8')).get('rows', []):
                _LED[r['id']] = r
    return _LED


def check_status(pid):
    """这篇的出处核对落在哪一档：full / partial / none / nopage / norec。

    nopage 与 norec 是两回事：前者是内容仓搜过、这本集子在维基文库确实没有正文页，
    后者是我们压根没核。混成一档，页底就会把「没核」写成「核过没有」。"""
    r = _src_map().get(pid)
    if not r:
        return 'norec', 0, 0
    if r.get('no_page'):
        return 'nopage', 0, int(r.get('lines') or 0)
    if not r.get('page'):
        return 'norec', 0, 0
    lines, hit = int(r.get('lines') or 0), int(r.get('hit') or 0)
    if lines and hit == lines:
        return 'full', hit, lines
    if hit:
        return 'partial', hit, lines
    return 'none', hit, lines


def check_note(pid, trad=False, fm=None):
    """页底那一句：本篇核对到什么程度。诚实优先——没核到就说没核到。"""
    u = lambda s: s  # noqa: E731  v4 起仅简体，trad 参数保留签名兼容
    if fm and (fm.get('textbookStatus') == '课外名篇（扩展库）' or fm.get('collection') == 'extension'):
        return u('本篇属课外名篇扩展库：原文据维基文库公版合集录入，简注与简析为本站自产；不作为统编教材篇目，也不计入课标统计。')
    kind, hit, lines = check_status(pid)
    if kind == 'full':
        head = u('正文 {l} 句逐句对上了独立来源页').format(l=lines)
    elif kind == 'partial':
        head = u('正文 {l} 句里 {h} 句对上了独立来源页，差的那几句本页「出处核对」一节逐句写了原因').format(l=lines, h=hit)
    elif kind == 'none':
        head = u('正文没能在独立来源页里对上，本页「出处核对」一节逐句写了原因')
    elif kind == 'nopage':
        head = u('仓内核过：这本集子在维基文库没有正文页，本页「出处核对」一节写明了搜过哪些句子')
    else:
        head = u('这篇没有出处核对记录')
    row = _led_map().get(pid) or {}
    ve, vs = int(row.get('variantEntries') or 0), int(row.get('variantWithSource') or 0)
    if ve:
        head += u('；异文 {v} 处，其中 {s} 处写了出处').format(v=ve, s=vs)
    return head + u('。背诵与用字以教材和老师的要求为准。')


def _sc_map():
    """内容仓的逐句核对明细：id -> 没对上的句子清单。站点只搬这份，不自己判。"""
    if not SRCHECK.exists():
        return {}
    d = json.loads(SRCHECK.read_text(encoding='utf-8'))
    return {r['id']: r for r in d.get('rows', [])}


def src_generated():
    """这一轮核对是哪天跑的、覆盖到哪一步——从数据文件本身读，不写死。"""
    try:
        d = json.loads(TSRC.read_text(encoding='utf-8'))
    except Exception:
        return '（读不到核对记录）'
    return str(d.get('generated') or '（没有日期）')


def source_check_body():
    """内容仓 tools/build-source-check.py 生成的逐句明细，原样搬进站点。
       站点不重写这份内容，也不自己数——只搬运，搬不到就明说搬不到。"""
    f = ROOT / 'docs' / 'source-check.md'
    if not f.exists():
        return '（这一份明细没生成：内容仓缺 docs/source-check.md）'
    out = []
    for line in f.read_text(encoding='utf-8').split('\n'):
        if line.startswith('# 出处核对') or line.startswith('> 这一页由') or line.startswith('> 数据来自'):
            continue
        out.append(line)
    return '\n'.join(out).strip()


# 档名与台账共用一份：台账加一档（比如「核过没有正文页」），这边必须跟着多一档。
# 写死四档的写法，会在台账加档后少算一档——然后这道检查一直「通过」。
CHECK_BUCKETS = [('full', '逐句全对上'), ('partial', '部分对上'), ('none', '一句都对不上'),
                 ('nopage', '核过没有正文页'), ('norec', '没有核对记录')]


def check_counts():
    """全站各档计数——必须和台账逐档一致，不一致就直接报错，不许静默显示旧数字。"""
    c = {k: 0 for k, _ in CHECK_BUCKETS}
    for pid in _src_map():
        kind = check_status(pid)[0]
        if kind not in c:
            die('站点算出了台账里没有的核对档「%s」：%s' % (kind, pid))
        c[kind] += 1
    g = {}
    if LEDGER.exists():
        g = json.loads(LEDGER.read_text(encoding='utf-8')).get('summary', {}).get('gapCounts', {})
    # 台账里有什么档就比什么档：台账加一档这边不认、或者台账少一档（旧的），都必须对不上。
    led = {k.split('·', 1)[1]: g[k] for k in g if k.startswith('出处核对·')}
    if led:
        mine = {name: c[k] for k, name in CHECK_BUCKETS}
        if mine != led:
            die('站点算出的出处核对 %s 与台账 %s 对不上——台账没重建，或者台账加了一档这边不认？'
                % (sorted(mine.items()), sorted(led.items())))
    return c, g


# ---------------------------------------------------------------- 主流程
def esc(s):
    return (str(s if s is not None else '')
            .replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))


def render_volume_page(stage, volume, entries, trad=False):
    """生成册次列表页：列出该册全部篇目。

    侧栏的「小学 / 一年级上册」这类分类必须先落到列表页，
    再由用户挑具体篇目；否则点进去直接就是一首诗。
    """
    T = trad
    rows = {}

    def u(s):
        # v4 起仅简体：trad 恒为 False（繁体页生成已下线），直通原文
        return s

    def lab(eid, k, d):
        if not T:
            return d
        return ((rows.get(eid) or {}).get('labels_trad') or {}).get(k) or d

    is_ext = stage == '课外'
    L = ['---',
         'title: %s · %s' % (lab(entries[0]['id'], 'volume', volume),
                             lab(entries[0]['id'], 'stage', stage)),
         'description: %s' % (u('课外名篇 · {v} 全部 {n} 篇扩展阅读，原文据公版合集，逐篇注明来源。').format(v=volume, n=len(entries))
                              if is_ext else u('{a}{b} 全部 {n} 篇古诗文，含原文、注释、译文与赏析。').format(
                                  a=lab(entries[0]['id'], 'stage', stage), b=lab(entries[0]['id'], 'volume', volume), n=len(entries))),
         'sidebar: false',
         'aside: false',
         '---',
         '']

    L.append('<div class="hero vol-hero">')
    L.append('  <div class="wrap-alt">')
    L.append('    <nav class="crumbs" aria-label="%s">' % u('面包屑'))
    L.append('      <a href="%s">%s</a>' % ('/trad/' if T else '/', u('总览')))
    L.append('      <span class="sep">/</span>')
    L.append('      <span class="cur">%s</span>' % lab(entries[0]['id'], 'volume', volume))
    L.append('    </nav>')
    L.append('    <span class="eyebrow"><span class="dot"></span>%s · %s %d %s</span>'
             % (lab(entries[0]['id'], 'stage', stage), u('全部'), len(entries), u('篇')))
    L.append('    <h1>%s</h1>' % lab(entries[0]['id'], 'volume', volume))
    L.append('    <p class="hero-sub">%s</p>'
             % (u('这一类的 {n} 篇课外名篇都在下面，供课外拓展阅读，不按教材册次。').format(n=len(entries))
                if is_ext else u('这一册的{n} 篇都在下面，按教材顺序排。').format(n=len(entries))))
    L.append('  </div>')
    L.append('</div>')
    L.append('')
    L.append('<div class="wrap-alt">')
    L.append('  <div class="grid vol-grid" id="vol-grid">')
    for e in entries:
        badge = ('全文诵读' if stage == '课外' and e.get('recite') == 'full'
                 else RECITE_LABEL.get(e['recite'], '')
                 if e.get('recite') and e['recite'] != 'none' else '')
        badge_html = ('<span class="badge badge-recite">%s</span>' % u(badge)) if badge else ''
        L.append('    <a class="card" href="%s">' % (e.get('urlTrad') if T else e['url']))
        L.append('      <div class="card-t">%s%s</div>'
                 % (lab(e['id'], 'title', e['title']), badge_html))
        L.append('      <div class="card-a">%s · %s</div>'
                 % (lab(e['id'], 'author', e.get('author') or ''),
                    lab(e['id'], 'dynasty', e.get('dynasty') or '')))
        card_line = e.get('lines')
        if T:
            tl = (rows.get(e['id']) or {}).get('lines_trad') or []
            card_line = re.sub(r'<[^>]+>', '', tl[0])[:40] if tl else ''
        if card_line:
            L.append('      <div class="card-l">%s</div>' % card_line)
        L.append('      <div class="card-g">%s</div>' % lab(e['id'], 'volume', volume))
        L.append('    </a>')
    L.append('  </div>')
    L.append('  <p class="count" style="margin-top:24px">')
    L.append('    %s %d %s · <a href="%s">%s</a>'
             % (u('共'), len(entries), u('篇'), '/trad/' if T else '/', u('返回总览')))
    L.append('  </p>')
    L.append('</div>')
    L.append('')
    return '\n'.join(L)


def render_gaokao_page(catalog):
    """高考默写范围一页：72 篇按课标的四组排出来。

    这张表必须存在，因为「2025 及以前考 60 篇、2026 起考 72 篇」这件事
    只写在内容仓的 docs 里，学生看不到；看不到就会按错的篇数准备。
    """
    items = [e for e in catalog if e.get('gaokaoGroup')]
    if not items:
        die('没有任何一篇带高考默写分组，gaokao 页会是空的')
    L = ['---', 'title: 高考默写范围', 'description: 课标要求的 72 篇默写范围，按四组排列', '---', '']
    L.append('')
    L.append('<div class="hero vol-hero">')
    L.append('  <div class="wrap-alt">')
    L.append('    <nav class="crumbs" aria-label="面包屑">')
    L.append('      <a href="/">总览</a><span class="sep">/</span><span class="cur">高考默写范围</span>')
    L.append('    </nav>')
    L.append('    <span class="eyebrow"><span class="dot"></span>课标 2017 · 默写篇目</span>')
    L.append('    <h1>高考默写范围</h1>')
    L.append('    <p class="hero-sub">文言文 <b>32</b> 篇 + 诗词曲 <b>40</b> 首，共 <b>72</b> 篇。</p>')
    L.append('  </div>')
    L.append('</div>')
    L.append('')
    L.append('<div class="wrap-alt">')
    L.append('  <div class="gk-rule">')
    L.append('    <p><b>2025 及以前：60 篇。</b>必修 10 + 选择性必修 10 + 诗词曲 40。</p>')
    L.append('    <p><b>2026 年起：72 篇。</b>在这 60 篇之外，新增文言文选修部分 12 篇。</p>')
    L.append('    <p>每一篇都标了哪一年开始考。按 60 篇准备、却考到 2026 新增的 12 篇，是这一页要防的错。</p>')
    L.append('  </div>')
    L.append('')
    for group, label, since_note in GK_GROUPS:
        rows = sorted([e for e in items if e['gaokaoGroup'] == group],
                      key=lambda x: (x.get('gaokaoNo') or 999, x['title']))
        if not rows:
            continue
        L.append('  <h2 class="gk-h">%s<span class="gk-sub">%d 篇 · %s</span></h2>' % (label, len(rows), since_note))
        L.append('  <ol class="gk-list">')
        for e in rows:
            L.append('    <li class="gk-item">')
            L.append('      <span class="gk-no">%s</span>' % (e.get('gaokaoNo') or '—'))
            L.append('      <a class="gk-t" href="%s">%s</a>' % (e['url'], esc(e['title'])))
            L.append('      <span class="gk-a">%s · %s</span>' % (esc(e.get('author') or ''), esc(e.get('dynasty') or '')))
            L.append('      <span class="gk-v">%s</span>' % esc(e.get('volume') or ''))
            if e.get('gaokaoSince') and e['gaokaoSince'] > 2023:
                L.append('      <span class="gk-since">%d 起</span>' % e['gaokaoSince'])
            if e['id'] in STAGE_CROSS:
                L.append('      <span class="gk-cross">%s</span>' % esc(STAGE_CROSS[e['id']]['note']))
            L.append('    </li>')
        L.append('  </ol>')
    L.append('')
    L.append('  <p class="count">共 %d 篇 · <a href="/">返回总览</a></p>' % len(items))
    L.append('</div>')
    L.append('')
    return '\n'.join(L)


# ---------------------------------------------------------------- 准确性与免责一页
def render_accuracy_page():
    return """---
title: 内容准确性与免责
---

<meta http-equiv="refresh" content="0; url=https://diuci.com/legal/#accuracy">

# 准确性说明已统一到主站

全站准确性、AS IS 与二次使用边界集中在 [主站法律中心](https://diuci.com/legal/#accuracy)。
"""


def render_home(catalog):
    template = (Path(__file__).resolve().parent / 'home.template.md').read_text(encoding='utf-8')
    counts = {stage: sum(1 for item in catalog if item['stage'] == stage) for stage in STAGE_ORDER}
    values = {
        'TOTAL': len(catalog),
        'PRIMARY': counts['小学'],
        'JUNIOR': counts['初中'],
        'HIGH': counts['高中'],
        'EXTRA': counts['课外'],
        'INCLASS': len(catalog) - counts['课外'],
        'RHETORIC_COUNT': len(_RHET_CARDS),
        'SHENGLV_COUNT': _SHENGLV_N,
        'MINGJU_COUNT': sum(len(v) for v in _MJ_BY_POEM.values()),
        'WENYAN_COUNT': len(_WENYAN),
        'GRAMMAR_COUNT': len(_GRAMMAR),
        'ZIBIAN_COUNT': len(_ZIBIAN),
        'JIEQI_COUNT': len(_JIEQI),
    }
    for key, value in values.items():
        template = template.replace('{{' + key + '}}', str(value))
    return template


# ---------------------------------------------------------------- 学语文新栏目（阶段 2）
RHETORIC_JSON = ROOT / 'data' / 'rhetoric.json'
SHENGLV_JSON = ROOT / 'data' / 'shenglv.json'
MINGJU_JSON = ROOT / 'data' / 'mingju.json'
WENYAN_JSON = ROOT / 'data' / 'wenyan.json'
GRAMMAR_JSON = ROOT / 'data' / 'grammar.json'
ZIBIAN_JSON = ROOT / 'data' / 'zibian.json'
JIEQI_JSON = ROOT / 'data' / 'jieqi.json'
SITE_RHETORIC = SITE / 'rhetoric'
SITE_SHENGLV = SITE / 'shenglv'
SITE_WENYAN = SITE / 'wenyan'
SITE_GRAMMAR = SITE / 'grammar'
SITE_ZIBIAN = SITE / 'zibian'
SITE_JIEQI = SITE / 'jieqi'

_RHET_CARDS = []
_MJ_BY_POEM = {}
_SHENGLV_N = 0
_WENYAN = []
_GRAMMAR = []
_ZIBIAN = []
_JIEQI = []
_WY_BY_POEM = {}
_GUSHI_BY_AUTHOR = {}

GRADE_CN = {'1': '一', '2': '二', '3': '三', '4': '四', '5': '五', '6': '六', '7': '七', '8': '八', '9': '九'}


def grade_label(card):
    g = str(card.get('grade') or '').strip()
    if not g:
        return ''
    if '年级' in g:
        return g
    return '%s年级' % GRADE_CN.get(g, g)


def plain_md(text):
    """去掉 markdown 行内标记，留作卡片摘要。"""
    s = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text or '')
    s = re.sub(r'[*`_>#]', '', s)
    return re.sub(r'\s+', ' ', s).strip()


def card_blurb(card):
    body = card.get('body') or ''
    # 优先取第一段「什么是……」的正文定义，而不是导语引用或版权说明
    m = re.search(r'^##\s+[^\n]*$([\s\S]*?)(?=^##\s|\Z)', body, re.M)
    if m:
        for line in m.group(1).splitlines():
            s = line.strip()
            if not s or s.startswith(('#', '>', '|', '---', '- ', '* ', '+ ')):
                continue
            return plain_md(s)[:76]
    for line in body.splitlines():
        s = line.strip()
        if not s or s.startswith(('#', '>', '|', '---')):
            continue
        return plain_md(s)[:76]
    return ''


def strip_first_h1(body, title):
    """去掉正文开头重复的 # 标题与紧随其后的 > 导语（页头已经展示过）。"""
    lines = (body or '').splitlines()
    out, removed, header_zone = [], False, True
    for line in lines:
        s = line.strip()
        if not removed and s == '# ' + title:
            removed = True
            continue
        if header_zone:
            if not s or s.startswith('>'):
                continue
            header_zone = False
        out.append(line)
    return '\n'.join(out).strip()


def render_rhetoric_list(cards):
    stages = [s for s in STAGE_ORDER if any(c.get('stage') == s for c in cards)]
    stage_names = '、'.join(stages)
    L = ['---', 'title: 修辞卡片',
         'description: 小学到初中高中 %d 张修辞卡片，讲清比喻、拟人、通感、互文等修辞格，配公版诗文例句。' % len(cards),
         '---', '']
    L.append('<div class="hero vol-hero xue-hero">')
    L.append('  <div class="wrap-alt">')
    L.append('    <nav class="crumbs" aria-label="面包屑"><a href="/">总览</a><span class="sep">/</span><span class="cur">修辞卡片</span></nav>')
    L.append('    <span class="eyebrow"><span class="dot"></span>学语文 · 修辞格 · %s</span>' % esc(stage_names))
    L.append('    <h1>修辞卡片</h1>')
    L.append('    <p class="hero-sub">把比喻、拟人、互文这些名字讲明白：是什么、诗文里怎么用、哪里容易错。共 <b>%d</b> 张。</p>' % len(cards))
    L.append('  </div>')
    L.append('</div>')
    L.append('')
    L.append('<div class="wrap-alt xue-list">')
    L.append('  <div class="filters xue-filter">')
    L.append('    <h2>按学段筛选</h2>')
    L.append('    <div class="chips" id="rhetoric-chips" role="group" aria-label="按学段筛选修辞卡片">')
    L.append('      <button type="button" class="chip on" data-stage="" aria-pressed="true">全部</button>')
    for st in stages:
        L.append('      <button type="button" class="chip" data-stage="%s" aria-pressed="false">%s</button>' % (esc(st), esc(st)))
    L.append('    </div>')
    L.append('    <p class="count" id="rhetoric-count" aria-live="polite">共 %d 张</p>' % len(cards))
    L.append('  </div>')
    L.append('  <div class="grid xue-grid" id="rhetoric-grid">')
    order = {s: i for i, s in enumerate(STAGE_ORDER)}
    for c in sorted(cards, key=lambda x: (order.get(x.get('stage'), 9), str(x.get('grade') or ''), x.get('title') or '')):
        blurb = card_blurb(c)
        gl = grade_label(c)
        meta = ' · '.join(x for x in [c.get('stage'), gl, c.get('category')] if x)
        L.append('    <a class="card rhetoric-card" data-stage="%s" href="/rhetoric/%s">' % (esc(c.get('stage') or ''), esc(c.get('id'))))
        L.append('      <div class="card-t">%s</div>' % esc(c.get('title')))
        L.append('      <div class="card-a">%s</div>' % esc(meta))
        if blurb:
            L.append('      <div class="card-l xue-blurb">%s</div>' % esc(blurb[:64]))
        L.append('      <div class="card-g">读卡片 →</div>')
        L.append('    </a>')
    L.append('  </div>')
    L.append('</div>')
    L.append('')
    L.append('<script setup>')
    L.append("import { onMounted } from 'vue'")
    L.append('onMounted(() => {')
    L.append("  const box = document.getElementById('rhetoric-grid')")
    L.append("  const chips = [...document.querySelectorAll('#rhetoric-chips .chip')]")
    L.append('  if (!box) return')
    L.append("  const cards = [...box.querySelectorAll('.rhetoric-card')]")
    L.append("  const count = document.getElementById('rhetoric-count')")
    L.append('  const apply = stage => {')
    L.append('    let shown = 0')
    L.append('    cards.forEach(c => {')
    L.append("      const ok = !stage || c.dataset.stage === stage")
    L.append("      c.hidden = !ok; if (ok) shown++")
    L.append('    })')
    L.append('    chips.forEach(b => {')
    L.append("      const on = (b.dataset.stage || '') === stage")
    L.append("      b.classList.toggle('on', on); b.setAttribute('aria-pressed', String(on))")
    L.append('    })')
    L.append('    if (count) count.textContent = stage ? `筛选出 ${shown} / ${cards.length} 张` : `共 ${cards.length} 张`')
    L.append('  }')
    L.append("  chips.forEach(b => b.addEventListener('click', () => apply(b.dataset.stage || '')))")
    L.append('})')
    L.append('</script>')
    return '\n'.join(L) + '\n'


def render_rhetoric_detail(card, idx, cards):
    title = card.get('title') or ''
    gl = grade_label(card)
    meta = ' · '.join(x for x in [card.get('category') or '修辞', card.get('stage'), gl] if x)
    blurb = card_blurb(card)
    desc = '%s：%s' % (title, blurb[:70]) if blurb else '%s · %s' % (meta, title)
    L = ['---', 'title: %s' % title, 'description: %s' % desc.replace('"', '“'), 'outline: [2, 3]', '---', '']
    L.append('<div class="hero vol-hero xue-hero xue-hero-sm">')
    L.append('  <div class="wrap-alt">')
    L.append('    <nav class="crumbs" aria-label="面包屑"><a href="/">总览</a><span class="sep">/</span><a href="/rhetoric/">修辞卡片</a><span class="sep">/</span><span class="cur">%s</span></nav>' % esc(title))
    L.append('    <span class="eyebrow"><span class="dot"></span>%s</span>' % esc(meta))
    L.append('    <h1>%s</h1>' % esc(title))
    if blurb:
        L.append('    <p class="hero-sub">%s</p>' % esc(blurb))
    L.append('  </div>')
    L.append('</div>')
    L.append('')
    L.append('<div class="wrap-alt xue-article">')
    L.append('')
    body = strip_first_h1(card.get('body') or '', title)
    L.append(body)
    L.append('')
    L.append('<div class="xue-pager">')
    L.append('  <a class="pager-link" href="/rhetoric/">← 返回修辞卡片</a>')
    if idx > 0:
        prev = cards[idx - 1]
        L.append('  <a class="pager-link" href="/rhetoric/%s">上一篇：%s</a>' % (esc(prev.get('id')), esc(prev.get('title'))))
    if idx + 1 < len(cards):
        nxt = cards[idx + 1]
        L.append('  <a class="pager-link" href="/rhetoric/%s">下一篇：%s</a>' % (esc(nxt.get('id')), esc(nxt.get('title'))))
    L.append('</div>')
    L.append('')
    L.append('</div>')
    L.append('')
    L.append('<div class="poem-check"><span class="pc-text">修辞卡片 · %s · 例句均取自库内公版诗文</span><a class="pc-link" href="/accuracy">内容说明</a></div>' % esc(meta))
    return '\n'.join(L) + '\n'


def render_shenglv_list(items):
    L = ['---', 'title: 声律启蒙', 'description: 《声律启蒙》三十韵全文与读一读解析，按上下卷排列，适合诵读与积累对仗。', '---', '']
    L.append('<div class="hero vol-hero xue-hero">')
    L.append('  <div class="wrap-alt">')
    L.append('    <nav class="crumbs" aria-label="面包屑"><a href="/">总览</a><span class="sep">/</span><span class="cur">声律启蒙</span></nav>')
    L.append('    <span class="eyebrow"><span class="dot"></span>学语文 · 对韵 · 上卷十五韵 · 下卷十五韵</span>')
    L.append('    <h1>声律启蒙</h1>')
    L.append('    <p class="hero-sub">清·车万育《声律启蒙》，按韵分编，从「一东」到「十五咸」共 <b>%d</b> 篇。原文属公有领域，每篇附「读一读」。</p>' % len(items))
    L.append('  </div>')
    L.append('</div>')
    L.append('')
    L.append('<div class="wrap-alt xue-list">')
    for volume in ('上卷', '下卷'):
        rows = [x for x in items if (x.get('volume') or '') == volume]
        if not rows:
            continue
        L.append('  <section class="sgl-volume">')
        L.append('    <h2 class="sgl-vh">%s<span>%d 篇</span></h2>' % (esc(volume), len(rows)))
        L.append('    <div class="grid xue-grid">')
        for it in rows:
            excerpt = (it.get('paragraphs') or [''])[0]
            excerpt = excerpt.split('。')[0] + '。' if excerpt else ''
            L.append('      <a class="card sgl-card" href="/shenglv/%s">' % esc(it.get('id')))
            L.append('        <div class="card-t">%s<span class="badge">第 %d 韵</span></div>' % (esc(it.get('title')), int(it.get('order') or 0)))
            L.append('        <div class="card-a">%s · %s韵</div>' % (esc(volume), esc(it.get('rhyme') or '')))
            if excerpt:
                L.append('        <div class="card-l">%s</div>' % esc(excerpt[:30]))
            L.append('      </a>')
        L.append('    </div>')
        L.append('  </section>')
    L.append('</div>')
    L.append('')
    return '\n'.join(L) + '\n'


def render_shenglv_detail(item, idx, items):
    title = '声律启蒙·%s' % (item.get('title') or '')
    vol = item.get('volume') or ''
    rhyme = item.get('rhyme') or ''
    desc = '%s（%s·%s韵）原文与读一读：%s' % (title, vol, rhyme, (item.get('analysis') or '')[:60])
    L = ['---', 'title: %s' % title, 'description: %s' % desc.replace('"', '“'), 'outline: [2, 3]', '---', '']
    L.append('<div class="hero vol-hero xue-hero xue-hero-sm">')
    L.append('  <div class="wrap-alt">')
    L.append('    <nav class="crumbs" aria-label="面包屑"><a href="/">总览</a><span class="sep">/</span><a href="/shenglv/">声律启蒙</a><span class="sep">/</span><span class="cur">%s</span></nav>' % esc(item.get('title') or ''))
    L.append('    <span class="eyebrow"><span class="dot"></span>声律启蒙 · %s · %s韵</span>' % (esc(vol), esc(rhyme)))
    L.append('    <h1>%s</h1>' % esc(item.get('title') or ''))
    L.append('    <p class="hero-sub">清·车万育《声律启蒙》%s · 第 %d 韵 · 原文大字注音，适合朗读与对句练习。</p>' % (esc(vol), int(item.get('order') or 0)))
    L.append('  </div>')
    L.append('</div>')
    L.append('')
    L.append('<div class="wrap-alt xue-article sgl-article">')
    L.append('')
    L.append('<div class="sgl-origin">')
    for para in item.get('paragraphs') or []:
        L.append('  <p class="sgl-p">%s</p>' % with_pinyin(esc(para)))
    L.append('</div>')
    L.append('')
    L.append('## 读一读')
    L.append('')
    L.append(esc(item.get('analysis') or ''))
    L.append('')
    L.append('<p class="sgl-source">来源：%s ｜ 原文属公有领域，注释与解析 CC BY 4.0</p>' % esc(item.get('source') or '清·车万育《声律启蒙》'))
    L.append('')
    L.append('<div class="xue-pager">')
    L.append('  <a class="pager-link" href="/shenglv/">← 返回声律启蒙</a>')
    if idx > 0:
        L.append('  <a class="pager-link" href="/shenglv/%s">上一韵：%s</a>' % (esc(items[idx - 1].get('id')), esc(items[idx - 1].get('title'))))
    if idx + 1 < len(items):
        L.append('  <a class="pager-link" href="/shenglv/%s">下一韵：%s</a>' % (esc(items[idx + 1].get('id')), esc(items[idx + 1].get('title'))))
    L.append('</div>')
    L.append('')
    L.append('</div>')
    L.append('')
    return '\n'.join(L) + '\n'


def _poem_link_from_path(p):
    p = (p or '').replace('\\', '/')
    if p.startswith('poems/'):
        p = p[len('poems/'):]
    return '/poems/' + p[:-3] if p.endswith('.md') else '/poems/' + p


def render_wenyan_list(items):
    cats = ['虚词', '实词', '古今异义', '词类活用', '特殊句式', '断句翻译', '文化名物']
    L = ['---', 'title: 文言词语',
         'description: 虚词、实词、古今异义、词类活用、特殊句式、断句翻译、文化名物共 %d 条文言词语，释义、例句、辨析齐全，例句全部出自站内古诗文。' % len(items),
         '---', '']
    L.append('<div class="hero vol-hero xue-hero">')
    L.append('  <div class="wrap-alt">')
    L.append('    <nav class="crumbs" aria-label="面包屑"><a href="/">总览</a><span class="sep">/</span><span class="cur">文言词语</span></nav>')
    L.append('    <span class="eyebrow"><span class="dot"></span>学语文 · 文言字词 · 虚词 · 实词 · 古今异义 · 词类活用 · 特殊句式</span>')
    L.append('    <h1>文言词语</h1>')
    counts = {c: sum(1 for x in items if x.get('category') == c) for c in cats}
    L.append('    <p class="hero-sub">虚词 <b>%d</b> 条、实词 <b>%d</b> 条、古今异义 <b>%d</b> 条、词类活用 <b>%d</b> 条、特殊句式 <b>%d</b> 条、断句翻译 <b>%d</b> 条、文化名物 <b>%d</b> 条，共 <b>%d</b> 条。每条配释义、例句与辨析，例句全部取自站内篇目，点原篇可回读。</p>'
             % (counts['虚词'], counts['实词'], counts['古今异义'], counts['词类活用'], counts['特殊句式'], counts['断句翻译'], counts['文化名物'], len(items)))
    L.append('    <div class="mj-nav">')
    for c in cats:
        if counts[c]:
            L.append('      <a class="chip mj-chip" href="#%s">%s<em>%d</em></a>' % (esc(c), esc(c), counts[c]))
    L.append('    </div>')
    L.append('  </div>')
    L.append('</div>')
    L.append('')
    L.append('<div class="wrap-alt xue-list">')
    for c in cats:
        rows = [x for x in items if x.get('category') == c]
        if not rows:
            continue
        L.append('  <section class="mj-section" id="%s">' % esc(c))
        L.append('    <div class="mj-head"><h2>%s<span>%d 条</span></h2></div>' % (esc(c), len(rows)))
        L.append('    <div class="grid xue-grid">')
        for it in rows:
            brief = it.get('meaning') or ''
            if len(brief) > 44:
                brief = brief[:43] + '…'
            L.append('      <a class="card" href="/wenyan/%s">' % esc(it.get('id')))
            L.append('        <div class="card-t">%s<span class="badge">%s</span></div>' % (esc(it.get('word')), esc(it.get('pinyin') or '')))
            L.append('        <div class="card-l xue-blurb">%s</div>' % esc(brief))
            L.append('      </a>')
        L.append('    </div>')
        L.append('  </section>')
    L.append('  <p class="count">共 %d 条 · <a href="/">返回总览</a> · <a href="/grammar/">看语言知识卡</a></p>' % len(items))
    L.append('</div>')
    L.append('')
    return '\n'.join(L) + '\n'


def render_wenyan_detail(item, idx, items):
    word = item.get('word') or ''
    cat, py = item.get('category') or '', item.get('pinyin') or ''
    desc = '%s（%s）：%s' % (word, py, (item.get('meaning') or '')[:70])
    L = ['---', 'title: %s · 文言词语' % word, 'description: %s' % desc.replace('"', '“'), 'outline: [2, 3]', '---', '']
    L.append('<div class="hero vol-hero xue-hero xue-hero-sm">')
    L.append('  <div class="wrap-alt">')
    L.append('    <nav class="crumbs" aria-label="面包屑"><a href="/">总览</a><span class="sep">/</span><a href="/wenyan/">文言词语</a><span class="sep">/</span><span class="cur">%s</span></nav>' % esc(word))
    L.append('    <span class="eyebrow"><span class="dot"></span>文言词语 · %s</span>' % esc(cat))
    L.append('    <h1>%s</h1>' % esc(word))
    L.append('    <p class="hero-sub">%s · %s</p>' % (esc(py), esc(cat)))
    L.append('  </div>')
    L.append('</div>')
    L.append('')
    L.append('<div class="wrap-alt xue-article">')
    L.append('')
    L.append('## 释义')
    L.append('')
    if item.get('ancient') or item.get('modern'):
        if item.get('ancient'):
            L.append('- **古义**：%s' % item.get('ancient'))
        if item.get('modern'):
            L.append('- **今义**：%s' % item.get('modern'))
    else:
        L.append(str(item.get('meaning') or ''))
    L.append('')
    L.append('## 例句')
    L.append('')
    L.append('> %s' % (item.get('example') or ''))
    L.append('')
    src = _poem_link_from_path(item.get('sourcePath'))
    L.append('出自<strong>《%s》</strong>，<a href="%s">回原篇阅读 →</a>' % (esc(item.get('sourceTitle') or ''), esc(src)))
    L.append('')
    if item.get('explain'):
        L.append('## 辨析')
        L.append('')
        L.append(str(item.get('explain')))
        L.append('')
    L.append('<div class="xue-pager">')
    L.append('  <a class="pager-link" href="/wenyan/">← 返回文言词语</a>')
    if idx > 0:
        prev = items[idx - 1]
        L.append('  <a class="pager-link" href="/wenyan/%s">上一条：%s</a>' % (esc(prev.get('id')), esc(prev.get('word'))))
    if idx + 1 < len(items):
        nxt = items[idx + 1]
        L.append('  <a class="pager-link" href="/wenyan/%s">下一条：%s</a>' % (esc(nxt.get('id')), esc(nxt.get('word'))))
    L.append('</div>')
    L.append('')
    L.append('</div>')
    L.append('')
    L.append('<div class="poem-check"><span class="pc-text">文言词语 · %s · 例句全部出自站内公版诗文</span><a class="pc-link" href="/accuracy">内容说明</a></div>' % esc(cat))
    return '\n'.join(L) + '\n'


def render_grammar_list(items):
    cats = ['语法', '写作']
    L = ['---', 'title: 语言知识卡',
         'description: 语法与写作共 %d 张语言知识卡，讲清词类、句子成分、复句、病句、审题立意、细节描写等要点。' % len(items),
         '---', '']
    L.append('<div class="hero vol-hero xue-hero">')
    L.append('  <div class="wrap-alt">')
    L.append('    <nav class="crumbs" aria-label="面包屑"><a href="/">总览</a><span class="sep">/</span><span class="cur">语言知识卡</span></nav>')
    L.append('    <span class="eyebrow"><span class="dot"></span>学语文 · 语法 · 写作</span>')
    L.append('    <h1>语言知识卡</h1>')
    L.append('    <p class="hero-sub">语法 <b>%d</b> 张、写作 <b>%d</b> 张，共 <b>%d</b> 张卡片。每张把要点、例句、小窍门讲清楚，读完就能用。</p>'
             % (sum(1 for x in items if x.get('category') == '语法'), sum(1 for x in items if x.get('category') == '写作'), len(items)))
    L.append('  </div>')
    L.append('</div>')
    L.append('')
    L.append('<div class="wrap-alt xue-list">')
    for c in cats:
        rows = [x for x in items if x.get('category') == c]
        if not rows:
            continue
        L.append('  <section class="mj-section" id="%s">' % esc(c))
        L.append('    <div class="mj-head"><h2>%s<span>%d 张</span></h2></div>' % (esc(c), len(rows)))
        L.append('    <div class="grid xue-grid">')
        for it in rows:
            L.append('      <a class="card" href="/grammar/%s">' % esc(it.get('id')))
            L.append('        <div class="card-t">%s</div>' % esc(it.get('title')))
            summary = (it.get('summary') or '')[:52]
            if summary:
                L.append('        <div class="card-l xue-blurb">%s</div>' % esc(summary))
            L.append('        <div class="card-g">%s%s</div>' % (esc(c), (' · ' + esc(it.get('stage'))) if it.get('stage') else ''))
            L.append('      </a>')
        L.append('    </div>')
        L.append('  </section>')
    L.append('  <p class="count">共 %d 张 · <a href="/">返回总览</a> · <a href="/wenyan/">看文言词语</a></p>' % len(items))
    L.append('</div>')
    L.append('')
    return '\n'.join(L) + '\n'


def render_grammar_detail(item, idx, items):
    title = item.get('title') or ''
    cat = item.get('category') or '语言知识'
    desc = '%s：%s' % (title, (item.get('summary') or '')[:70])
    L = ['---', 'title: %s · 语言知识卡' % title, 'description: %s' % desc.replace('"', '“'), 'outline: [2, 3]', '---', '']
    L.append('<div class="hero vol-hero xue-hero xue-hero-sm">')
    L.append('  <div class="wrap-alt">')
    L.append('    <nav class="crumbs" aria-label="面包屑"><a href="/">总览</a><span class="sep">/</span><a href="/grammar/">语言知识卡</a><span class="sep">/</span><span class="cur">%s</span></nav>' % esc(title))
    L.append('    <span class="eyebrow"><span class="dot"></span>%s%s</span>' % (esc(cat), (' · ' + esc(item.get('stage'))) if item.get('stage') else ''))
    L.append('    <h1>%s</h1>' % esc(title))
    if item.get('summary'):
        L.append('    <p class="hero-sub">%s</p>' % esc(item.get('summary')))
    L.append('  </div>')
    L.append('</div>')
    L.append('')
    L.append('<div class="wrap-alt xue-article">')
    L.append('')
    L.append('## 要点')
    L.append('')
    for p in item.get('points') or []:
        L.append('- %s' % p)
    L.append('')
    if item.get('examples'):
        L.append('## 例句')
        L.append('')
        for e in item.get('examples') or []:
            L.append('- %s' % e)
        L.append('')
    if item.get('tip'):
        L.append('## 小窍门')
        L.append('')
        L.append('> %s' % item.get('tip'))
        L.append('')
    L.append('<div class="xue-pager">')
    L.append('  <a class="pager-link" href="/grammar/">← 返回语言知识卡</a>')
    if idx > 0:
        prev = items[idx - 1]
        L.append('  <a class="pager-link" href="/grammar/%s">上一张：%s</a>' % (esc(prev.get('id')), esc(prev.get('title'))))
    if idx + 1 < len(items):
        nxt = items[idx + 1]
        L.append('  <a class="pager-link" href="/grammar/%s">下一张：%s</a>' % (esc(nxt.get('id')), esc(nxt.get('title'))))
    L.append('</div>')
    L.append('')
    L.append('</div>')
    L.append('')
    L.append('<div class="poem-check"><span class="pc-text">语言知识卡 · %s · 面向中小学语文基础知识</span><a class="pc-link" href="/accuracy">内容说明</a></div>' % esc(cat))
    return '\n'.join(L) + '\n'


def render_zibian_list(items):
    cats = ['形近字', '多音字', '易错字']
    L = ['---', 'title: 字词辨析',
         'description: 形近字、多音字、易错字共 %d 组辨析，每组配读音、区别、例句与记忆口诀。' % len(items),
         '---', '']
    L.append('<div class="hero vol-hero xue-hero">')
    L.append('  <div class="wrap-alt">')
    L.append('    <nav class="crumbs" aria-label="面包屑"><a href="/">总览</a><span class="sep">/</span><span class="cur">字词辨析</span></nav>')
    L.append('    <span class="eyebrow"><span class="dot"></span>学语文 · 字词 · 形近 · 多音 · 易错</span>')
    L.append('    <h1>字词辨析</h1>')
    L.append('    <p class="hero-sub">形近字 <b>%d</b> 组、多音字 <b>%d</b> 组、易错字 <b>%d</b> 组，共 <b>%d</b> 组。先看区别，再读例句，最后背口诀。</p>'
             % (sum(1 for x in items if x.get('category') == '形近字'), sum(1 for x in items if x.get('category') == '多音字'),
                sum(1 for x in items if x.get('category') == '易错字'), len(items)))
    L.append('  </div>')
    L.append('</div>')
    L.append('')
    L.append('<div class="wrap-alt xue-list">')
    for c in cats:
        rows = [x for x in items if x.get('category') == c]
        if not rows:
            continue
        L.append('  <section class="mj-section" id="%s">' % esc(c))
        L.append('    <div class="mj-head"><h2>%s<span>%d 组</span></h2></div>' % (esc(c), len(rows)))
        L.append('    <div class="grid xue-grid">')
        for it in rows:
            L.append('      <a class="card" href="/zibian/%s">' % esc(it.get('id')))
            L.append('        <div class="card-t">%s</div>' % esc(it.get('title')))
            L.append('        <div class="card-l xue-blurb">%s</div>' % esc(it.get('pinyin') or ''))
            L.append('        <div class="card-g">%s</div>' % esc(it.get('forms') or ''))
            L.append('      </a>')
        L.append('    </div>')
        L.append('  </section>')
    L.append('  <p class="count">共 %d 组 · <a href="/">返回总览</a> · <a href="https://jiagu.diuci.com/stories/">去画甲骨读字源故事</a> · <a href="https://handle.diuci.com/">去汉兜猜字</a> · <a href="https://ciju.diuci.com/chengyu/">积累馆成语典故</a></p>' % len(items))
    L.append('</div>')
    L.append('')
    return '\n'.join(L) + '\n'


def render_zibian_detail(item, idx, items):
    title = item.get('title') or ''
    cat = item.get('category') or '字词辨析'
    desc = '%s（%s）：%s' % (title, item.get('pinyin') or '', (item.get('distinction') or '')[:80])
    L = ['---', 'title: %s · 字词辨析' % title, 'description: %s' % desc.replace('"', '“'), 'outline: [2, 3]', '---', '']
    L.append('<div class="hero vol-hero xue-hero xue-hero-sm">')
    L.append('  <div class="wrap-alt">')
    L.append('    <nav class="crumbs" aria-label="面包屑"><a href="/">总览</a><span class="sep">/</span><a href="/zibian/">字词辨析</a><span class="sep">/</span><span class="cur">%s</span></nav>' % esc(title))
    L.append('    <span class="eyebrow"><span class="dot"></span>字词辨析 · %s · %s</span>' % (esc(cat), esc(item.get('pinyin') or '')))
    L.append('    <h1>%s</h1>' % esc(title))
    L.append('    <p class="hero-sub">%s</p>' % esc(item.get('distinction') or ''))
    L.append('  </div>')
    L.append('</div>')
    L.append('')
    L.append('<div class="wrap-alt xue-article">')
    L.append('')
    L.append('## 辨析')
    L.append('')
    L.append(item.get('distinction') or '')
    L.append('')
    if item.get('examples'):
        L.append('## 例句')
        L.append('')
        for e in item.get('examples') or []:
            L.append('- %s' % e)
        L.append('')
    if item.get('tip'):
        L.append('## 记忆口诀')
        L.append('')
        L.append('> %s' % item.get('tip'))
        L.append('')
    L.append('<div class="xue-pager">')
    L.append('  <a class="pager-link" href="/zibian/">← 返回字词辨析</a>')
    if idx > 0:
        prev = items[idx - 1]
        L.append('  <a class="pager-link" href="/zibian/%s">上一组：%s</a>' % (esc(prev.get('id')), esc(prev.get('title'))))
    if idx + 1 < len(items):
        nxt = items[idx + 1]
        L.append('  <a class="pager-link" href="/zibian/%s">下一组：%s</a>' % (esc(nxt.get('id')), esc(nxt.get('title'))))
    L.append('</div>')
    L.append('')
    L.append('</div>')
    L.append('')
    L.append('<div class="poem-check"><span class="pc-text">字词辨析 · %s · 延伸：<a href="https://jiagu.diuci.com/stories/">画甲骨字源故事</a> · <a href="https://zimi.diuci.com/book/lamp/">猜灯谜</a> · <a href="https://handle.diuci.com/">汉兜</a> · <a href="https://ciju.diuci.com/chengyu/">积累馆成语</a></span><a class="pc-link" href="/accuracy">内容说明</a></div>' % esc(cat))
    return '\n'.join(L) + '\n'


def render_jieqi_list(items):
    seasons = ['春', '夏', '秋', '冬']
    L = ['---', 'title: 二十四节气',
         'description: 二十四节气 24 篇：每个节气配三候、习俗、库内诗词与一句话记忆，按春夏秋冬排列。',
         '---', '']
    L.append('<div class="hero vol-hero xue-hero">')
    L.append('  <div class="wrap-alt">')
    L.append('    <nav class="crumbs" aria-label="面包屑"><a href="/">总览</a><span class="sep">/</span><span class="cur">二十四节气</span></nav>')
    L.append('    <span class="eyebrow"><span class="dot"></span>学语文 · 节气 · 三候 · 习俗 · 诗词</span>')
    L.append('    <h1>二十四节气</h1>')
    L.append('    <p class="hero-sub">春雨惊春清谷天，夏满芒夏暑相连。按春、夏、秋、冬排开 <b>%d</b> 个节气：每个节气看<b>三候</b>、记<b>习俗</b>、读一首库内诗词，再用一句话记住它。</p>' % len(items))
    L.append('    <div class="mj-nav">')
    for s in seasons:
        n = sum(1 for x in items if x.get('season') == s)
        L.append('      <a class="chip mj-chip" href="#%s">%s<em>%d</em></a>' % (s, s, n))
    L.append('    </div>')
    L.append('  </div>')
    L.append('</div>')
    L.append('')
    L.append('<div class="wrap-alt xue-list jq-page">')
    for s in seasons:
        rows = [x for x in items if x.get('season') == s]
        if not rows:
            continue
        L.append('  <section class="mj-section" id="%s">' % s)
        L.append('    <div class="mj-head"><h2>%s<span>%d 个节气</span></h2></div>' % (s, len(rows)))
        L.append('    <div class="grid xue-grid">')
        for it in rows:
            hou = ' · '.join(h.get('name') or '' for h in it.get('sanhou') or [])
            L.append('      <a class="card" href="/jieqi/%s">' % esc(it.get('id')))
            L.append('        <div class="card-t">%s</div>' % esc(it.get('name')))
            L.append('        <div class="card-l xue-blurb">%s · %s · %s季第 %d 个节气</div>' % (esc(it.get('date') or ''), esc(it.get('pinyin') or ''), esc(s), int(it.get('order') or 0)))
            L.append('        <div class="card-g">三候：%s</div>' % esc(hou))
            L.append('        <div class="card-l xue-blurb">%s</div>' % esc(it.get('memory') or ''))
            L.append('      </a>')
        L.append('    </div>')
        L.append('  </section>')
    L.append('  <p class="count">共 %d 个节气 · <a href="/">返回总览</a> · <a href="https://play.diuci.com/feihua/">去玩飞花令</a> · <a href="https://diuci.com/search/">全站搜索</a></p>' % len(items))
    L.append('</div>')
    L.append('')
    return '\n'.join(L) + '\n'


def render_jieqi_detail(item, idx, items):
    name = item.get('name') or ''
    season = item.get('season') or ''
    p = item.get('poem') or {}
    desc = '%s（%s，%s）：%s' % (name, item.get('date') or '', item.get('pinyin') or '', (item.get('summary') or '')[:70])
    L = ['---', 'title: %s · 二十四节气' % name, 'description: %s' % desc.replace('"', '“'), 'outline: [2, 3]', '---', '']
    L.append('<div class="hero vol-hero xue-hero xue-hero-sm">')
    L.append('  <div class="wrap-alt">')
    L.append('    <nav class="crumbs" aria-label="面包屑"><a href="/">总览</a><span class="sep">/</span><a href="/jieqi/">二十四节气</a><span class="sep">/</span><span class="cur">%s</span></nav>' % esc(name))
    L.append('    <span class="eyebrow"><span class="dot"></span>二十四节气 · %s · 第 %d 个节气 · %s</span>' % (esc(season), int(item.get('order') or 0), esc(item.get('pinyin') or '')))
    L.append('    <h1>%s</h1>' % esc(name))
    L.append('    <p class="hero-sub">%s</p>' % esc(item.get('summary') or ''))
    L.append('  </div>')
    L.append('</div>')
    L.append('')
    L.append('<div class="wrap-alt xue-article">')
    L.append('')
    L.append('## 节气')
    L.append('')
    L.append('%s（%s），公历约在每年 %s 交节。' % (name, item.get('pinyin') or '', item.get('date') or ''))
    L.append('')
    L.append('## 三候')
    L.append('')
    for h in item.get('sanhou') or []:
        L.append('1. **%s**：%s' % (h.get('name'), h.get('note')))
    L.append('')
    L.append('## 习俗')
    L.append('')
    for c in item.get('customs') or []:
        L.append('- %s' % c)
    L.append('')
    L.append('## 诗词')
    L.append('')
    L.append('> %s' % (p.get('quote') or ''))
    L.append('>')
    L.append('> —— %s · %s《%s》' % (p.get('dynasty') or '', p.get('author') or '', p.get('title') or ''))
    L.append('')
    if p.get('path'):
        L.append('<p class="jq-poem-link"><a class="pr-link" href="/%s">去读《%s》全诗 →</a></p>' % (esc(p.get('path').lstrip('/')), esc(p.get('title') or '')))
        L.append('')
    L.append('## 一句话记忆')
    L.append('')
    L.append('> %s' % (item.get('memory') or ''))
    L.append('')
    L.append('<div class="xue-pager">')
    L.append('  <a class="pager-link" href="/jieqi/">← 返回二十四节气</a>')
    if idx > 0:
        prev = items[idx - 1]
        L.append('  <a class="pager-link" href="/jieqi/%s">上一个：%s</a>' % (esc(prev.get('id')), esc(prev.get('name'))))
    if idx + 1 < len(items):
        nxt = items[idx + 1]
        L.append('  <a class="pager-link" href="/jieqi/%s">下一个：%s</a>' % (esc(nxt.get('id')), esc(nxt.get('name'))))
    L.append('</div>')
    L.append('')
    L.append('</div>')
    L.append('')
    L.append('<div class="poem-check"><span class="pc-text">二十四节气 · %s · 三候名目据《月令七十二候集解》（公版）· 引诗取自站内《%s》 · 延伸：<a href="https://play.diuci.com/feihua/">飞花令</a> · <a href="https://ciju.diuci.com/chengyu/">积累馆成语</a> · <a href="https://diuci.com/search/">全站搜索</a></span><a class="pc-link" href="/accuracy">内容说明</a></div>' % (esc(name), esc(p.get('title') or '')))
    return '\n'.join(L) + '\n'


def render_mingju_page(model, poem_total):
    entries = model.get('entries') or []
    themes = model.get('themes') or []
    L = ['---', 'title: 名句主题',
         'description: 从 %d 篇古诗文里摘出的 %d 句名句，按十二个主题归类，点一句回到原诗。' % (poem_total, len(entries)),
         '---', '']
    L.append('<div class="hero vol-hero xue-hero">')
    L.append('  <div class="wrap-alt" id="top">')
    L.append('    <nav class="crumbs" aria-label="面包屑"><a href="/">总览</a><span class="sep">/</span><span class="cur">名句主题</span></nav>')
    L.append('    <span class="eyebrow"><span class="dot"></span>学语文 · 名句索引 · 十二主题</span>')
    L.append('    <h1>名句主题</h1>')
    L.append('    <p class="hero-sub">写作文想引一句？先按主题找。<b>%d</b> 个主题、<b>%d</b> 句名句，全部摘自库内古诗文，点一句回到原诗。</p>' % (len(themes), len(entries)))
    L.append('    <div class="mj-nav">')
    for t in themes:
        L.append('      <a class="chip mj-chip" href="#%s">%s<em>%d</em></a>' % (esc(t.get('id')), esc(t.get('title')), int(t.get('count') or 0)))
    L.append('    </div>')
    L.append('  </div>')
    L.append('</div>')
    L.append('')
    L.append('<div class="wrap-alt xue-list mj-page">')
    for t in themes:
        rows = [e for e in entries if e.get('themeId') == t.get('id')]
        L.append('  <section class="mj-section" id="%s">' % esc(t.get('id')))
        L.append('    <div class="mj-head">')
        L.append('      <h2>%s<span>%d 句</span></h2>' % (esc(t.get('title')), len(rows)))
        if t.get('blurb'):
            L.append('      <p>%s</p>' % esc(t.get('blurb')))
        L.append('    </div>')
        L.append('    <div class="mj-list">')
        for e in rows:
            L.append('      <a class="mj-item" href="%s">' % esc(e.get('url') or '/'))
            L.append('        <span class="mj-quote">%s</span>' % esc(e.get('quote')))
            L.append('        <span class="mj-from">%s · 《%s》</span>' % (esc(e.get('author') or ''), esc(e.get('title') or '')))
            L.append('      </a>')
        L.append('    </div>')
        L.append('    <p class="mj-top"><a href="#top">↑ 回到主题</a></p>')
        L.append('  </section>')
    L.append('  <p class="count">共 %d 句 · <a href="/">返回总览</a> · <a href="/zitie">把名句写成字帖</a></p>' % len(entries))
    L.append('</div>')
    L.append('')
    return '\n'.join(L) + '\n'


def render_zitie_page():
    return """---
layout: page
title: 田字格字帖
description: 选一句诗或自定义文字，一键生成 A4 田字格描红字帖，可带拼音、可直接打印。
sidebar: false
aside: false
---

<div class="hero vol-hero xue-hero xue-hero-sm">
  <div class="wrap-alt">
    <nav class="crumbs" aria-label="面包屑"><a href="/">总览</a><span class="sep">/</span><span class="cur">田字格字帖</span></nav>
    <span class="eyebrow"><span class="dot"></span>学语文 · 写汉字 · A4 田字格</span>
    <h1>田字格字帖</h1>
    <p class="hero-sub">从名句里选一句，或自己输入想练的字。自动生成 <b>A4 田字格</b>，可带拼音，预览满意直接打印。</p>
  </div>
</div>

<div class="wrap-alt zitie-wrap">
  <ZitieMaker />
</div>
"""


DAILY_CHARS = ('花', '月', '风', '春', '山', '水', '云', '雪', '江', '酒')


def poem_related_html(sid, title, tech, poem_text='', author='', themes=None):
    cards = []
    for c in _RHET_CARDS:
        ctitle = c.get('title') or ''
        hit = ctitle and (ctitle in (tech or []) or (len(title or '') >= 2 and ('《%s》' % title) in (c.get('body') or '')))
        if hit:
            cards.append(c)
    quotes = _MJ_BY_POEM.get(sid) or []
    words = _WY_BY_POEM.get(sid) or []
    feihua = [c for c in DAILY_CHARS if c in (poem_text or '')][:4]
    L = ['<div class="poem-related">']
    if cards:
        L.append('  <div class="pr-row"><span class="pr-k">相关修辞</span><span class="pr-links">')
        for c in cards[:6]:
            L.append('    <a class="pr-link" href="/rhetoric/%s">%s</a>' % (esc(c.get('id')), esc(c.get('title'))))
        L.append('  </span></div>')
    if quotes:
        L.append('  <div class="pr-row"><span class="pr-k">名句主题</span><span class="pr-links">')
        seen = set()
        for e in quotes[:4]:
            key = (e.get('themeId'), e.get('quote'))
            if key in seen:
                continue
            seen.add(key)
            L.append('    <a class="pr-link pr-quote" href="/mingju#%s">%s<em>%s</em></a>'
                     % (esc(e.get('themeId')), esc(e.get('quote')), esc(e.get('theme'))))
        L.append('  </span></div>')
    if words:
        L.append('  <div class="pr-row"><span class="pr-k">文言词语</span><span class="pr-links">')
        seen_w = set()
        for w in words:
            wid = w.get('id')
            if wid in seen_w:
                continue
            seen_w.add(wid)
            L.append('    <a class="pr-link" href="/wenyan/%s">%s<em>%s</em></a>'
                     % (esc(wid), esc(w.get('word')), esc(w.get('category') or '')))
        L.append('  </span></div>')
    ps = poet_slug(author)
    if ps:
        L.append('  <div class="pr-row"><span class="pr-k">同作者</span><span class="pr-links"><a class="pr-link" href="/poets/%s">%s<em>诗人小传与作品</em></a></span></div>' % (esc(ps), esc(author)))
    gst = _GUSHI_BY_AUTHOR.get(author) or []
    if gst:
        L.append('  <div class="pr-row"><span class="pr-k">故事馆</span><span class="pr-links">')
        for st in gst[:4]:
            L.append('    <a class="pr-link" href="https://ciju.diuci.com/gushi/%s/">%s<em>读故事版</em></a>'
                     % (esc(st.get('slug')), esc(st.get('title'))))
        L.append('  </span></div>')
    cn, cs = cipai_slug(title)
    if cs:
        L.append('  <div class="pr-row"><span class="pr-k">同词牌</span><span class="pr-links"><a class="pr-link" href="/cipai/%s">%s<em>词牌格律</em></a></span></div>' % (esc(cs), esc(cn)))
    for th in (themes or [])[:2]:
        if th:
            L.append('  <div class="pr-row"><span class="pr-k">同主题</span><span class="pr-links"><a class="pr-link" href="/?theme=%s">%s<em>目录筛选</em></a></span></div>' % (quote(str(th)), esc(str(th))))
    L.append('  <div class="pr-row"><span class="pr-k">飞花令</span><span class="pr-links">')
    if feihua:
        for ch in feihua:
            L.append('    <a class="pr-link" href="https://play.diuci.com/feihua/">飞花令 ·「%s」<em>每日令字默写</em></a>' % esc(ch))
    else:
        L.append('    <a class="pr-link" href="https://play.diuci.com/feihua/">飞花令<em>每日令字默写</em></a>')
    L.append('  </span></div>')
    L.append('</div>')
    return '\n'.join(L) + '\n\n'


def render_recite(catalog):
    """生成方便浏览的背诵清单，正文仍以篇目页为准。"""
    catalog = [e for e in catalog if e.get('stage') != '课外']
    L = ['---', 'title: 背诵清单', '---', '']
    L.append('# 学语文 · 背诵清单')
    L.append('')
    L.append('把 %d 篇课内古诗文按学段、册次列齐。点标题进入全文；这一页适合查范围、做计划，不替代原文学习。' % len(catalog))
    L.append('')
    L.append('<div class="recite-toolbar"><a class="recite-print-link" href="/print">打开 A4 打印版 →</a></div>')
    by_stage = {}
    for e in catalog:
        by_stage.setdefault(e['stage'], []).append(e)
    for stage in STAGE_ORDER:
        items = by_stage.get(stage)
        if not items:
            continue
        L.append('<section class="recite-stage">')
        L.append('  <h2>%s<span>%d 篇</span></h2>' % (esc(stage), len(items)))
        by_vol = {}
        for e in items:
            by_vol.setdefault(e['volume'], []).append(e)
        for vol in sorted(by_vol):
            L.append('  <h3>%s</h3>' % esc(vol))
            L.append('  <div class="recite-grid">')
            for e in sorted(by_vol[vol], key=lambda x: x['title']):
                L.append('    <a class="recite-item" href="%s">' % esc(e['url']))
                L.append('      <b>%s</b><span>%s · %s</span>' % (esc(e['title']), esc(e.get('author') or ''), esc(e.get('dynasty') or '')))
                if e.get('lines'):
                    L.append('      <em>%s</em>' % esc(e['lines']))
                L.append('    </a>')
            L.append('  </div>')
        L.append('</section>')
    return '\n'.join(L) + '\n'


def render_print(catalog):
    """生成真正可直接打印的 A4 背诵版，保留每篇完整必背正文。"""
    catalog = [e for e in catalog if e.get('stage') != '课外']
    L = ['---', 'title: 背诵打印版', '---', '']
    L.append('<div class="print-toolbar"><button type="button" onclick="window.print()">打印这一页</button><a href="/recite">返回背诵清单</a></div>')
    L.append('<div class="print-document">')
    L.append('  <header class="print-cover"><h1>学语文 · 背诵打印版</h1><p>共 %d 篇，按学段与册次排列。A4 纸，建议双面打印。</p></header>' % len(catalog))
    by_stage = {}
    for e in catalog:
        by_stage.setdefault(e['stage'], []).append(e)
    for stage in STAGE_ORDER:
        items = by_stage.get(stage)
        if not items:
            continue
        L.append('  <section class="print-stage">')
        L.append('    <h2>%s（%d 篇）</h2>' % (esc(stage), len(items)))
        by_vol = {}
        for e in items:
            by_vol.setdefault(e['volume'], []).append(e)
        for vol in sorted(by_vol):
            L.append('    <h3>%s</h3>' % esc(vol))
            for e in sorted(by_vol[vol], key=lambda x: x['title']):
                L.append('    <article class="print-poem">')
                L.append('      <h4>%s<span>%s · %s</span></h4>' % (esc(e['title']), esc(e.get('author') or ''), esc(e.get('dynasty') or '')))
                for line in e.get('reciteLines') or []:
                    L.append('      <p>%s</p>' % esc(line))
                L.append('    </article>')
        L.append('  </section>')
    L.append('</div>')
    return '\n'.join(L) + '\n'


def main():
    global _SHENGLV_N
    if not DATA.exists():
        die('缺少 data/poems.json，请先跑 python tools/build.py')

    # 高考默写分组是内容仓 build.py 算出来的（课标 2017 的四组 + 2026 起新增的选修 12 篇），
    # 它只写在 data/poems.json 里，不在篇的 frontmatter 里。站点要显示，就得从这份事实源读。
    gk_src = json.loads(DATA.read_text(encoding='utf-8')).get('poems', [])
    gk_map = {x.get('id'): x for x in gk_src}
    ts_problems = ts_label_problems([x.get('textbookStatus') for x in gk_src])
    if not gk_map:
        die('data/poems.json 里没有篇目，高考默写页会是空的')
    n_pinyin = load_pinyin()
    for need, name in ((RHETORIC_JSON, 'data/rhetoric.json'), (SHENGLV_JSON, 'data/shenglv.json'),
                       (MINGJU_JSON, 'data/mingju.json'), (WENYAN_JSON, 'data/wenyan.json'),
                       (GRAMMAR_JSON, 'data/grammar.json'), (ZIBIAN_JSON, 'data/zibian.json'),
                       (JIEQI_JSON, 'data/jieqi.json')):
        if not need.exists():
            die('缺少 %s：先跑内容仓构建（npm run build）' % name)
    rhetoric_cards = json.loads(RHETORIC_JSON.read_text(encoding='utf-8')).get('cards') or []
    shenglv_items = sorted(json.loads(SHENGLV_JSON.read_text(encoding='utf-8')).get('items') or [],
                           key=lambda x: int(x.get('order') or 0))
    mingju_model = json.loads(MINGJU_JSON.read_text(encoding='utf-8'))
    wenyan_items = json.loads(WENYAN_JSON.read_text(encoding='utf-8')).get('items') or []
    grammar_items = json.loads(GRAMMAR_JSON.read_text(encoding='utf-8')).get('items') or []
    zibian_items = json.loads(ZIBIAN_JSON.read_text(encoding='utf-8')).get('items') or []
    jieqi_items = json.loads(JIEQI_JSON.read_text(encoding='utf-8')).get('items') or []
    if not rhetoric_cards or not shenglv_items or not mingju_model.get('entries') or not wenyan_items or not grammar_items:
        die('修辞/声律/名句/文言词语/语言知识卡数据为空：先跑内容仓构建（npm run build）')
    if len(jieqi_items) != 24 or len(zibian_items) != 60:
        die('二十四节气或字词辨析数据不足：节气 %d（应 24）、字词辨析 %d（应 60）' % (len(jieqi_items), len(zibian_items)))
    _RHET_CARDS[:] = rhetoric_cards
    _SHENGLV_N = len(shenglv_items)
    _WENYAN[:] = wenyan_items
    _GRAMMAR[:] = grammar_items
    _ZIBIAN[:] = zibian_items
    _JIEQI[:] = jieqi_items
    _MJ_BY_POEM.clear()
    for e in mingju_model.get('entries') or []:
        _MJ_BY_POEM.setdefault(e.get('poemId'), []).append(e)
    _WY_BY_POEM.clear()
    for w in wenyan_items:
        _WY_BY_POEM.setdefault(w.get('sourceId'), []).append(w)
    _GUSHI_BY_AUTHOR.clear()
    gushi_path = ROOT / 'data' / 'gushi.json'
    if gushi_path.exists():
        try:
            gushi_model = json.loads(gushi_path.read_text(encoding='utf-8'))
            for st in gushi_model.get('stories') or []:
                for an in st.get('authorNames') or []:
                    _GUSHI_BY_AUTHOR.setdefault(an, []).append(st)
        except Exception as exc:
            print('  !! 故事馆快照读取失败，跳过诗文页互链：%s' % exc)

    # 清空旧的站点篇目（保留 .vitepress 与手写页面）
    if ts_problems:
        for x in ts_problems[:8]:
            print('  !! ' + x)
        die('%d 种教材收录状态在站点这边没有标签/说明——内容仓加了一档，站点没跟上' % len(ts_problems))
    if SITE_POEMS.exists():
        shutil.rmtree(SITE_POEMS)

    catalog = []
    excluded_found = set()
    for md in sorted(POEMS.rglob('*.md')):
        if md.name == '索引.md':
            continue
        fm, sections, title_line = parse_poem(md)
        # 指南声明排除的篇目：连页面带目录项一起跳过，后续所有产物都只读 catalog。
        if fm.get('id') in SITE_EXCLUDE_IDS:
            excluded_found.add(fm['id'])
            continue
        rel = md.relative_to(POEMS)
        # 站点路径：保留 学段/册次 层级，但去掉可能含 Windows 保留名的目录
        parts = list(rel.parts[:-1]) + [md.stem + '.md']
        out = SITE_POEMS.joinpath(*parts)
        out.parent.mkdir(parents=True, exist_ok=True)

        entry = {
            'id': fm.get('id'),
            'title': fm.get('title'),
            'subtitle': fm.get('subtitle'),
            'author': fm.get('author'),
            'dynasty': fm.get('dynasty'),
            # 公有领域证据：作者卒年（公元前为负）或佚名类的年代上限。
            # 站点公开这份数据，就该同时公开「凭什么说它是公有领域」。
            'authorDied': fm.get('authorDied'),
            'authorEraEnd': fm.get('authorEraEnd'),
            'form': fm.get('form'),
            'stage': fm.get('stage'),
            'grade': fm.get('grade'),
            'volume': fm.get('volume'),
            'theme': fm.get('theme') or [],
            'tech': fm.get('technique') or [],
            'recite': fm.get('recite'),
            'textbookStatus': fm.get('textbookStatus'),
            'textbookCoveredBy': fm.get('textbookCoveredBy'),
            'gaokaoGroup': (gk_map.get(fm.get('id')) or {}).get('gaokaoGroup')
                or (STAGE_CROSS.get(fm.get('id')) or {}).get('group'),
            'gaokaoNo': (gk_map.get(fm.get('id')) or {}).get('gaokaoNo')
                or (STAGE_CROSS.get(fm.get('id')) or {}).get('no'),
            'gaokaoSince': (gk_map.get(fm.get('id')) or {}).get('gaokaoSince')
                or ((STAGE_CROSS.get(fm.get('id')) or {}).get('group') and 2023),

            'freq': fm.get('exam_freq'),
            'difficulty': fm.get('difficulty'),
            'pairs': fm.get('pairs') or [],
            'lines': None,
            'reciteLines': [],
            # 干净 URL，不带 .md：VitePress 产物是 .html，
            # 直接把源文件名当 href 会 404。首页卡片与各分类页都读这个字段。
            'url': '/poems/' + '/'.join(
                list(rel.parts[:-1]) + [md.stem]).replace('\\', '/'),
        }
        # 原文首句，供列表页展示
        main_key = next((k for k in sections
                         if k.startswith('必背') or k == '正文'), None)
        if main_key:
            full_lines = [re.sub(r'<[^>]+>', '', x.strip())
                          for x in sections[main_key].splitlines() if x.strip()]
            entry['reciteLines'] = full_lines
            entry['lines'] = full_lines[0][:40] if full_lines else ''
        catalog.append(entry)

        out.write_text(render_page(fm, sections, title_line, entry),
                       encoding='utf-8')

    # 指南说排除，就必须在内容仓真找到那几篇并跳过；哪天 id 改了/内容仓删了，
    # 这里立刻失败，免得「声明排除」悄悄变成「什么都没做」。
    missing = SITE_EXCLUDE_IDS - excluded_found
    if missing:
        die('指南声明排除的篇目在内容仓没找到（id 变了还是被删了？）：%s'
            % '、'.join(sorted(missing)))

    # ---- 册次列表页：每个 学段/册次 一页，列出该册全部篇目。
    # 侧栏分类项指向这里，避免「点分类直接出一首诗」。
    if SITE_VOL.exists():
        shutil.rmtree(SITE_VOL)
    by_vol = {}
    for e in catalog:
        by_vol.setdefault((e['stage'], e['volume']), []).append(e)

    vol_pages = 0
    for stage in STAGE_ORDER:
        for (st, vol), items in sorted(by_vol.items()):
            if st != stage:
                continue
            out = SITE_VOL / stage / (vol + '.md')
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(render_volume_page(stage, vol, items), encoding='utf-8')
            vol_pages += 1

    (SITE / 'index.md').write_text(render_home(catalog), encoding='utf-8')

    # ---- 目录 json（给首页筛选/搜索用）
    # 必须放site/public/ —— VitePress 会把 public 下的文件原样复制到输出，
    # 而 .vitepress/ 是配置目录，其中的静态文件不会被拷贝（会404）。
    pub = SITE / 'public'
    pub.mkdir(parents=True, exist_ok=True)
    (pub / 'catalog.json').write_text(
        json.dumps(catalog, ensure_ascii=False, indent=1), encoding='utf-8')

    # ---- 物理/声律/名句/田字格（阶段 2）
    if SITE_RHETORIC.exists():
        shutil.rmtree(SITE_RHETORIC)
    SITE_RHETORIC.mkdir(parents=True, exist_ok=True)
    (SITE_RHETORIC / 'index.md').write_text(render_rhetoric_list(rhetoric_cards), encoding='utf-8')
    for i, card in enumerate(rhetoric_cards):
        (SITE_RHETORIC / (card['id'] + '.md')).write_text(render_rhetoric_detail(card, i, rhetoric_cards), encoding='utf-8')
    if SITE_SHENGLV.exists():
        shutil.rmtree(SITE_SHENGLV)
    SITE_SHENGLV.mkdir(parents=True, exist_ok=True)
    (SITE_SHENGLV / 'index.md').write_text(render_shenglv_list(shenglv_items), encoding='utf-8')
    for i, item in enumerate(shenglv_items):
        (SITE_SHENGLV / (item['id'] + '.md')).write_text(render_shenglv_detail(item, i, shenglv_items), encoding='utf-8')
    (SITE / 'mingju.md').write_text(render_mingju_page(mingju_model, len(catalog)), encoding='utf-8')
    (SITE / 'zitie.md').write_text(render_zitie_page(), encoding='utf-8')
    # ---- 文言词语 / 语言知识卡（阶段 3）
    if SITE_WENYAN.exists():
        shutil.rmtree(SITE_WENYAN)
    SITE_WENYAN.mkdir(parents=True, exist_ok=True)
    (SITE_WENYAN / 'index.md').write_text(render_wenyan_list(_WENYAN), encoding='utf-8')
    for i, item in enumerate(_WENYAN):
        (SITE_WENYAN / (item['id'] + '.md')).write_text(render_wenyan_detail(item, i, _WENYAN), encoding='utf-8')
    if SITE_GRAMMAR.exists():
        shutil.rmtree(SITE_GRAMMAR)
    SITE_GRAMMAR.mkdir(parents=True, exist_ok=True)
    (SITE_GRAMMAR / 'index.md').write_text(render_grammar_list(_GRAMMAR), encoding='utf-8')
    for i, item in enumerate(_GRAMMAR):
        (SITE_GRAMMAR / (item['id'] + '.md')).write_text(render_grammar_detail(item, i, _GRAMMAR), encoding='utf-8')
    if SITE_ZIBIAN.exists():
        shutil.rmtree(SITE_ZIBIAN)
    SITE_ZIBIAN.mkdir(parents=True, exist_ok=True)
    (SITE_ZIBIAN / 'index.md').write_text(render_zibian_list(_ZIBIAN), encoding='utf-8')
    for i, item in enumerate(_ZIBIAN):
        (SITE_ZIBIAN / (item['id'] + '.md')).write_text(render_zibian_detail(item, i, _ZIBIAN), encoding='utf-8')
    if SITE_JIEQI.exists():
        shutil.rmtree(SITE_JIEQI)
    SITE_JIEQI.mkdir(parents=True, exist_ok=True)
    (SITE_JIEQI / 'index.md').write_text(render_jieqi_list(_JIEQI), encoding='utf-8')
    for i, item in enumerate(_JIEQI):
        (SITE_JIEQI / (item['id'] + '.md')).write_text(render_jieqi_detail(item, i, _JIEQI), encoding='utf-8')
    (pub / 'pinyin.json').write_text(json.dumps(PINYIN, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    presets, seen_preset = [], set()
    for e in mingju_model.get('entries') or []:
        text = re.sub(r'[^\u4e00-\u9fff]', '', e.get('quote') or '')
        if not (6 <= len(text) <= 12) or text in seen_preset:
            continue
        seen_preset.add(text)
        presets.append({'label': '%s《%s》' % (e.get('author') or '', e.get('title') or ''), 'text': text})
        if len(presets) >= 24:
            break
    (pub / 'zitie-presets.json').write_text(json.dumps(presets, ensure_ascii=False, indent=1), encoding='utf-8')

    # ---- 背诵清单与 A4 打印版
    (SITE / 'recite.md').write_text(render_recite(catalog), encoding='utf-8')
    (SITE / 'print.md').write_text(render_print(catalog), encoding='utf-8')

    # ---- 高考默写范围一页
    (SITE / 'gaokao.md').write_text(render_gaokao_page(catalog), encoding='utf-8')

    # 页底那句核对状态要有数据可读；内容仓没跑核对与台账就直接失败，不许显示空话
    if not TSRC.exists():
        die('缺少 %s：先跑 python tools/check-text-sources.py' % TSRC)
    if not LEDGER.exists():
        die('缺少 %s：先跑 python tools/build-ledger.py' % LEDGER)
    if not SRCHECK.exists():
        die('缺少 %s：先跑 python tools/build-source-check.py' % SRCHECK)
    # 页底写「差的那几句写了原因」，明细就必须真有那几句；对不上就当场失败，
    # 不许让读者读到一句没有证据支撑的话。
    _sc = _sc_map()
    _cc, _ = check_counts()
    if len(_sc) != _cc['partial'] + _cc['none']:
        die('逐句明细覆盖 %d 篇，核对记录里却有 %d 篇没全对上：明细是旧的，重跑 build-source-check.py'
            % (len(_sc), _cc['partial'] + _cc['none']))
    _bad = [e['id'] for e in catalog
            if check_status(e['id'])[0] in ('partial', 'none') and not (_sc.get(e['id']) or {}).get('items')]
    if _bad:
        die('这几篇页底说「差的那几句写了原因」，明细却一条都没有：%s' % '、'.join(_bad[:8]))

    print('[site] 生成 %d 个篇目页面%s'
          % (len(catalog),
             '（拼音表 %d 字）' % n_pinyin if n_pinyin else '（无拼音表）'))
    print('[site] 按指南声明跳过 %d 篇（不进目录/清单/打印版/sitemap）'
          % len(excluded_found))
    print('[site] 册次列表页：%d 个' % vol_pages)
    print('[site] 首页：site/index.md（%d 篇，篇数从目录计算）' % len(catalog))
    print('[site] 目录：site/public/catalog.json')
    print('[site] 背诵清单：site/recite.md；打印版：site/print.md')
    print('[site] 高考默写范围：site/gaokao.md')

    # ---- 准确性与免责一页（数字当场读，不写死）
    (SITE / 'accuracy.md').write_text(render_accuracy_page(), encoding='utf-8')
    cc, _ = check_counts()
    print('[site] 准确性与免责：site/accuracy.md（全对上 %d / 部分 %d / 都对不上 %d / 没有正文页 %d / 无记录 %d）'
          % (cc['full'], cc['partial'], cc['none'], cc['nopage'], cc['norec']))
    print('[site] 下一步：npm run dev 预览，npm run build 构建')


def selftest():
    """加粗护栏的坏例子：不试这些，护栏就是空过的。"""
    # 1) 说话人不许被标成要背的内容
    line = '惠子曰：「子非鱼，安知鱼之乐？」庄子曰：「子非我，安知我不知鱼之乐？」'
    out = highlight_recite(line, ['子非鱼，安知鱼之乐？'])
    assert '<b class="rh">「子非鱼，安知鱼之乐？」</b>' in out, '坏例1：必背句没被标出来'
    assert '<b class="rh">惠子曰' not in out, '坏例1：说话人「惠子曰」被标成了要背的内容'
    # 2) 整行就是必背句时，不许把行拆开漏标
    out2 = highlight_recite('舍南舍北皆春水，但见群鸥日日来。', ['舍南舍北皆春水，但见群鸥日日来。'])
    assert out2.count('<b class="rh">') == 1 and '舍南舍北皆春水' in out2.split('<b class="rh">')[1], '坏例2：整行必背句被拆坏'
    # 3) 不是必背句的段落不许被标粗
    out3 = highlight_recite('庄子与惠子游于濠梁之上。', ['子非鱼，安知鱼之乐？'])
    assert '<b' not in out3, '坏例3：不是必背句的被标粗了'
    # 4) 引号开头的必背句，粗段必须从引号内侧开始，不能把前一句的收尾括号卷进来
    out4 = highlight_recite('庄子曰：「鯈鱼出游从容，是鱼乐也。」惠子曰：「子非鱼，安知鱼之乐？」',
                          ['子非鱼，安知鱼之乐？'])
    assert '」<b class="rh">' not in out4, '坏例4：前一句的收尾引号被卷进粗段'
    # 5) 曲牌名不许把必背句挤成对不上：标签是内容之外的东西
    out5 = highlight_recite('【端正好】碧云天。黄花地。西风紧北雁南飞。', ['碧云天，黄花地，西风紧，北雁南飞。'])
    assert '<b class="rh">【端正好】碧云天。</b>' in out5, '坏例5：曲牌名连着正文，把必背句挤成了对不上'
    out6 = highlight_recite('【滚绣毬】此恨谁知。', ['碧云天，黄花地。'])
    assert '<b' not in out6, '坏例5：不是必背句的被标粗了'
    # 6) 出处核对各档必须与台账逐档对上。台账加一档而这边不认，检查就会少算一档还一直「通过」。
    global _SRC, _LED, LEDGER
    saved = (_SRC, _LED, LEDGER)
    try:
        import tempfile
        _SRC = {'a': {'id': 'a', 'page': '甲', 'lines': 2, 'hit': 2},
                'b': {'id': 'b', 'page': None, 'no_page': True, 'lines': 2, 'hit': 0},
                'c': {'id': 'c', 'page': '丙', 'lines': 3, 'hit': 1}}
        _LED = {}
        tmp = Path(tempfile.mkdtemp()) / 'ledger.json'
        tmp.write_text(json.dumps({'summary': {'gapCounts': {
            '出处核对·逐句全对上': 1, '出处核对·部分对上': 1, '出处核对·一句都对不上': 0,
            '出处核对·核过没有正文页': 1, '出处核对·没有核对记录': 0}}}), encoding='utf-8')
        LEDGER = tmp
        c6, _ = check_counts()
        assert c6['nopage'] == 1 and c6['full'] == 1 and c6['partial'] == 1, '坏例6：搜过没有正文页没单独计'
        # 台账把那一档并进「没有核对记录」：站点算 1/0、台账算 0/1，必须当场失败
        tmp.write_text(json.dumps({'summary': {'gapCounts': {
            '出处核对·逐句全对上': 1, '出处核对·部分对上': 1, '出处核对·一句都对不上': 0,
            '出处核对·没有核对记录': 1}}}), encoding='utf-8')
        try:
            check_counts()
            assert False, '坏例6b：台账与站点各档数字对不上却没报错'
        except SystemExit:
            pass
        # 台账加了一档这边不认的：不许静默少算
        tmp.write_text(json.dumps({'summary': {'gapCounts': {
            '出处核对·逐句全对上': 1, '出处核对·部分对上': 1, '出处核对·一句都对不上': 0,
            '出处核对·核过没有正文页': 1, '出处核对·没有核对记录': 0, '出处核对·新加的一档': 7}}}),
            encoding='utf-8')
        try:
            check_counts()
            assert False, '坏例6c：台账加了这边不认的一档却没报错'
        except SystemExit:
            pass
    finally:
        _SRC, _LED, LEDGER = saved
    # 坏例7：教材收录状态加了新档、站点这边没配标签——这一篇页面上就什么都不显示
    _p = ts_label_problems(['统编教材新加的一档'])
    assert len(_p) == 2 and '没有标签' in _p[0] and '没有说明' in _p[1], '坏例7：没配标签的状态没被抓到（%s）' % _p
    # 坏例7b：只有标签没有说明，也算没接上
    assert len(ts_label_problems(['统编教材收在别的课里'])) == 0, '坏例7b：配齐了的状态被误伤'
    # 坏例7c：「统编教材收录」是默认档，页面上不打标签，不许被当成漏配
    assert ts_label_problems(['统编教材收录', None, '']) == [], '坏例7c：默认档/空值被误伤'
    # 坏例7d：内容仓新加的「收了一部分」这一档，站点必须配齐（配不上就是空白）
    assert ts_label_problems(['统编教材收了一部分（课标要求更多）']) == [], '坏例7d：「收了一部分」这一档站点没配标签/说明'
    # 坏例7f：内容仓新加的「只有一条来源」这一档，站点必须配齐——配不上就是空白
    assert ts_label_problems(['统编教材收了（只有一条来源）']) == [], '坏例7f：「只有一条来源」这一档站点没配标签/说明'
    assert '一条来源' in TS_NOTE['统编教材收了（只有一条来源）'], '坏例7f2：说明没写明只核到一条来源'
    # 坏例7g：「没找到这一课」必须配齐，而且说明不许写成「教材没有」
    assert ts_label_problems(['统编教材里没找到这一课']) == [], '坏例7g：「没找到这一课」这一档站点没配标签/说明'
    assert '不是「教材没有」' in TS_NOTE['统编教材里没找到这一课'], '坏例7g2：说明没写明「没找到」不等于「教材没有」'
    # 真产物：data/poems.json 里出现过的每一种状态都必须配齐
    if DATA.exists():
        _real = ts_label_problems({x.get('textbookStatus') for x in json.loads(DATA.read_text(encoding='utf-8')).get('poems', [])})
        assert not _real, '坏例7e：真产物里有状态没配标签/说明：%s' % _real
    else:
        print('     （data/poems.json 不在，真产物那一条没跑）')

    import ast, inspect
    # 坏例子的个数当场从这份源码数出来（数 assert 语句本身），
    # 先前数的是源码里 'assert ' 这个字符串出现几次——把计数那一行自己也数了进去，多报一个。
    _n = sum(1 for _x in ast.walk(ast.parse(inspect.getsource(selftest))) if isinstance(_x, ast.Assert))
    print('[ok] build-site --selftest 通（当场数到 %d 个坏例子，全部试到）' % _n)
    return 0


if __name__ == '__main__':
    import sys
    if '--selftest' in sys.argv:
        sys.exit(selftest())
    main()