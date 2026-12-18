#!/usr/bin/env python3
"""按需读取项目 STATUS，只有显式 --append 才写入日志。"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from recall_index import (
    FENCE, GAP, MARKER, STATES, clean as compact, gap_strength, hints, ledger, resolution_links,
    search, short, state_view, visible_lines,
)

STATUS = Path("docs/codex/STATUS.md")
STAMP = r"\d{4}-\d\d-\d\d[ T]\d\d:\d\d"
ENTRY = re.compile(r"^#{1,4}\s+(?:(?:Session Log|会话日志)\s*[-—:]\s*)?(" + STAMP + ")", re.I)
BULLET = re.compile(r"^[-*] +(" + STAMP + ")")
LOG = re.compile(r"^##\s+(?:Session Log|会话日志|会话记录|工作日志)\s*$", re.I)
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


def render(rows, budget):
    """按优先级保留每个栏目的空间，长条目只截显示内容。"""
    rows = rows[:max(1, (budget + 1) // 80)]
    budget -= len(rows) - 1
    output = []
    for i, (label, text, center) in enumerate(rows):
        share = budget // (len(rows) - i)
        line = label + " " + short(text, share - len(label) - 1, center)
        budget -= len(line)
        output.append(line)
    return "\n".join(output)


def overview(blocks, budget):
    entries = sorted((b for b in blocks if b.stamp), key=lambda b: b.key, reverse=True)
    records = ledger(blocks)

    def is_tagged(line):
        match = MARKER.match(line)
        return match and match[1] in STATES

    pins = list(hints(blocks, records))
    rows = pins[:4]
    if len(pins) > 4:
        rows.append(("[more]", f"{len(pins) - 4} more rules/tasks; use --state or --search", 0))
    seen = set()
    # 倒序更新在文件头、快照缺失时，后面的无日期旧章节不能当作最新计划。
    first_event = min((b.line for b in entries), default=10**12)
    for kind, _ in GROUPS:
        group = [b for b in blocks if b.kind == kind]
        if not group:
            continue
        b = group[0]
        if b.line > first_event and kind in ("next", "checks", "git", "current"):
            continue
        lines = [line.strip() for line in visible_lines(b.body.splitlines()) if line.strip()]
        lines = [s for s in lines if not is_tagged(s)]
        if not lines:
            continue
        if kind == "todo":
            lines = [s for s in lines if not re.match(r"[-*] \[[xX]\]", s)]
            if not lines:
                continue
            lines = [s for s in lines if re.match(r"[-*] \[ \]", s)] or lines
        if kind == "current" and len(lines) > 1:
            # 同时保留目标和下一步，避免任一超长字段挤掉其他状态。
            step = [s for s in lines if re.search(r"next (?:recommended )?step|下一步", s, re.I)]
            main = [s for s in lines if s not in step]
            cap = max(36, budget // 28)
            lines = [short(s, cap) for s in main[:1] + step + main[1:]]
        value = compact(" ".join(lines))
        if kind in ("checks", "decisions") and len(value) > budget // 5:
            rows.append((f"[{kind} L{b.line}]", value, len(value)))
        else:
            rows.append((f"[{kind} L{b.line}]", value, 0))
        seen.add(b.line)
    if not rows and not records and blocks[0].kind == "other" and (not entries or "\n" in blocks[0].text):
        rows.append(("[head L1]", compact(blocks[0].text), 0))
    # 旧项目常把同一次工作既写在文件头又写成日志，正文优先。
    headings = {b.stamp for b in entries if ENTRY.match(b.text)}
    unique = set()
    latest = entries[0] if entries else None
    links = resolution_links(blocks)
    compact_log = entries and not any(b.kind == "current" and b.line < first_event for b in blocks)
    for b in entries:
        if b.stamp in headings and BULLET.match(b.text):
            continue
        key = compact(b.text)
        if key in unique:
            continue
        if b.line in links:
            continue
        # ID 的状态只从归并后的台账展示，不从倒序历史带回已失效的标签。
        remaining = [line for line in b.text.splitlines() if line.strip() and not is_tagged(line)]
        if len(remaining) == 1 and any(is_tagged(line) for line in b.body.splitlines()):
            continue
        unique.add(key)
        brief = compact(" ".join(remaining))
        if compact_log:
            brief = short(brief, 480)
        rows.append((f"[recent L{b.line}]", brief, 0))
        if len(unique) == 2:
            break
    if compact_log:
        # 近期缺口是带来源的线索，不等同于新增任务。
        for b in entries[:12]:
            if b.stamp[:10] != latest.stamp[:10] or BULLET.match(b.text):
                continue
            candidates = (s for s in visible_lines(b.body.splitlines()) if not is_tagged(s))
            gap = max(candidates, key=gap_strength, default="")
            if gap_strength(gap) and not any(gap in r[1] for r in rows) and not GAP.search(b.text.partition("\n")[0]):
                rows.append((f"[check? L{b.line}]", short(gap, 170), 0))
                if sum(label.startswith("[check?") for label, _, _ in rows) == 2:
                    break
    if not entries:
        # 非标准日志至少给出末尾线索，不能因找不到日期而误报空记录。
        last = blocks[-1]
        if not records and last.kind != "log" and last.line not in seen and (len(blocks) > 1 or len(last.text) > budget):
            tail = compact(last.text)
            rows.append((f"[tail L{last.line}]", tail, len(tail)))
    if len(rows) > (budget + 1) // 80:
        rows.sort(key=lambda row: row[0].split()[0] not in ("[current", "[recent"))
    return render(rows, budget) or "No active snapshot. Use --state or --search."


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
    boundary = text.rfind("\n", 0, size)
    if boundary >= 0 and text[boundary + 1:].lstrip().startswith("|"):
        size = boundary + 1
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
    mode.add_argument("--probe", metavar="QUESTION", help="先读短证据，由 Agent 判断是否改写补查")
    parser.add_argument("--anchor", metavar="TEXT", help="仅查包含指定原文的章节")
    mode.add_argument("--expand", metavar="L123[:OFFSET]")
    mode.add_argument("--state", action="store_true", help="按稳定 ID 查看每条记录的最新状态")
    parser.add_argument("--skip", type=int, default=0)
    mode.add_argument("--append", action="store_true", help="从标准输入追加一条 UTF-8 日志")
    parser.add_argument("--budget", type=int, default=2400, help="输出字符上限，默认 2400")
    parser.add_argument("--limit", type=int, default=4)
    args = parser.parse_args()
    if args.budget < 160 or args.limit < 1:
        parser.error("budget >= 160 and limit >= 1 required")
    if args.skip < 0 or (args.skip and not args.state):
        parser.error("--skip requires --state and a non-negative count")
    query = args.probe if args.probe is not None else args.search
    if args.anchor is not None and (query is None or not args.anchor.strip()):
        parser.error("--anchor requires nonblank text and --search or --probe")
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
            if args.state:
                result = state_view(ledger(blocks), args.budget - 1, args.skip)
            elif query is not None:
                if not query.strip():
                    raise ValueError("empty query")
                result = search(blocks, query, args.limit, args.budget - 1,
                                probe=args.probe is not None, anchor=args.anchor or "")
            elif args.expand is not None:
                result = expand(blocks, args.expand, args.budget - 1)
            else:
                result = overview(blocks, args.budget - 1)
        sys.stdout.buffer.write((result + "\n").encode("utf-8"))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
