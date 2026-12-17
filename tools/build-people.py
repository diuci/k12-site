#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 /poets/ 诗人小传 20 篇与 /cipai/ 词牌格律 50 条的静态页。"""
import json, os, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from people_data import POETS, CIPAI, poet_slug, cipai_slug  # noqa: E402

SITE = HERE.parent / "site"
ROOT = Path(os.environ.get("CONTENT_ROOT") or HERE.parent.parent / "chinese-language-k12")
DATA = ROOT / "data" / "poems.json"


def works_by_author():
    d = json.loads(DATA.read_text(encoding="utf-8"))
    out = {}
    for p in d.get("poems", []):
        if not p.get("hasFulltext", True):
            continue
        a = p.get("author") or ""
        out.setdefault(a, []).append(p)
    return out


def works_by_cipai():
    d = json.loads(DATA.read_text(encoding="utf-8"))
    out = {}
    for p in d.get("poems", []):
        if not p.get("hasFulltext", True):
            continue
        name, slug = cipai_slug(p.get("title") or "")
        if slug:
            out.setdefault(slug, []).append(p)
    return out


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def poem_url(p):
    path = p.get("_path") or ""
    if path.startswith("poems/") and path.endswith(".md"):
        return "/" + path[:-3]
    return "/poems/%s/%s/%s" % (p.get("stage"), p.get("volume"), p.get("title"))


def work_rows(items, limit=60):
    if not items:
        return ["<p class=\"muted\">本站暂未收录与该条直接对应的篇目，可回<a href=\"/#all\">诗文总目录</a>按主题检索。</p>\n"]
    L = ["<div class=\"works-list\">"]
    for p in items[:limit]:
        stage = p.get("stage") or ""
        L.append("<a class=\"works-item\" href=\"%s\"><strong>%s</strong><span>%s%s · %s</span></a>" % (
            esc(poem_url(p)), esc(p.get("title")), esc(p.get("author")), (" · " + esc(p.get("dynasty"))) if p.get("dynasty") else "", stage))
    L.append("</div>\n")
    if len(items) > limit:
        L.append("<p class=\"muted\">另有 %d 篇，见 <a href=\"/#all\">诗文总目录</a>。</p>\n" % (len(items) - limit))
    return L


def build_poets():
    out = SITE / "poets"
    out.mkdir(parents=True, exist_ok=True)
    by_author = works_by_author()
    by_story_author = {}
    gushi_path = ROOT / "data" / "gushi.json"
    if gushi_path.exists():
        gushi = json.loads(gushi_path.read_text(encoding="utf-8"))
        for st in gushi.get("stories") or []:
            for an in st.get("authorNames") or []:
                by_story_author.setdefault(an, []).append(st)
    L = ["---", "title: 诗人小传", "description: 李白、杜甫、王维、苏轼、李清照等 40 位诗人的原创小传、风格特点、名句与本站收录作品入口。", "---", ""]
    L.append("# 诗人小传")
    L.append("")
    L.append("读诗先识人。这里收录 40 位同学们最常遇到的古代诗人：每人一篇小传，说清生平脉络、风格特点与代表名句，并汇总本站已收录的作品，读完小传可直接进入原诗。")
    L.append("")
    L.append("<div class=\"people-grid\">")
    for p in POETS:
        n = len(by_author.get(p["name"], []))
        L.append("  <a class=\"person-card\" href=\"/poets/%s\"><strong>%s</strong><span>%s · %s · %s</span><em>本站收录 %d 篇</em></a>" % (
            p["id"], esc(p["name"]), esc(p["dynasty"]), esc(p["years"]), esc(p["title"]), n))
    L.append("</div>")
    L.append("")
    L.append("<p class=\"muted\">小传为本站据公版文学史常识原创整理；名句与作品原文见对应诗文页。</p>")
    (out / "index.md").write_text("\n".join(L) + "\n", encoding="utf-8")

    for p in POETS:
        items = by_author.get(p["name"], [])
        M = ["---", "title: %s" % p["name"], "description: %s（%s·%s）小传：%s，风格特点、代表名句与本站收录作品。" % (
            p["name"], p["dynasty"], p["years"], p["title"]), "---", ""]
        M.append("# %s" % p["name"])
        M.append("")
        M.append("<p class=\"poet-meta\">%s · %s · %s</p>" % (esc(p["dynasty"]), esc(p["years"]), esc(p["title"])))
        M.append("")
        M.append("<p class=\"poet-bio\">%s</p>" % esc(p["bio"]))
        M.append("")
        M.append("## 风格特点")
        M.append("")
        M.append(esc(p["style"]))
        M.append("")
        M.append("## 代表名句")
        M.append("")
        for q in p["quotes"]:
            M.append("- %s" % q)
        M.append("")
        M.append("## 本站收录作品")
        M.append("")
        M.extend(work_rows(items))
        stories = by_story_author.get(p["name"], [])
        if stories:
            M += ["", "## 故事馆 · 读故事版", "", "这位作者的诗文也留下了下面的成语故事，可以到故事馆读白话版、看原文出处和小问答：", ""]
            for st in stories:
                primary = next((c.get("word") for c in (st.get("chengyu") or []) if c.get("role") == "primary"), "")
                suffix = ("（核心成语：%s）" % primary) if primary else ""
                M.append("- [%s](https://ciju.diuci.com/gushi/%s/)：%s%s" % (
                    st.get("title") or "", esc(st.get("slug") or ""), st.get("hook") or "", suffix))
            M += ["", "[去故事馆看全部故事 →](https://ciju.diuci.com/gushi/)", ""]
        M.append("<div class=\"people-nav\"><a href=\"/poets/\">← 全部诗人小传</a> <a href=\"/cipai/\">词牌格律 →</a></div>")
        M.append("")
        M.append("<p class=\"muted\">小传与风格说明为本站原创整理，依据公版文学史常识；作品原文、注释与出处核对以各篇页面为准。</p>")
        (out / ("%s.md" % p["id"])).write_text("\n".join(M) + "\n", encoding="utf-8")
    return len(POETS)


