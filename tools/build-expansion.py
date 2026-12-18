#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 /reading/（阅读方法 24）、/literature/（文学史 24 节点）、/classics/（名著导读 12 部）。
数据源：chinese-language-k12/data/{reading-methods,literature-history,classics-guide}.json
"""
import json, os, re, shutil, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SITE = HERE.parent / 'site'
ROOT = Path(os.environ.get('CONTENT_ROOT') or HERE.parent.parent / 'chinese-language-k12')
DATA = ROOT / 'data'

def esc(s):
    return str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')

def md_text(s):
    return str(s).replace('[', '\\[').replace(']', '\\]').replace('\n', ' ').strip()

def load_gushi():
    """故事馆快照（chinese-language-k12/data/gushi.json）；缺失时各项联动自然跳过。"""
    p = DATA / 'gushi.json'
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding='utf-8'))

def collect_stories(works, smap):
    out, seen = [], set()
    for w in works:
        for slug in w.get('storySlugs') or []:
            if slug not in seen and slug in smap:
                seen.add(slug)
                out.append(smap[slug])
    return out

def gushi_section(stories, limit=8, work_links=None):
    """在名著 / 文学史页面末尾追加「故事馆 · 读故事版」互链区（Markdown 列表，随 VitePress 主题渲染）。"""
    if not stories:
        return []
    L = ['', '## 故事馆 · 读故事版', '',
         '读完上面的内容，可以到故事馆读相关故事的白话版，配出处原文、真假提示和小问答：', '']
    for s in stories[:limit]:
        primary = next((c.get('word') for c in (s.get('chengyu') or []) if c.get('role') == 'primary'), '')
        suffix = '（核心成语：%s）' % md_text(primary) if primary else ''
        L.append('- [%s](https://ciju.diuci.com/gushi/%s/)：%s%s'
                 % (md_text(s.get('title') or ''), esc(s.get('slug') or ''), md_text(s.get('hook') or ''), suffix))
    if len(stories) > limit:
        L.append('- 还有 %d 篇相关故事，点下方链接接着读。' % (len(stories) - limit))
    more = list(work_links or []) + ['[去故事馆看全部故事 →](https://ciju.diuci.com/gushi/)']
    L += ['', ' · '.join(more), '']
    return L

def work_more_links(works, threshold=2):
    links = []
    for w in works:
        if (w.get('storyCount') or 0) >= threshold:
            links.append('[《%s》典籍档案](https://ciju.diuci.com/gushi/shu/%s/)' % (md_text(w.get('title') or ''), esc(w.get('id') or '')))
    return links

def fm(title, desc, outline=True):
    L = ['---', 'title: %s' % title, 'description: %s' % desc.replace('"', '“')]
    if outline:
        L.append('outline: [2, 3]')
    L += ['---', '']
    return L

def hero(crumbs, eyebrow, h1, sub):
    c = ('<a href="/">总览</a><span class="sep">/</span>' + crumbs) if crumbs else '总览'
    return ['<div class="hero vol-hero xue-hero">', '  <div class="wrap-alt">',
            '    <nav class="crumbs" aria-label="面包屑">%s</nav>' % c,
            '    <span class="eyebrow"><span class="dot"></span>%s</span>' % esc(eyebrow),
            '    <h1>%s</h1>' % esc(h1),
            '    <p class="hero-sub">%s</p>' % sub,
            '  </div>', '</div>', '']

def build_reading():
    data = json.loads((DATA / 'reading-methods.json').read_text(encoding='utf-8'))
    items = data['items']
    out = SITE / 'reading'
    if out.exists(): shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)
    cats = []
    for it in items:
        if it['category'] not in cats: cats.append(it['category'])
    L = fm('阅读方法', '语文阅读方法 24 讲：记叙文、说明文、议论文、文言文与古诗词鉴赏的答题步骤、例题与易错提示。')
    L += hero('<span class="cur">阅读方法</span>', '学语文 · 阅读方法 · 24 讲', '阅读方法',
              '按文体梳理 <b>%d</b> 个阅读方法专题：先给步骤，再配例题，最后点出易错处。遇到阅读题不会答，可先按文体找到对应方法，再回到原文练习。' % len(items))
    L += ['<div class="wrap-alt xue-list">']
    for c in cats:
        rows = [x for x in items if x['category'] == c]
        L += ['  <section class="mj-section" id="%s">' % esc(c),
              '    <div class="mj-head"><h2>%s<span>%d 讲</span></h2></div>' % (esc(c), len(rows)),
              '    <div class="grid xue-grid">']
        for it in rows:
            L += ['      <a class="card" href="/reading/%s">' % esc(it['id']),
                  '        <div class="card-t">%s<span class="badge">%s</span></div>' % (esc(it['title']), esc(it['stage'])),
                  '        <div class="card-l xue-blurb">%s</div>' % esc(it['summary'][:60] + ('…' if len(it['summary']) > 60 else '')),
                  '      </a>']
        L += ['    </div>', '  </section>']
    L += ['  <p class="count">共 %d 讲 · <a href="/">返回总览</a> · <a href="/grammar/">看语言知识卡</a> · <a href="/wenyan/">看文言词语</a></p>' % len(items), '</div>', '']
    (out / 'index.md').write_text('\n'.join(L) + '\n', encoding='utf-8')
    for idx, it in enumerate(items):
        M = fm(it['title'] + ' · 阅读方法', '%s（%s）：%s' % (it['title'], it['category'], it['summary']))
        M += hero('<a href="/reading/">阅读方法</a><span class="sep">/</span><span class="cur">%s</span>' % esc(it['title']),
                  '阅读方法 · %s · %s' % (it['category'], it['stage']), it['title'], esc(it['summary']))
        M += ['<div class="wrap-alt xue-article">', '', '## 方法步骤', '']
        for i, s in enumerate(it['steps'], 1):
            M.append('%d. %s' % (i, s))
        M += ['', '## 示例', '']
        for e in it['examples']:
            M += ['- %s' % e]
        M += ['', '## 易错提示', '', it['tip'], '']
        M += ['<div class="xue-pager">', '  <a class="pager-link" href="/reading/">← 返回阅读方法</a>']
        if idx > 0:
            p = items[idx - 1]
            M.append('  <a class="pager-link" href="/reading/%s">上一讲：%s</a>' % (esc(p['id']), esc(p['title'])))
        if idx + 1 < len(items):
            n = items[idx + 1]
            M.append('  <a class="pager-link" href="/reading/%s">下一讲：%s</a>' % (esc(n['id']), esc(n['title'])))
        M += ['</div>', '', '</div>', '',
              '<div class="poem-check"><span class="pc-text">阅读方法 · %s · 原创方法整理</span><a class="pc-link" href="/accuracy">内容说明</a></div>' % esc(it['category'])]
        (out / (it['id'] + '.md')).write_text('\n'.join(M) + '\n', encoding='utf-8')
    return len(items)

def build_literature():
    data = json.loads((DATA / 'literature-history.json').read_text(encoding='utf-8'))
    items = data['items']
    out = SITE / 'literature'
    if out.exists(): shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)
    L = fm('文学史时间线', '中国古代文学史 24 个关键节点：从先秦神话、《诗经》到近代龚自珍，梳理文学流派、代表作家、名篇与风格演变。')
    L += hero('<span class="cur">文学史</span>', '学语文 · 文学史 · 24 个节点', '文学史时间线',
              '用 <b>%d</b> 个节点串起中国文学从先秦到近代的脉络：每个节点讲清时代背景、文体流变、代表作家与必知名篇，适合建立整体文学史框架后再回到原典细读。' % len(items))
    L += ['<div class="wrap-alt xue-list">', '  <div class="grid xue-grid">']
    for it in items:
        L += ['    <a class="card" href="/literature/%s">' % esc(it['id']),
              '      <div class="card-t">%s<span class="badge">%s</span></div>' % (esc(it['title']), esc(it['period'])),
              '      <div class="card-l xue-blurb">%s</div>' % esc(it['summary'][:70] + ('…' if len(it['summary']) > 70 else '')),
              '    </a>']
    L += ['  </div>', '  <p class="count">共 %d 个节点 · <a href="/">返回总览</a> · <a href="/classics/">看名著导读</a></p>' % len(items), '</div>', '']
    (out / 'index.md').write_text('\n'.join(L) + '\n', encoding='utf-8')
    gushi = load_gushi()
    smap = {s['slug']: s for s in (gushi.get('stories') or [])} if gushi else {}
    for idx, it in enumerate(items):
        M = fm(it['title'] + ' · 文学史', '%s（%s）：%s' % (it['title'], it['period'], it['summary']))
        M += hero('<a href="/literature/">文学史</a><span class="sep">/</span><span class="cur">%s</span>' % esc(it['title']),
                  '文学史 · %s · %s' % (esc(it['period']), esc(it['years'])), it['title'], '%s · %s' % (esc(it['period']), esc(it['years'])))
        M += ['<div class="wrap-alt xue-article">', '', '## 时代脉络', '', it['summary'], '', '## 重点抓手', '']
        for h in it['highlights']:
            M.append('- %s' % h)
        M += ['', '## 代表作家', '', '、'.join(it['figures']), '', '## 学习要点', '']
        for k in it['keyPoints']:
            M.append('- %s' % k)
        if gushi:
            ws = [w for w in (gushi.get('works') or []) if it['id'] in (w.get('literatureNodeIds') or [])]
            stories = collect_stories(ws, smap)
            if stories:
                M += gushi_section(stories, limit=6, work_links=work_more_links(ws, gushi.get('pageThreshold', 2)))
        M += ['', '<div class="xue-pager">', '  <a class="pager-link" href="/literature/">← 返回文学史时间线</a>']
        if idx > 0:
            p = items[idx - 1]
            M.append('  <a class="pager-link" href="/literature/%s">上一节点：%s</a>' % (esc(p['id']), esc(p['title'])))
        if idx + 1 < len(items):
            n = items[idx + 1]
            M.append('  <a class="pager-link" href="/literature/%s">下一节点：%s</a>' % (esc(n['id']), esc(n['title'])))
        M += ['</div>', '', '</div>', '',
              '<div class="poem-check"><span class="pc-text">文学史时间线 · %s · 原创脉络整理</span><a class="pc-link" href="/accuracy">内容说明</a></div>' % esc(it['period'])]
        (out / (it['id'] + '.md')).write_text('\n'.join(M) + '\n', encoding='utf-8')
    return len(items)

def build_classics():
    data = json.loads((DATA / 'classics-guide.json').read_text(encoding='utf-8'))
    items = data['items']
    out = SITE / 'classics'
    if out.exists(): shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)
    L = fm('名著导读', '中学阶段 12 部经典名著导读：《论语》《孟子》《庄子》《史记》《世说新语》《唐诗三百首》《西游记》《水浒传》《三国演义》《红楼梦》《儒林外史》《聊斋志异》。')
    L += hero('<span class="cur">名著导读</span>', '学语文 · 名著导读 · 12 部', '名著导读',
              '精选 <b>%d</b> 部中学阶段常读经典：每部讲清作者与成书、内容概要、推荐理由、阅读方法与代表章节，帮助你从「知道书名」走到「真正读进去」。' % len(items))
    L += ['<div class="wrap-alt xue-list">', '  <div class="grid xue-grid">']
    for it in items:
        L += ['    <a class="card" href="/classics/%s">' % esc(it['id']),
              '      <div class="card-t">%s<span class="badge">%s</span></div>' % (esc(it['title']), esc(it['era'])),
              '      <div class="card-l xue-blurb">%s · %s</div>' % (esc(it['author']), esc(it['genre'])),
              '    </a>']
    L += ['  </div>', '  <p class="count">共 %d 部 · <a href="/">返回总览</a> · <a href="/literature/">看文学史时间线</a></p>' % len(items), '</div>', '']
    (out / 'index.md').write_text('\n'.join(L) + '\n', encoding='utf-8')
    gushi = load_gushi()
    smap = {s['slug']: s for s in (gushi.get('stories') or [])} if gushi else {}
    for idx, it in enumerate(items):
        M = fm(it['title'] + ' · 名著导读', '%s（%s）：%s' % (it['title'], it['author'], it['summary']))
        M += hero('<a href="/classics/">名著导读</a><span class="sep">/</span><span class="cur">%s</span>' % esc(it['title']),
                  '名著导读 · %s · %s' % (esc(it['era']), esc(it['genre'])), it['title'], '%s · %s · %s' % (esc(it['author']), esc(it['genre']), esc(it['era'])))
        M += ['<div class="wrap-alt xue-article">', '', '## 内容概要', '', it['summary'], '', '## 怎么读', '', it['readingTips'], '',
              '## 代表章节', '']
        for ch in it['chapters']:
            M.append('- %s' % ch)
        M += ['', '## 一句记住', '', '> %s' % it['quote'], '']
        if gushi:
            ws = [w for w in (gushi.get('works') or []) if w.get('classicsGuideId') == it['id']]
            stories = collect_stories(ws, smap)
            if stories:
                M += gushi_section(stories, limit=8, work_links=work_more_links(ws, gushi.get('pageThreshold', 2)))
        M += ['<div class="xue-pager">', '  <a class="pager-link" href="/classics/">← 返回名著导读</a>']
        if idx > 0:
            p = items[idx - 1]
            M.append('  <a class="pager-link" href="/classics/%s">上一部：%s</a>' % (esc(p['id']), esc(p['title'])))
        if idx + 1 < len(items):
            n = items[idx + 1]
            M.append('  <a class="pager-link" href="/classics/%s">下一部：%s</a>' % (esc(n['id']), esc(n['title'])))
        M += ['</div>', '', '</div>', '',
              '<div class="poem-check"><span class="pc-text">名著导读 · %s · 原创导读</span><a class="pc-link" href="/accuracy">内容说明</a></div>' % esc(it['author'])]
        (out / (it['id'] + '.md')).write_text('\n'.join(M) + '\n', encoding='utf-8')
    return len(items)

if __name__ == '__main__':
    a = build_reading(); b = build_literature(); c = build_classics()
    print('[expansion] reading %d / literature %d / classics %d' % (a, b, c))