#!/usr/bin/env python3
"""
split_classics.py — 把《伤寒论》《金匮要略》原文拆成中医知识库的条文文件

用法示例:
  python split_classics.py 伤寒论.txt --book shl --kb D:/tcm-kb --dry-run
  python split_classics.py 伤寒论.txt --book shl --kb D:/tcm-kb
  python split_classics.py 金匮要略.txt --book jk --kb D:/tcm-kb

输入要求（纯文本，UTF-8 或 GBK 均可）:
  - 每条以条文号开头，如 "12 太阳中风……" / "（12）……" / "12. ……" / "第12条 ……"
  - 篇名独占一行，以 "第X" 结尾，如 "辨太阳病脉证并治上第五" / "痰饮咳嗽病脉证并治第十二"
  - 方名独占一行，以 "方" 结尾，如 "桂枝汤方"；其后的组成、煎服法归入该方
  《金匮要略》每篇条文号从 1 重新开始。

生成内容:
  20-伤寒论/条文/SHL-012.md      (金匮: 30-金匮要略/条文/JK-12-15.md)
  20-伤寒论/篇章/<篇名>.md        篇章目录
  40-方剂/<方名>.md               方剂占位文件（status: stub，带原书方文）

已存在的条文文件默认不覆盖（保留你的笔记），只做两件事：
  - “## 原文”节为空或为“待补原文”时填入原文，同时去掉 status: stub，
    标题若只是编号（如“# SHL-040”）换成正式标题；
  - 补上 frontmatter 里缺少或为空的字段（chapter、篇/六经、aliases 等），已有值不动。
--force 才整篇覆盖。
已存在的方剂/篇章文件只补充缺失的链接，不改动其它内容。
"""
import argparse
import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

BOOKS = {
    "shl": {"name": "伤寒论", "dir": "20-伤寒论", "expected_total": 398},
    "jk": {"name": "金匮要略", "dir": "30-金匮要略", "expected_total": None},
}
FANG_DIR = "40-方剂"

FULLWIDTH = str.maketrans("０１２３４５６７８９", "0123456789")
CJK = r"\u4e00-\u9fff\u3400-\u4dbf"

RE_TIAO = re.compile(
    r"^\s*(?:第\s*)?[（(〔\[]?\s*(\d{1,3})\s*[)）〕\]]?\s*(?:条)?\s*[.、．:：]?\s*(.*)$"
)
RE_CHAPTER = re.compile(rf"^([{CJK}、]{{2,40}}?)第([一二三四五六七八九十百]+)$")
RE_FANG = re.compile(
    rf"^([{CJK}]{{2,14}}?)\s*方\s*(?:[（(〔][^）)〕]*[）)〕])?\s*(?:[：:]\s*(.*))?$"
)
FANG_BAD_START = ("上", "右", "又", "前")

LIUJING = ["太阳", "阳明", "少阳", "太阴", "少阴", "厥阴"]
MAX_GAP = 20  # 条文号一次最多允许跳过多少，超过视为误识别


def cn2int(s):
    digits = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
              "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
    total, cur = 0, 0
    for ch in s:
        if ch in digits:
            cur = digits[ch]
        elif ch == "十":
            total += (cur or 1) * 10
            cur = 0
        elif ch == "百":
            total += (cur or 1) * 100
            cur = 0
    return total + cur