def build_cipai():
    out = SITE / "cipai"
    out.mkdir(parents=True, exist_ok=True)
    by_slug = works_by_cipai()
    L = ["---", "title: 词牌格律", "description: 忆江南、如梦令、浣溪沙、水调歌头、念奴娇等 100 个常用词牌的字数、别名、经典例词、名句与本站词作入口。", "---", ""]
    L.append("# 词牌格律")
    L.append("")
    L.append("词牌是词的曲调名称，也规定了字数、句式和用韵的大致框架。这里整理 100 个最常用的词牌：每条给出字数、别名、代表例词和经典名句，并附上本站已收录的同词牌作品，方便背词、填词时对照。")
    L.append("")
    L.append("<div class=\"people-grid cipai-grid\">")
    for name, slug, chars, alias, work, quote, intro in CIPAI:
        n = len(by_slug.get(slug, []))
        L.append("  <a class=\"person-card\" href=\"/cipai/%s\"><strong>%s</strong><span>%d 字 · %s</span><em>本站收录 %d 篇</em></a>" % (
            slug, esc(name), chars, esc(work.split("《")[0] or "名篇"), n))
    L.append("</div>")
    L.append("")
    L.append("<p class=\"muted\">词牌格律为传统公版常识，本站以简明方式原创整理；例词名句属公版古典作品。</p>")
    (out / "index.md").write_text("\n".join(L) + "\n", encoding="utf-8")

    for name, slug, chars, alias, work, quote, intro in CIPAI:
        items = by_slug.get(slug, [])
        M = ["---", "title: %s" % name, "description: 词牌%s：%d字，别名%s；经典例词%s；名句与本站收录词作。" % (name, chars, alias, work), "---", ""]
        M.append("# %s" % name)
        M.append("")
        M.append("<p class=\"poet-meta\">%d 字 · 别名：%s</p>" % (chars, esc(alias)))
        M.append("")
        M.append("## 格律概说")
        M.append("")
        M.append("《%s》共 %d 字。%s" % (esc(name), chars, esc(intro)))
        M.append("")
        M.append("## 经典例词")
        M.append("")
        M.append("- 例词：%s" % esc(work))
        M.append("- 名句：%s" % esc(quote))
        M.append("")
        M.append("## 本站收录词作")
        M.append("")
        M.extend(work_rows(items))
        M.append("<div class=\"people-nav\"><a href=\"/cipai/\">← 全部词牌</a> <a href=\"/poets/\">诗人小传 →</a></div>")
        M.append("")
        M.append("<p class=\"muted\">格律说明为本站原创整理，依据传统公版词学常识；具体平仄与用韵可参王力《诗词格律》等工具书。</p>")
        (out / ("%s.md" % slug)).write_text("\n".join(M) + "\n", encoding="utf-8")
    return len(CIPAI)


def main():
    a = build_poets(); b = build_cipai()
    print("[people] poets %d → site/poets；cipai %d → site/cipai" % (a, b))


if __name__ == "__main__":
    main()