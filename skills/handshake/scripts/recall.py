#!/usr/bin/env python3
"""按需读取项目 STATUS，只有显式 --append 才写入日志。"""

from __future__ import annotations

import argparse
import math
import re
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

STATUS = Path("docs/codex/STATUS.md")
STAMP = r"\d{4}-\d\d-\d\d[ T]\d\d:\d\d"
ENTRY = re.compile(r"^#{1,4}\s+(?:(?:Session Log|会话日志)\s*[-—:]\s*)?(" + STAMP + ")", re.I)
BULLET = re.compile(r"^[-*] +(" + STAMP + ")")
LOG = re.compile(r"^##\s+(?:Session Log|会话日志|会话记录|工作日志)\s*$", re.I)
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
GROUPS = (
    ("current", r"current|snapshot|当前(?:状态|快照|目标|进度|工作)|快照|现状|项目状态"),
    ("next", r"next|下一步|后续"),
    ("todo", r"(?:active )?todo|待办|未完成"),
    ("risk", r"risk|block|风险|阻塞|阻碍"),
    ("decisions", r"(?:durable )?decision|决策|约束"),
    ("checks", r"verif|test|验证|测试"),
    ("git", r"git|synchronization|同步状态"),
)


@dataclass
class Block:
    line: int
    text: str
    kind: str
    stamp: str = ""

    @property
    def body(self):
        return self.text.partition("\n")[2].strip() or self.text

    @property
    def key(self):
        return self.stamp, self.line


def parse(raw, *, strict=False):
    """兼容标准快照、中文标题、倒序时间列表及无 Session Log 的旧记录。"""
    lines = raw.split("\n")
    marks = []
    fence = ""
    in_log = False
    in_preamble = True
    heading_log = False
    for i, line in enumerate(lines):
        if fence:
            if re.fullmatch(r" {0,3}" + fence[0] + "{" + str(len(fence)) + r",}\s*", line):
                fence = ""
            continue
        token = FENCE.match(line)
        if token:
            fence = token[1]
            continue
        if line.startswith("## "):
            in_preamble = False
        if LOG.match(line):
            in_log = True
            marks.append((i, "log", ""))
            continue
        match = ENTRY.match(line)
        if match and in_log:
            heading_log = True
        if not match and (in_preamble or (in_log and not heading_log)):
            match = BULLET.match(line)
        if match:
            marks.append((i, "entry", match[1].replace("T", " ")))
        elif line.startswith("## ") or i == 0:
            title = line.lstrip("# ").casefold()
            kind = next((k for k, pat in GROUPS if re.match(pat, title)), "other")
            marks.append((i, kind if not in_log else "other", ""))
    if strict and fence:
        raise ValueError("unfinished Markdown fence")
    if not marks or marks[0][0]:
        marks.insert(0, (0, "other", ""))
    blocks = []
    for j, (i, kind, stamp) in enumerate(marks):
        end = marks[j + 1][0] if j + 1 < len(marks) else len(lines)
        text = "\n".join(lines[i:end]).rstrip()
        if text:
            blocks.append(Block(i + 1, text, kind, stamp))
    return blocks


def compact(text):
    return " ".join(text.split())


def identity(block):
    # 检索去重不合并不同分钟的同类结果。
    return compact(block.text)