def read_text(path):
    data = Path(path).read_bytes()
    for enc in ("utf-8-sig", "gb18030"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    sys.exit(f"无法识别文件编码: {path}（请另存为 UTF-8）")


def liujing_of(chapter):
    if not chapter:
        return ""
    for j in LIUJING:
        if j in chapter:
            return j
    if "霍乱" in chapter:
        return "霍乱"
    if "差后" in chapter or "阴阳易" in chapter:
        return "差后劳复"
    return ""


# ---------------------------------------------------------------- 解析
def parse(text, book):
    items, warnings = [], []
    chapter, chap_no, cur = None, None, None
    last_n, discarded = 0, 0

    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.translate(FULLWIDTH).strip()
        if not line:
            continue
        nospace = re.sub(r"\s+", "", line)

        m = RE_CHAPTER.match(nospace)
        if m:
            chapter, chap_no = m.group(1), cn2int(m.group(2))
            cur = None
            if book == "jk":
                last_n = 0
            continue

        m = RE_TIAO.match(line)
        if m and m.group(2):
            n = int(m.group(1))
            if last_n < n <= last_n + MAX_GAP:
                if n != last_n + 1:
                    warnings.append(
                        f"第{lineno}行: 条文号从 {last_n} 跳到 {n}"
                        + (f"（{chapter}）" if book == "jk" else ""))
                if book == "jk" and chap_no is None:
                    warnings.append(f"第{lineno}行: 条文 {n} 前没有识别到篇名")
                cur = {"n": n, "chapter": chapter, "chap_no": chap_no or 0,
                       "text": [m.group(2).strip()], "fang": [], "lineno": lineno}
                items.append(cur)
                last_n = n
                continue
            warnings.append(f"第{lineno}行: 行首数字 {n} 不符合顺序（上一条 {last_n}），当作正文处理")

        if cur is None:
            discarded += 1
            continue

        fm = RE_FANG.match(line)
        if fm and not fm.group(1).startswith(FANG_BAD_START):
            body = [fm.group(2).strip()] if fm.group(2) else []
            cur["fang"].append({"name": fm.group(1), "lines": body})
            continue

        if cur["fang"]:
            cur["fang"][-1]["lines"].append(line)
        else:
            cur["text"].append(line)

    for it in items:
        it["text"] = "".join(it["text"])
        it["id"] = (f"SHL-{it['n']:03d}" if book == "shl"
                    else f"JK-{it['chap_no']:02d}-{it['n']:02d}")
        if not it["text"]:
            warnings.append(f"{it['id']}: 条文内容为空")
    return items, warnings, discarded


def find_fang_refs(text, names_by_len):
    """在条文中查找已知方名，长名优先，避免重复匹配。"""
    found, masked = [], text
    for name in names_by_len:
        if name in masked:
            found.append(name)
            masked = masked.replace(name, "\0" * len(name))
    order = {n: text.find(n) for n in found}
    return sorted(found, key=lambda n: order[n])


# ---------------------------------------------------------------- 渲染
def ylist(names):
    return "[" + ", ".join(f'"[[{x}]]"' for x in names) + "]"


def tiao_fields(it, book):
    """条文 frontmatter 字段，按输出顺序排列的 (键, 值) 列表。"""
    bk = BOOKS[book]
    if book == "shl":
        alias = [f"伤寒论第{it['n']}条"]
        extra = [("六经", liujing_of(it["chapter"]))]
    else:
        alias = [f"金匮{it['chapter'] or ''}第{it['n']}条"]
        extra = [("篇", str(it["chap_no"]))]
    return [
        ("id", it["id"]),
        ("type", "条文"),
        ("source", bk["name"]),
        ("chapter", it["chapter"] or ""),
        *extra,
        ("方剂", ylist(it["refs"])),
        ("证候", "[]"), ("症状", "[]"), ("脉象", "[]"),
        ("aliases", "[" + ", ".join(f'"{a}"' for a in alias) + "]"),
        ("tags", "[条文]"),
    ]


def tiao_title(it, book):
    if book == "shl":
        return f"伤寒论 第{it['n']}条"
    return f"金匮要略·{it['chapter'] or ''} 第{it['n']}条"


def finish_stub(text, it, book):
    """原文刚补上的占位文件：去掉 status: stub；标题若只是编号（如“# SHL-040”）就换成正式标题。
    自己改过的标题不动。返回 (新文本, 改了什么)。"""
    lines = text.split("\n")
    done = []
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                break
            if re.match(r"^status\s*:\s*['\"]?stub['\"]?\s*$", lines[i]):
                del lines[i]
                done.append("stub")
                break
    for i, line in enumerate(lines):
        if line.startswith("# "):
            if line[2:].strip() == it["id"]:
                lines[i] = f"# {tiao_title(it, book)}"
                done.append("title")
            break
    return "\n".join(lines), done


def render_tiao(it, book, prev_id, next_id):
    title = tiao_title(it, book)
    fm = "---\n" + "".join(f"{k}: {v}\n" for k, v in tiao_fields(it, book)) + "---\n"
    body = [f"# {title}", "", "## 原文", "", it["text"], ""]
    if it["fang"]:
        body += ["## 附方", ""]
        for f in it["fang"]:
            body += [f"### [[{f['name']}]]", ""] + f["lines"] + [""]
    for h in ("校勘 / 异文", "词解", "注家选注", "相关条文", "我的笔记", "相关笔记"):
        body += [f"## {h}", ""]
    nav = []
    if prev_id:
        nav.append(f"← [[{prev_id}]]")
    if it["chapter"]:
        nav.append(f"[[{it['chapter']}]]")
    if next_id:
        nav.append(f"[[{next_id}]] →")
    body += ["---", " | ".join(nav), ""]
    return fm + "\n".join(body)


def render_fang(name, first_id, fang_lines, ids):
    return (
        "---\n"
        "type: 方剂\n"
        f'出处: "[[{first_id}]]"\n'
        '类方: ""\n组成: ""\n治法: ""\n'
        "status: stub\n"
        "tags: [方剂]\n"
        "---\n"
        f"# {name}\n\n"
        "## 原书方文\n\n"
        f"> 引自 [[{first_id}]]\n\n"
        + "\n".join(fang_lines) + "\n\n"
        "## 方证要点\n\n"
        "## 出现条文\n\n"
        + "\n".join(f"- [[{i}]]" for i in ids) + "\n\n"
        "## 加减变化\n\n## 我的笔记\n\n## 相关笔记\n"
    )


def render_chapter(chapter, book, ids):
    return (
        "---\n"
        "type: 篇章\n"
        f"source: {BOOKS[book]['name']}\n"
        "tags: [篇章]\n"
        "---\n"
        f"# {chapter}\n\n"
        "## 条文\n\n"
        + "\n".join(f"- [[{i}]]" for i in ids) + "\n\n"
        "## 我的笔记\n"
    )


def add_links_under(text, heading, ids):
    """在已有文件的指定小节末尾补上缺失的 [[id]] 链接；返回 (新文本, 新增数)。"""
    lines = text.split("\n")
    try:
        start = lines.index(heading)
    except ValueError:
        lines += ["", heading, ""]
        start = len(lines) - 2
    end = len(lines)
    for i in range(start + 1, len(lines)):
        if lines[i].startswith("#") or lines[i].strip() == "---":
            end = i
            break
    section = "\n".join(lines[start:end])
    new = [f"- [[{i}]]" for i in ids if f"[[{i}]]" not in section]
    if not new:
        return text, 0
    insert_at = end
    while insert_at > start + 1 and lines[insert_at - 1].strip() == "":
        insert_at -= 1
    lines[insert_at:insert_at] = new
    return "\n".join(lines), len(new)


def fill_frontmatter(text, fields):
    """已存在的文件：补上 frontmatter 里缺少的字段（没有这个键，或值为空）；
    已有值的字段不动。没有 frontmatter 就新建。返回 (新文本, 补了哪些键)。"""
    lines = text.split("\n")
    end = None
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                end = i
                break
    if end is None:
        lines[0:0] = ["---", "---"]
        end = 1
    added = []
    for key, value in fields:
        if value in ("", None):
            continue
        hit = None
        for i in range(1, end):
            if re.match(rf"^{re.escape(key)}\s*:", lines[i]):
                hit = i
                break
        if hit is not None:
            cur = lines[hit].split(":", 1)[1].strip().strip('"').strip("'")
            if cur:
                continue
            lines[hit] = f"{key}: {value}"
        else:
            lines.insert(end, f"{key}: {value}")
            end += 1
        added.append(key)
    return "\n".join(lines), added


PLACEHOLDER_ORIG = {"", "（待补原文）", "(待补原文)", "待补原文"}


def fill_original(text, orig):
    """已存在的条文文件：只在“## 原文”节为空或只有“待补原文”时填入原文；返回 (新文本, 是否改动)。
    原文节已有内容的不动；没有原文节的，在一级标题后（没有标题就在 frontmatter 后）插入。"""
    lines = text.split("\n")
    try:
        start = lines.index("## 原文")
    except ValueError:
        pos = 0
        if lines and lines[0].strip() == "---":
            for i in range(1, len(lines)):
                if lines[i].strip() == "---":
                    pos = i + 1
                    break
        for i in range(pos, len(lines)):
            if lines[i].startswith("# "):
                pos = i + 1
                break
        block = ["", "## 原文", "", orig]
        if pos >= len(lines) or lines[pos].strip():
            block.append("")
        lines[pos:pos] = block
        return "\n".join(lines), True
    end = len(lines)
    for i in range(start + 1, len(lines)):
        if lines[i].startswith("#") or lines[i].strip() == "---":
            end = i
            break
    current = "".join(l.strip() for l in lines[start + 1:end])
    if current not in PLACEHOLDER_ORIG:
        return text, False
    lines[start + 1:end] = ["", orig, ""]
    return "\n".join(lines), True


def write(path, content, dry):
    if not dry:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")


# ---------------------------------------------------------------- 主程序
def main():
    ap = argparse.ArgumentParser(description="拆分伤寒论/金匮要略原文为知识库条文文件")
    ap.add_argument("input", help="原文 txt 文件")
    ap.add_argument("--book", choices=BOOKS, required=True, help="shl=伤寒论, jk=金匮要略")
    ap.add_argument("--kb", required=True, help="知识库根目录")
    ap.add_argument("--force", action="store_true", help="覆盖已存在的条文文件")
    ap.add_argument("--dry-run", action="store_true", help="只检查和报告，不写文件")
    args = ap.parse_args()

    book, kb, dry = args.book, Path(args.kb), args.dry_run
    items, warnings, discarded = parse(read_text(args.input), book)
    if not items:
        sys.exit("没有识别到任何条文，请检查条文号格式。")

    # 方剂登记：方名 -> 首见条文、方文、出现条文
    fang = {}
    for it in items:
        for f in it["fang"]:
            fang.setdefault(f["name"], {"first": it["id"], "lines": f["lines"], "ids": []})
    names_by_len = sorted(fang, key=len, reverse=True)
    for it in items:
        refs = find_fang_refs(it["text"], names_by_len)
        for f in it["fang"]:
            if f["name"] not in refs:
                refs.append(f["name"])
        it["refs"] = refs
        for r in refs:
            if it["id"] not in fang[r]["ids"]:
                fang[r]["ids"].append(it["id"])

    bdir = kb / BOOKS[book]["dir"]
    stats = {"tiao_new": 0, "tiao_fill": 0, "tiao_fm": 0, "tiao_skip": 0, "fang_new": 0, "fang_upd": 0,
             "chap_new": 0, "chap_upd": 0}

    # 条文
    for i, it in enumerate(items):
        p = bdir / "条文" / f"{it['id']}.md"
        if p.exists() and not args.force:
            old = p.read_text(encoding="utf-8")
            new_text, orig_changed = fill_original(old, it["text"])
            new_text, keys = fill_frontmatter(new_text, tiao_fields(it, book))
            if orig_changed:
                stats["tiao_fill"] += 1
                new_text, _ = finish_stub(new_text, it, book)
            if keys:
                stats["tiao_fm"] += 1
            if new_text != old:
                write(p, new_text, dry)
            else:
                stats["tiao_skip"] += 1
            continue
        prev_id = items[i - 1]["id"] if i > 0 else None
        next_id = items[i + 1]["id"] if i + 1 < len(items) else None
        write(p, render_tiao(it, book, prev_id, next_id), dry)
        stats["tiao_new"] += 1

    # 方剂
    for name, info in fang.items():
        p = kb / FANG_DIR / f"{name}.md"
        if p.exists():
            new_text, added = add_links_under(p.read_text(encoding="utf-8"), "## 出现条文", info["ids"])
            if added:
                write(p, new_text, dry)
                stats["fang_upd"] += 1
        else:
            write(p, render_fang(name, info["first"], info["lines"], info["ids"]), dry)
            stats["fang_new"] += 1

    # 篇章
    chapters = {}
    for it in items:
        if it["chapter"]:
            chapters.setdefault(it["chapter"], []).append(it["id"])
    for ch, ids in chapters.items():
        p = bdir / "篇章" / f"{ch}.md"
        if p.exists():
            new_text, added = add_links_under(p.read_text(encoding="utf-8"), "## 条文", ids)
            if added:
                write(p, new_text, dry)
                stats["chap_upd"] += 1
        else:
            write(p, render_chapter(ch, book, ids), dry)
            stats["chap_new"] += 1

    # 报告
    print(f"{'[DRY RUN] ' if dry else ''}{BOOKS[book]['name']}：识别条文 {len(items)} 条，"
          f"篇章 {len(chapters)} 篇，方剂 {len(fang)} 首")
    total = BOOKS[book]["expected_total"]
    if total:
        got = {it["n"] for it in items}
        missing = [n for n in range(1, total + 1) if n not in got]
        if missing:
            shown = ", ".join(map(str, missing[:30])) + (" …" if len(missing) > 30 else "")
            print(f"  ⚠ 缺少 {len(missing)} 条: {shown}")
        else:
            print(f"  ✓ 1–{total} 条齐全")
    print(f"  条文: 新建 {stats['tiao_new']}，补原文 {stats['tiao_fill']}，"
          f"补字段 {stats['tiao_fm']}，无需改动 {stats['tiao_skip']}")
    print(f"  方剂: 新建 {stats['fang_new']}，补链接 {stats['fang_upd']}")
    print(f"  篇章: 新建 {stats['chap_new']}，补链接 {stats['chap_upd']}")
    no_fang = [it["id"] for it in items if not it["refs"]]
    print(f"  未关联方剂的条文: {len(no_fang)} 条（多为论述条文，属正常）")
    if discarded:
        print(f"  忽略的行（首条之前或无编号篇章中）: {discarded} 行")
    if warnings:
        print(f"  警告 {len(warnings)} 条:")
        for w in warnings[:50]:
            print("   -", w)
        if len(warnings) > 50:
            print(f"   … 另有 {len(warnings) - 50} 条")


if __name__ == "__main__":
    main()
