#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 /mengxue/ 与 /wenhua/ 列表与详情页。数据源：chinese-language-k12/data/{mengxue,wenhua}.json"""
import json, os, sys
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
SITE = HERE.parent / "site"
ROOT = Path(os.environ.get("CONTENT_ROOT") or HERE.parent.parent / "chinese-language-k12")
MENG = ROOT / "data" / "mengxue.json"
WENHUA = ROOT / "data" / "wenhua.json"

FEST_SLUGS = ["chunjie", "yuanxiao", "longtaitou", "qingming", "duanwu", "qixi", "zhongqiu", "chongyang", "dongzhi", "laba", "xiaonian", "chuxi"]
ZODIAC_SLUGS = ["shu", "niu", "hu", "tu", "long", "she", "ma", "yang", "hou", "ji", "gou", "zhu"]


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def fm(title, desc):
    return ["---", "title: %s" % title, "description: %s" % desc, "---", ""]


def build_mengxue():
    data = json.loads(MENG.read_text(encoding="utf-8"))
    books = data["books"]
    out = SITE / "mengxue"
    out.mkdir(parents=True, exist_ok=True)
    L = fm("蒙学经典", "三字经、千字文、百家姓、笠翁对韵全文与原创简注，适合儿童诵读与传统文化入门。")
    L += ["# 蒙学经典", "",
          "传统蒙学以简短韵文识字明理，读来朗朗上口。这里收录四部最常用的蒙学读本：<strong>《三字经》</strong>讲教育与经史，<strong>《千字文》</strong>千字不重、涵盖天地人事，<strong>《百家姓》</strong>排列姓氏，<strong>《笠翁对韵》</strong>训练对仗声律。原文均据公版文本整理，简注为本站原创。", "",
          "<div class=\"people-grid\">"]
    for b in books:
        nsec = len(b["sections"])
        nchar = sum(len("".join(s["lines"])) for s in b["sections"])
        L.append("  <a class=\"person-card\" href=\"/mengxue/%s\"><strong>%s</strong><span>%s · %s · %d段 · 约%d字</span><em>原文 + 简注</em></a>" % (
            b["id"], esc(b["title"]), esc(b["dynasty"]), esc(b["author"]), nsec, nchar))
    L += ["</div>", "", "<p class=\"muted\">原文属公有领域；分段、简注与导读为本站原创整理。遇到异体字或版本差异，以通行校本为准。</p>", ""]
    (out / "index.md").write_text("\n".join(L), encoding="utf-8")

    for b in books:
        M = fm(b["title"] + "全文", "%s（%s·%s）全文、分段简注与诵读提示。" % (b["title"], b["dynasty"], b["author"]))
        M += ["# %s" % b["title"], "", "<p class=\"poet-meta\">%s · %s</p>" % (esc(b["dynasty"]), esc(b["author"])), "",
              "<p class=\"poet-bio\">%s</p>" % esc(b["intro"]), "",
              "<div class=\"meng-tools\"><a href=\"/mengxue/\">← 蒙学经典总览</a></div>", ""]
        for i, s in enumerate(b["sections"], 1):
            M.append("## %s" % esc(s["title"]))
            M.append("")
            M.append("<div class=\"meng-text\">")
            for line in s["lines"]:
                M.append("<p>%s</p>" % esc(line))
            M.append("</div>")
            M.append("")
            notes = s.get("notes") or []
            if notes:
                M.append("<div class=\"meng-notes\"><strong>简注</strong><ul>")
                for n in notes:
                    M.append("<li><b>%s</b>：%s</li>" % (esc(n["term"]), esc(n["gloss"])))
                M.append("</ul></div>")
                M.append("")
        M += ["<div class=\"people-nav\"><a href=\"/mengxue/\">← 蒙学经典总览</a> <a href=\"/wenhua/\">文化常识 →</a></div>", "",
              "<p class=\"muted\">原文：%s。</p>" % esc(b.get("source", "公版文本")), ""]
        (out / ("%s.md" % b["id"])).write_text("\n".join(M), encoding="utf-8")
    return len(books)


