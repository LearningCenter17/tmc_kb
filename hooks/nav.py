"""
MkDocs 导航整理 hook（在 mkdocs.yml 的 hooks: 中启用）

1. 去掉目录名的数字前缀：“20-伤寒论” → “伤寒论”，“00-index” → “索引”
2. “条文”目录按 frontmatter 的 chapter 分组，每篇一个可折叠小节，篇按首条编号排序
3. 条文在导航里显示为“12 太阳中风，阳浮而阴弱…”（编号 + 原文开头）
4. “篇章”目录不进导航（篇章页仍会生成，条文底部的篇名链接可以打开）
5. PINYIN_SORT 里的目录（方剂、中药）按标题拼音排序
"""
import re

from pypinyin import Style, lazy_pinyin, load_phrases_dict, load_single_dict

from mkdocs.structure.nav import Section
from mkdocs.structure.pages import Page

PREFIX = re.compile(r"^\d+[\s\-_.]*")
RENAME = {"index": "索引"}
NAV_LABEL_CHARS = 12  # 导航里显示的原文字数

PINYIN_SORT = {"方剂", "中药"}  # 按拼音排序的目录（去前缀后的名字）

# 方药名里的多音字，pypinyin 默认读音不对的在这里校正
load_single_dict({
    ord("术"): "zhú",   # 白术、枳术、加术
    ord("参"): "shēn",  # 参苏饮、紫参
    ord("豉"): "chǐ",   # 栀子豉汤、葱豉汤
    ord("调"): "tiáo",  # 调胃承气汤、川芎茶调散
    ord("还"): "huán",  # 还少丹
})
load_phrases_dict({"射干": [["shè"], ["gān"]]})

FM = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.S)


def _clean(title):
    t = PREFIX.sub("", title or "").strip()
    return RENAME.get(t.lower(), t) or title


def _read(page):
    try:
        with open(page.file.abs_src_path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def _tiao_info(page):
    """从条文文件读取 (篇名, 篇号, 条号, 导航标题)。"""
    text = _read(page)
    m = FM.match(text)
    fm = m.group(1) if m else ""
    body = text[m.end():] if m else text

    def field(name):
        mm = re.search(rf"^{name}:\s*(.*)$", fm, re.M)
        return mm.group(1).strip().strip('"') if mm else ""

    chapter = field("chapter") or "未分篇"
    chap_no = int(field("篇") or 0)
    nums = re.findall(r"\d+", page.file.name)
    n = int(nums[-1]) if nums else 0

    orig = ""
    mm = re.search(r"^## 原文\s*\n+(.+?)\s*$", body, re.M)
    if mm:
        orig = mm.group(1).strip()
    snippet = orig[:NAV_LABEL_CHARS] + ("…" if len(orig) > NAV_LABEL_CHARS else "")
    label = f"{n} {snippet}".strip()
    return chapter, chap_no, n, label


def _group_tiao(section):
    pages = [c for c in section.children if isinstance(c, Page)]
    others = [c for c in section.children if not isinstance(c, Page)]
    groups = {}
    for p in pages:
        chapter, chap_no, n, label = _tiao_info(p)
        p.title = label
        g = groups.setdefault(chapter, {"key": (chap_no, n), "pages": []})
        g["key"] = min(g["key"], (chap_no, n))
        g["pages"].append((n, p))

    new_children = []
    for chapter, g in sorted(groups.items(), key=lambda kv: kv[1]["key"]):
        kids = [p for _, p in sorted(g["pages"], key=lambda x: x[0])]
        sec = Section(chapter, kids)
        for k in kids:
            k.parent = sec
        sec.parent = section
        new_children.append(sec)
    section.children = new_children + others


def _pinyin_key(item):
    # 导航阶段页面标题还没读出来，用文件名（方名）排序
    title = item.file.name if isinstance(item, Page) else (item.title or "")
    # 先按无调拼音，再按带调拼音，最后按原字，保证顺序稳定
    return (
        lazy_pinyin(title, style=Style.NORMAL),
        lazy_pinyin(title, style=Style.TONE3),
        title,
    )


def _sort_pinyin(section):
    index = [c for c in section.children if isinstance(c, Page) and c.is_index]
    rest = [c for c in section.children if c not in index]
    section.children = index + sorted(rest, key=_pinyin_key)


def _walk(items, parent=None):
    kept = []
    for item in items:
        if isinstance(item, Section):
            raw = PREFIX.sub("", item.title or "")
            if raw == "篇章":
                continue
            item.title = _clean(item.title)
            if raw == "条文":
                _group_tiao(item)
            else:
                item.children = _walk(item.children, item)
                if raw in PINYIN_SORT:
                    _sort_pinyin(item)
        kept.append(item)
    return kept


def _flatten(items):
    for item in items:
        if isinstance(item, Page):
            yield item
        elif isinstance(item, Section):
            yield from _flatten(item.children)


def on_nav(nav, config, files):
    nav.items = _walk(nav.items)
    # 按新导航顺序重建页面列表和“上一页/下一页”
    nav.pages = list(_flatten(nav.items))
    for i, p in enumerate(nav.pages):
        p.previous_page = nav.pages[i - 1] if i > 0 else None
        p.next_page = nav.pages[i + 1] if i + 1 < len(nav.pages) else None
    return nav
