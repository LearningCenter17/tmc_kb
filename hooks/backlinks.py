"""
MkDocs hook：实体页“## 相关笔记”按类型自动分组（在 mkdocs.yml 的 hooks: 中启用）

源文件不动，只改渲染结果。分组依据是被链接笔记的 frontmatter：
- 主讲：笔记的 `主题` 字段包含本页
- 医案 / 方证比较 / 课程笔记 / 笔记 / 条文 / 其他：按笔记的 `type`
- 说明以“提及”结尾、又不是主讲的：收进折叠块“仅提及（N 篇）”
条目不多（≤ 3 条）时保持原样。
"""
import re

from mkdocs.plugins import event_priority

FM = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.S)
ITEM = re.compile(r"^- \[\[([^\]|#]+)(?:[#|][^\]]*)?\]\]\s*(?:—\s*(.*))?$")
ORDER = ["主讲", "医案", "方证比较", "课程笔记", "笔记", "条文", "其他"]
MIN_ITEMS = 4

_index = {}   # 文件名（不含 .md）-> (type, {主题…})


def _meta(path):
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read(4000)
    except OSError:
        return "", set()
    m = FM.match(text)
    if not m:
        return "", set()
    fm = m.group(1)
    t = re.search(r"^type:\s*(.*)$", fm, re.M)
    topics = re.search(r"^主题:\s*(.*)$", fm, re.M)
    names = set(re.findall(r"\[\[([^\]|#]+)", topics.group(1))) if topics else set()
    return (t.group(1).strip().strip('"') if t else ""), names


def on_files(files, config):
    _index.clear()
    for f in files:
        if f.src_uri.endswith(".md"):
            stem = f.src_uri.rsplit("/", 1)[-1][:-3]
            _index[stem] = _meta(f.abs_src_path)
    return files


def _group_of(slug, page_name):
    typ, topics = _index.get(slug, ("", set()))
    if page_name in topics:
        return "主讲"
    if typ in ("医案", "方证比较", "课程笔记", "笔记", "条文"):
        return typ
    return "其他"


@event_priority(100)   # 早于 obsidian-bridge，趁 [[链接]] 还是原样时处理
def on_page_markdown(markdown, page, config, files):
    if page.file.src_uri.startswith("90-"):
        return markdown
    m = re.search(r"^## 相关笔记[ \t]*\n", markdown, re.M)
    if not m:
        return markdown
    start = m.end()
    nxt = re.search(r"^## ", markdown[start:], re.M)
    end = start + nxt.start() if nxt else len(markdown)
    lines = [l for l in markdown[start:end].splitlines() if l.strip()]
    items, keep = [], []
    for l in lines:
        mm = ITEM.match(l.strip())
        (items if mm else keep).append((l.strip(), mm))
    if len(items) < MIN_ITEMS:
        return markdown

    page_name = page.file.src_uri.rsplit("/", 1)[-1][:-3]
    groups = {g: [] for g in ORDER}
    mentions = []
    for line, mm in items:
        slug, rel = mm.group(1).strip(), (mm.group(2) or "").strip()
        g = _group_of(slug, page_name)
        if g != "主讲" and rel.endswith("提及"):
            mentions.append(line)
        else:
            groups[g].append(line)

    out = [l for l, _ in keep]
    for g in ORDER:
        if groups[g]:
            out += ["", f"### {g}", ""] + groups[g]
    if mentions:
        out += ["", f'??? note "仅提及（{len(mentions)} 篇）"', ""] + ["    " + l for l in mentions]
    block = "\n".join(out).strip("\n") + "\n\n"
    return markdown[:start] + "\n" + block + markdown[end:]