def excerpt(text, size, center=0):
    if len(text) <= size:
        return text
    start = min(max(center - size // 3, 0), len(text) - size + 1)
    prefix = "…" if start else ""
    segment = prefix + text[start:start + size - len(prefix)]
    return segment if start + size - len(prefix) >= len(text) else segment[:-1] + "…"


def render(rows, budget):
    """按优先级保留每个栏目的空间，长条目只截显示内容。"""
    rows = rows[:max(1, (budget + 1) // 80)]
    budget -= len(rows) - 1
    output = []
    for i, (label, text, center) in enumerate(rows):
        share = budget // (len(rows) - i)
        line = label + " " + excerpt(text, share - len(label) - 1, center)
        budget -= len(line)
        output.append(line)
    return "\n".join(output)


def overview(blocks, budget):
    entries = sorted((b for b in blocks if b.stamp), key=lambda b: b.key, reverse=True)
    rows = []
    seen = set()
    for kind, _ in GROUPS:
        group = [b for b in blocks if b.kind == kind]
        if not group:
            continue
        b = group[0]
        lines = [line.strip() for line in b.body.splitlines() if line.strip()]
        if kind == "todo":
            lines = [s for s in lines if re.match(r"[-*] \[ \]", s)] or lines
        if kind == "current" and len(lines) > 1:
            # 同时保留目标和下一步，避免任一超长字段挤掉其他状态。
            step = [s for s in lines if re.search(r"next (?:recommended )?step|下一步", s, re.I)]
            main = [s for s in lines if s not in step]
            cap = max(36, budget // 28)
            lines = [excerpt(s, cap) for s in main[:1] + step + main[1:]]
        value = compact(" ".join(lines))
        if kind in ("checks", "decisions") and len(value) > budget // 5:
            rows.append((f"[{kind} L{b.line}]", value, len(value)))
        else:
            rows.append((f"[{kind} L{b.line}]", value, 0))
        seen.add(b.line)
    if not rows and blocks[0].kind == "other" and (not entries or "\n" in blocks[0].text):
        rows.append(("[head L1]", compact(blocks[0].text), 0))
    # 旧项目常把同一次工作既写在文件头又写成日志，正文优先。
    headings = {b.stamp for b in entries if ENTRY.match(b.text)}
    unique = set()
    for b in entries:
        if b.stamp in headings and BULLET.match(b.text):
            continue
        key = identity(b)
        if key in unique:
            continue
        unique.add(key)
        rows.append((f"[recent L{b.line}]", compact(b.text), 0))
        if len(unique) == 2:
            break
    if not entries:
        # 非标准日志至少给出末尾线索，不能因找不到日期而误报空记录。
        last = blocks[-1]
        if last.kind != "log" and last.line not in seen and (len(blocks) > 1 or len(last.text) > budget):
            tail = compact(last.text)
            rows.append((f"[tail L{last.line}]", tail, len(tail)))
    if len(rows) > (budget + 1) // 80:
        rows.sort(key=lambda row: row[0].split()[0] not in ("[current", "[recent"))
    return render(rows, budget)


def tokens(text):
    for part in re.findall(r"[\u3400-\u9fff]+|[a-z0-9]+", text.casefold()):
        if len(part) > 1 and part[0] >= "\u3400":
            yield from (part[i:i + 2] for i in range(len(part) - 1))
        else:
            yield part


def search(blocks, query, limit, budget):
    """按整句、词项覆盖和稀有度排序。同分优先新记录，摘录围绕命中位置。"""
    phrase = compact(query).casefold()
    terms = set(tokens(phrase))
    matches = []
    freq = Counter()
    for b in blocks:
        text = b.text
        lower = text.casefold()
        hits = terms.intersection(tokens(lower))
        exact = lower.find(phrase)
        if exact < 0 and not hits:
            continue
        freq.update(hits)
        matches.append((b, text, exact, hits))
    ranked = []
    for b, text, exact, hits in matches:
        weights = {t: math.log1p(len(blocks) / freq[t]) for t in sorted(hits)}
        rank = (exact >= 0, len(hits), sum(weights.values()), b.key)
        pos = exact if exact >= 0 else text.casefold().find(max(weights, key=weights.get))
        ranked.append((rank, b, text, pos))
    rows = []
    seen = set()
    for _, b, text, pos in sorted(ranked, key=lambda item: item[0], reverse=True):
        key = identity(b)
        if key in seen:
            continue
        seen.add(key)
        # 超长段落的引用直接带字符偏移，展开时无需从段首翻页。
        offset = max(0, pos - min(160, budget // 3)) if pos > budget // 2 else 0
        ref = f"L{b.line}" + (f":{offset}" if offset else "")
        rows.append((f"[{ref}]", compact(text), len(compact(text[:pos]))))
        if len(rows) == limit:
            break
    return render(rows, budget) or "No matches."


def expand(blocks, ref, budget):
    match = re.fullmatch(r"L?(\d+)(?::(\d+))?", ref)
    if not match:
        raise ValueError("expected L<line>[:offset]")
    line, offset = int(match[1]), int(match[2] or 0)
    b = next((b for b in blocks if b.line == line), None)
    if b is None or offset >= len(b.text):
        raise ValueError("unknown block or offset; repeat search")
    text = b.text[offset:]
    if len(text) <= budget:
        return text
    size = budget - 40
    return text[:size] + f"\n[next --expand L{line}:{offset + size}]"


def append(path, entry):
    """仅追加一条完整的标准记录。重复提交时不改动原文件。"""
    entry = entry.replace("\r\n", "\n").strip()
    match = ENTRY.match(entry)
    if not match or not entry.startswith("### ") or len(parse(entry, strict=True)) != 1:
        raise ValueError("expected one ### YYYY-MM-DD HH:MM - agent entry")
    datetime.strptime(match[1].replace("T", " "), "%Y-%m-%d %H:%M")
    if not entry.partition("\n")[2].strip():
        raise ValueError("empty entry")
    with path.open("r+b") as f:
        # 同一文件的并发追加串行处理，避免重复写、覆盖或留下锁文件。
        if sys.platform == "win32":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX)
        data = f.read()
        text = data.decode("utf-8-sig").replace("\r\n", "\n")
        blocks = parse(text, strict=True)
        if not any(b.kind == "log" for b in blocks):
            raise ValueError("missing ## Session Log; preserve custom layout manually")
        if any(b.text == entry for b in blocks):
            return "Already recorded."
        newline = "\r\n" if b"\r\n" in data else "\n"
        suffix = "\n" * max(0, 2 - (len(text) - len(text.rstrip("\n"))))
        f.seek(0, 2)
        f.write((suffix + entry + "\n").replace("\n", newline).encode("utf-8"))
    return "Appended."


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, nargs="?", default=Path.cwd())
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--search", metavar="WORDS")
    mode.add_argument("--expand", metavar="L123[:OFFSET]")
    mode.add_argument("--append", action="store_true", help="从标准输入追加一条 UTF-8 日志")
    parser.add_argument("--budget", type=int, default=2400, help="输出字符上限，默认 2400")
    parser.add_argument("--limit", type=int, default=4)
    args = parser.parse_args()
    if args.budget < 160 or args.limit < 1:
        parser.error("budget >= 160 and limit >= 1 required")
    project = args.project.resolve()
    path = project / STATUS
    try:
        if project not in path.resolve().parents:
            raise ValueError("STATUS must be inside the target project")
        if args.append:
            result = append(path, sys.stdin.buffer.read().decode("utf-8-sig"))
        else:
            blocks = parse(path.read_text(encoding="utf-8-sig"))
            if not blocks:
                raise ValueError("empty STATUS.md")
            if args.search is not None:
                if not args.search.strip():
                    raise ValueError("empty query")
                result = search(blocks, args.search, args.limit, args.budget - 1)
            elif args.expand is not None:
                result = expand(blocks, args.expand, args.budget - 1)
            else:
                result = overview(blocks, args.budget - 1)
        sys.stdout.buffer.write((result + "\n").encode("utf-8"))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