def build_wenhua():
    data = json.loads(WENHUA.read_text(encoding="utf-8"))
    out = SITE / "wenhua"
    out.mkdir(parents=True, exist_ok=True)
    L = fm("文化常识", "中国传统节日 12、十二生肖 12、古代常识 50：称谓礼俗、科举教育、天文历法、地理区划与器物生活。")
    L += ["# 文化常识", "",
          "读古诗文，离不开传统节日、生肖与古代制度名物这些背景知识。本栏目分三类整理：<strong>传统节日</strong>讲节令习俗与相关诗词，<strong>十二生肖</strong>介绍地支、寓意与成语，<strong>古代常识</strong>按称谓礼俗、科举教育、天文历法、地理区划、器物生活五组各收 30 条。", "",
          "<div class=\"people-grid\">",
          "  <a class=\"person-card\" href=\"/wenhua/jieri/\"><strong>传统节日</strong><span>12 个主要节日 · 时间、别名、习俗与诗词</span><em>腊八到除夕，一年节令</em></a>",
          "  <a class=\"person-card\" href=\"/wenhua/shengxiao/\"><strong>十二生肖</strong><span>子鼠丑牛到亥猪 · 地支、寓意与成语</span><em>12 条</em></a>",
          "  <a class=\"person-card\" href=\"/wenhua/changshi/\"><strong>古代常识 150 条</strong><span>称谓礼俗 · 科举教育 · 天文历法 · 地理区划 · 器物生活</span><em>5 类 × 30 条</em></a>",
          "</div>", "", "<p class=\"muted\">本栏目文字为本站据公版文化常识原创整理；所引诗词均为公有领域古典作品。</p>", ""]
    (out / "index.md").write_text("\n".join(L), encoding="utf-8")

    # 节日
    fest = data["festivals"]
    d = out / "jieri"; d.mkdir(parents=True, exist_ok=True)
    L = fm("传统节日", "春节、元宵、清明、端午、七夕、中秋、重阳、冬至、腊八、小年、除夕等 12 个传统节日的时间、习俗与诗词。")
    L += ["# 传统节日", "", "按农历时序排列的 12 个传统节日，点开可看时间、别名、主要习俗与相关诗词名句。", "", "<div class=\"people-grid\">"]
    for i, f in enumerate(fest):
        L.append("  <a class=\"person-card\" href=\"/wenhua/jieri/%s\"><strong>%s</strong><span>%s · %s</span><em>%s</em></a>" % (
            FEST_SLUGS[i], esc(f["name"]), esc(f["date"]), esc(f["alias"]), esc(f["customs"][0])))
    L += ["</div>", "", "<div class=\"people-nav\"><a href=\"/wenhua/\">← 文化常识</a> <a href=\"/wenhua/shengxiao/\">十二生肖 →</a></div>", ""]
    (d / "index.md").write_text("\n".join(L), encoding="utf-8")
    for i, f in enumerate(fest):
        slug = FEST_SLUGS[i]; prev = fest[(i - 1) % len(fest)]; pslug = FEST_SLUGS[(i - 1) % len(fest)]
        nxt = fest[(i + 1) % len(fest)]; nslug = FEST_SLUGS[(i + 1) % len(fest)]
        M = fm(f["name"], "%s：时间%s，别名%s，习俗与相关诗词。" % (f["name"], f["date"], f["alias"]))
        M += ["# %s" % f["name"], "", "<p class=\"poet-meta\">%s · 别名：%s</p>" % (esc(f["date"]), esc(f["alias"])), "",
              "<p class=\"poet-bio\">%s</p>" % esc(f["intro"]), "", "## 主要习俗", ""]
        for c in f["customs"]:
            M.append("- %s" % c)
        M += ["", "## 相关诗词", "", "<blockquote class=\"meng-quote\"><p>%s</p><footer>—— %s</footer></blockquote>" % (esc(f["quote"]), esc(f["quoteFrom"])), "",
              "<div class=\"people-nav\"><a href=\"/wenhua/jieri/%s\">← %s</a> <a href=\"/wenhua/jieri/\">全部节日</a> <a href=\"/wenhua/jieri/%s\">%s →</a></div>" % (
                  pslug, esc(prev["name"]), nslug, esc(nxt["name"])), "",
              "<p class=\"muted\">节日知识为本站原创整理；诗词属公有领域，引用时以通行版本为准。</p>", ""]
        (d / ("%s.md" % slug)).write_text("\n".join(M), encoding="utf-8")

    # 生肖
    zod = data["zodiac"]
    d = out / "shengxiao"; d.mkdir(parents=True, exist_ok=True)
    L = fm("十二生肖", "十二生肖的地支、排序、文化寓意与相关成语：子鼠、丑牛、寅虎、卯兔、辰龙、巳蛇、午马、未羊、申猴、酉鸡、戌狗、亥猪。")
    L += ["# 十二生肖", "", "十二生肖与十二地支一一相配，十二年循环一次。下面按顺序列出每种生肖的地支、寓意、相关成语与文化常识。", "", "<div class=\"people-grid\">"]
    for i, z in enumerate(zod):
        L.append("  <a class=\"person-card\" href=\"/wenhua/shengxiao/%s\"><strong>%s</strong><span>地支「%s」· 第 %d 位</span><em>%s</em></a>" % (
            ZODIAC_SLUGS[i], esc(z["name"]), esc(z["branch"]), z["order"], esc(z["idiom"])))
    L += ["</div>", "", "<div class=\"people-nav\"><a href=\"/wenhua/\">← 文化常识</a> <a href=\"/wenhua/changshi/\">古代常识 150 →</a></div>", ""]
    (d / "index.md").write_text("\n".join(L), encoding="utf-8")
    for i, z in enumerate(zod):
        slug = ZODIAC_SLUGS[i]; prev = zod[(i - 1) % len(zod)]; pslug = ZODIAC_SLUGS[(i - 1) % len(zod)]
        nxt = zod[(i + 1) % len(zod)]; nslug = ZODIAC_SLUGS[(i + 1) % len(zod)]
        M = fm(z["name"], "生肖%s：地支%s，十二生肖第%d位，寓意%s，相关成语%s。" % (z["name"], z["branch"], z["order"], z["traits"], z["idiom"]))
        M += ["# 生肖%s" % z["name"], "", "<p class=\"poet-meta\">地支「%s」· 十二生肖第 %d 位</p>" % (esc(z["branch"]), z["order"]), "",
              "## 文化寓意", "", "<p class=\"poet-bio\">%s</p>" % esc(z["traits"] + "。" + z["culture"]), "",
              "## 相关成语", "", "- **%s**：以「%s」为喻的常用成语，使用时注意结合语境。" % (esc(z["idiom"]), esc(z["name"])), "",
              "<div class=\"people-nav\"><a href=\"/wenhua/shengxiao/%s\">← 生肖%s</a> <a href=\"/wenhua/shengxiao/\">全部生肖</a> <a href=\"/wenhua/shengxiao/%s\">生肖%s →</a></div>" % (
                  pslug, esc(prev["name"]), nslug, esc(nxt["name"])), "",
              "<p class=\"muted\">生肖文化说明为本站原创整理，属于传统民俗常识，不作命理预测依据。</p>", ""]
        (d / ("%s.md" % slug)).write_text("\n".join(M), encoding="utf-8")

    # 古代常识 50
    common = data["common"]
    d = out / "changshi"; d.mkdir(parents=True, exist_ok=True)
    cats = []
    for c in common:
        if c["cat"] not in cats:
            cats.append(c["cat"])
    L = fm("古代常识 150 条", "称谓礼俗、科举教育、天文历法、地理区划、器物生活五类共 150 条古代文化常识，逐条解释并附关联提示。")
    L += ["# 古代常识 150 条", "", "读古诗文常遇到的制度、名物与典故，这里按五类各收 30 条，每条一段简明解释。可以按分类顺序读，也可以遇到不懂的词语时回来查。"]
    for cat in cats:
        L += ["", "## %s" % cat, "", "<div class=\"people-grid\">"]
        for i, c in enumerate(common):
            if c["cat"] != cat:
                continue
            L.append("  <a class=\"person-card\" href=\"/wenhua/changshi/c%02d\"><strong>%s</strong><span>%s</span><em>约 %d 字</em></a>" % (
                i + 1, esc(c["term"]), esc(c["text"][:38] + ("…" if len(c["text"]) > 38 else "")), len(c["text"])))
        L.append("</div>")
    L += ["", "<div class=\"people-nav\"><a href=\"/wenhua/\">← 文化常识</a> <a href=\"/wenhua/jieri/\">传统节日 →</a></div>", ""]
    (d / "index.md").write_text("\n".join(L), encoding="utf-8")
    for i, c in enumerate(common):
        prev = common[(i - 1) % len(common)]; nxt = common[(i + 1) % len(common)]
        M = fm(c["term"], "%s（%s）：%s" % (c["term"], c["cat"], c["text"][:80]))
        M += ["# %s" % c["term"], "", "<p class=\"poet-meta\">%s</p>" % esc(c["cat"]), "",
              "<p class=\"poet-bio\">%s</p>" % esc(c["text"]), "",
              "<div class=\"people-nav\"><a href=\"/wenhua/changshi/c%02d\">← %s</a> <a href=\"/wenhua/changshi/\">全部常识</a> <a href=\"/wenhua/changshi/c%02d\">%s →</a></div>" % (
                  (i - 1) % len(common) + 1, esc(prev["term"]), (i + 1) % len(common) + 1, esc(nxt["term"])), "",
              "<p class=\"muted\">条目为本站据公版文化常识原创整理，供阅读古诗文与日常学习参考。</p>", ""]
        (d / ("c%02d.md" % (i + 1))).write_text("\n".join(M), encoding="utf-8")
    return len(fest), len(zod), len(common)


if __name__ == "__main__":
    a = build_mengxue(); b = build_wenhua()
    print("[culture] mengxue books %d；wenhua festivals %d / zod %d / common %d" % (a, *b))