"""从原始 Markdown 提取可追溯的状态和检索片段，不创建索引文件。"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

ACTIVE = {"OPEN", "PENDING", "BLOCKED"}
DURABLE = {"PIN", "BOUNDARY", "EXCLUDE", "EQUIVALENT"}
TERMINAL = {"DONE", "CANCELLED", "SUPERSEDED"}
STATES = ACTIVE | DURABLE | TERMINAL | {"PAUSED"}
MARKER = re.compile(r"^\s*[-*]\s+\[([A-Z]+)\]\s+([\w./-]+)[:：]\s*(.+)")
FENCE = re.compile(r"^ {0,3}(\x60{3,}|~{3,})")
TABLE_DIVIDER = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)*\|?\s*$")
PERMANENT = re.compile(r"永久|长期约束|不再核验|必须遵守|permanent|invariant|non.negotiable", re.I)
COLLECTION = re.compile(r"清单|排除|列表|映射|跳过|白名单|黑名单|等价|exclu|mapping|equivalen|registry|checklist", re.I)
GAP = re.compile(r"未测|未验证|未完成|待确认|待复|尚缺|仍缺|仍需|待解决|尚未|待处理|待验证|待[^\s，。、]{0,5}验收|未解决|还需|未覆盖|pending|untested|unverified|outstanding|blocked", re.I)
OUTCOME = re.compile(r"已完成|已发布|正式发布|已验收|已通过|均通过|已解决|已修复|已合入|已确认|确认.{0,20}已|落地|修复完成|resolved|completed|released|shipped|passed", re.I)
DIRECTIVE = re.compile(r"用户(?:已|此前|明确|要求|决定)|明确要求|决定|决策|不接受|不能只|不再|继续暂停|保留|must |user requested|decided|do not ", re.I)
PROGRESS = re.compile(r"边界|基线|已处理至|进度|起点|截止|已同步到|无新增|没有新|没有更新|no changes|up.to.date|baseline|checkpoint|watermark|boundary|[0-9a-f]{7,40}\.\.[0-9a-f]{7,40}", re.I)
VERSION = re.compile(r"(?<![\d.])v?\d+(?:\.\d+){2,}(?![\d.])", re.I)
IDENTIFIER = re.compile(r"(?<![a-f0-9])[a-f0-9]{7,40}(?![a-f0-9])", re.I)


def visible_lines(lines):
    """跳过围栏内容，避免文档样例成为状态变更。"""
    fence = ""
    for line in lines:
        if fence:
            if re.fullmatch(r" {0,3}" + fence[0] + "{" + str(len(fence)) + r",}\s*", line):
                fence = ""
            yield ""
        elif match := FENCE.match(line):
            fence = match[1]
            yield ""
        else:
            yield line


@dataclass
class Record:
    ref: str
    state: str
    value: str
    order: tuple


def ledger(blocks):
    """有日期的事件按时间归并，无日期的快照仅作为初始值。"""
    latest = {}
    for b in blocks:
        if "[" not in b.text:
            continue
        offset = 0
        lines = b.text.split("\n")
        for i, line in enumerate(visible_lines(lines)):
            m = MARKER.match(line)
            if m and m[1] in STATES:
                key = m[2].casefold()
                order = (b.stamp, b.line + i)
                if key not in latest or order > latest[key].order:
                    latest[key] = Record(f"L{b.line}:{offset}", m[1], line.strip(), order)
            offset += len(lines[i]) + 1
    return sorted(latest.values(), key=lambda rec: rec.order, reverse=True)


def state_view(records, budget, start):
    if not records:
        return "No tagged records."
    if start >= len(records):
        raise ValueError("invalid state offset")
    rows = []
    left = budget - 44
    for rec in records[start:]:
        row = f"[{rec.ref}] {rec.value}"
        if len(row) > left:
            if not rows:
                suffix = f"… [--expand {rec.ref}]"
                rows.append(row[:left - len(suffix)] + suffix)
            break
        rows.append(row)
        left -= len(row) + 1
    end = start + len(rows)
    if end < len(records):
        rows.append(f"[{end}/{len(records)} next --state --skip {end}]")
    return "\n".join(rows)


def table_rows(text):
    """只把有 Markdown 分隔行的表体算作数据行。"""
    inside = False
    for line in visible_lines(text.split("\n")):
        if "|" in line and TABLE_DIVIDER.fullmatch(line):
            inside = True
        elif inside and "|" in line:
            yield line
        else:
            inside = False


def short(text, cap, pos=0):
    if len(text) <= cap:
        return text
    start = min(max(0, pos - cap // 3), len(text) - cap + 1)
    prefix = "…" if start else ""
    value = prefix + text[start:start + cap - len(prefix)]
    return value if start + cap - len(prefix) >= len(text) else value[:-1] + "…"


def hints(blocks, records):
    """默认只展示少量固定约束，长表保留入口，不把整份清单带入摘要。"""
    for item in sorted(records, key=lambda rec: rec.state not in DURABLE):
        if item.state not in TERMINAL:
            yield f"[{item.state} {item.ref}]", short(item.value.split("] ", 1)[-1], 125), 0
    for b in blocks:
        title = b.text.partition("\n")[0]
        if not b.stamp and title.startswith("#") and (PERMANENT.search(title) or COLLECTION.search(title)):
            count = sum(1 for _ in table_rows(b.text))
            label = f"{count} rows" if count else "expand"
            yield f"[rule L{b.line}]", f"{short(title.lstrip('# '), 74)} ({label})", 0


def clean(text):
    return " ".join(text.split())


# 中文数词只在计量语境归一，避免变更普通词和源码标识符。
NUMERALS = str.maketrans("零一二两三四五六七八九", "01223456789")
MEASURE = r"倍|次|秒|分钟|小时|天|周|月|年|个|项|组|档|层|行|页|版|号|级|步|帧"
STOP = re.compile(r"请问|之前|上次|说的|目前|现在|当前|还有|哪些|有没有|是否|怎么|为什么|如何|哪里|后来|做完了?|了吗|需要|还要|再让|直接|可以|的|吗|了|呢|有哪些|什么|\b(?:the|what|is|are|we|can|does|have|which|how|was|were|please|any)\b", re.I)


def normalize(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return re.sub(r"[零一二两三四五六七八九](?=\s*(?:" + MEASURE + "))",
                  lambda m: m[0].translate(NUMERALS), text)


def terms(text):
    for part in re.findall(r"[\u3400-\u9fff]+|[a-z0-9]+", text):
        if part[0] >= "\u3400":
            yield from (part[i:i + 2] for i in range(len(part) - 1))
        else:
            yield part
    yield from (m[1] + m[2] for m in re.finditer(r"(\d+)\s*(" + MEASURE + ")", text))


@dataclass
class Hit:
    block: object
    score: float
    pos: int
    table: int
    related: str = ""
    excerpt: str = ""


def same_topic(pending, result):
    """版本本身不能说明同一版本的另一项任务也完成了。"""
    if re.search(r"未(?:完成|发布|通过|解决)|\b(?:not|never|unresolved|failed)\b", result, re.I):
        return False
    if re.search(r"验收|发布|acceptance|release", pending, re.I) and re.search(
        r"已验收|已发布|正式发布|\b(?:released|shipped|accepted)\b", result, re.I
    ):
        return True

    def topics(title):
        label = re.sub(r"^.*?\d\d:\d\d", "", title)
        label = VERSION.sub(" ", OUTCOME.sub(" ", GAP.sub(" ", label)))
        return {w for w in terms(normalize(label)) if not w.isdigit()}

    return bool(topics(pending) & topics(result))


def resolution_links(blocks):
    """旧日志只有在同一版本后来有明确结果时才跳转，不凭全局时间关闭任务。"""
    finished = {}
    links = {}
    for b in sorted((b for b in blocks if b.stamp), key=lambda b: b.key, reverse=True):
        title = b.text.partition("\n")[0]
        if GAP.search(title):
            # 有多个版本时，采用发布标记指向的目标，避免把对照版本当成本次验收对象。
            versions = VERSION.findall(title) or VERSION.findall(b.text)
            for version in versions:
                target = finished.get(version.lower())
                if target and target.stamp > b.stamp and same_topic(title, target.text.partition("\n")[0]) and (
                    len(set(versions)) == 1 or re.search(
                        r"(?:准备|目标|候选|target|candidate)\s*[`:]?\s*" + re.escape(version), b.text, re.I
                    )
                ):
                    links[b.line] = target
                    break
        elif OUTCOME.search(title):
            for version in VERSION.findall(title):
                finished[version.lower()] = b
    return links


def gap_strength(line):
    if not GAP.search(line):
        return 0
    return 2 if re.search(r"仍缺|尚缺|仍需|未测|待确认|仍待|outstanding|pending", line, re.I) else 1


def related_result(block, pos):
    """同一节里可能先写暂缓，后在另一行按编号记录最终决定。"""
    begin = block.text.rfind("\n", 0, pos) + 1
    line, _, after = block.text[begin:].partition("\n")
    ids = set(IDENTIFIER.findall(line))
    if ids:
        for later in reversed(after.splitlines()):
            if OUTCOME.search(later) and ids.intersection(IDENTIFIER.findall(later)):
                return clean(line) + " … " + clean(later)
    return ""


def search(blocks, query, limit, budget, *, probe=False, anchor=""):
    """词项相关性结合结构、意图和时序。定位到匹配行后，再选择返回多少原文。"""
    phrase = normalize(clean(query))
    anchor = normalize(clean(anchor))
    words = set(terms(STOP.sub(" ", phrase))) or set(terms(phrase))
    pending_words = re.compile(r"待办|未完成|没测|未测|待确认|\b(?:todos?|pending|outstanding)\b")
    pending = bool(pending_words.search(phrase))
    if pending:
        # 明确问到某个主题时，不用其他任务填满结果。
        words = set(terms(STOP.sub(" ", pending_words.sub(" ", phrase)))) - {"任务", "tasks", "items"}
    progress = re.search(r"同步|边界|进度|基线|到哪|起点|\b(?:baseline|sync|checkpoint)\b", phrase)
    subject = set(terms(STOP.sub(" ", phrase[:progress.start()]))) if progress else set()
    decision = bool(re.search(r"决策|决定|继续|保留|允许|能否|跳过|可以|要求|decision|should|must", phrase))
    outcome = bool(re.search(r"验收|测过|做完|合并|效果|完成|后来|确认|resolved|passed|done|finished", phrase))
    collection = bool(COLLECTION.search(phrase))
    identifier = bool(IDENTIFIER.fullmatch(phrase))
    links = resolution_links(blocks)
    records = ledger(blocks)
    live = {r.ref: r for r in records}
    entries = sorted({b.stamp for b in blocks if b.stamp}, reverse=True)
    recency = {stamp: 1 / (1 + i / 6) for i, stamp in enumerate(entries)}
    candidates = []
    df = Counter()
    for b in blocks:
        text = normalize(b.text)
        # 先归并全局状态再限定范围，避免旧记录在局部检索中复活。
        if anchor and anchor not in clean(text):
            continue
        matches = words.intersection(terms(text))
        if not matches and phrase not in text and not (pending and not words):
            continue
        df.update(matches)
        candidates.append((b, matches))

    weights = {w: math.log1p(len(blocks) / count) for w, count in df.items()}

    def points(hits):
        return sum(weights[w] for w in sorted(hits))

    ranked = []
    for b, matches in candidates:
        title = b.text.partition("\n")[0]
        heading = normalize(clean(title)) if title.startswith("#") else ""
        title_words = matches.intersection(terms(heading)) if heading else set()
        anchored_title = bool(anchor and anchor in heading)
        row_count = sum(1 for _ in table_rows(b.text)) if "|" in b.text else 0
        table = row_count if collection or identifier or (title_words and not progress) else 0
        fresh = recency.get(b.stamp, 0)
        best = (-1, 0)
        offset = 0
        full_match = False
        evidence = False
        excerpt = ""
        raw_lines = b.text.split("\n")
        visible = visible_lines(raw_lines) if pending else raw_lines
        for raw, line in zip(raw_lines, visible):
            value = normalize(line)
            exact = value.find(phrase)
            hits = matches.intersection(terms(value))
            marker = MARKER.match(line)
            tag = live.get(f"L{b.line}:{offset}")
            if anchor and (tag or pending) and not anchored_title and anchor not in clean(value):
                offset += len(raw) + 1
                continue
            if marker and marker[1] in STATES and not tag:
                offset += len(raw) + 1
                continue
            if pending:
                open_item = tag.state in ACTIVE if tag else GAP.search(value) or re.match(r"[-*] \[ \]", line)
                if not open_item or (not tag and b.line in links) or (words and not hits and not title_words):
                    offset += len(raw) + 1
                    continue
            if pending and tag and tag.state in ACTIVE:
                # 同一节中可能有多项活动任务，逐条入选以免只显示第一条。
                ranked.append(Hit(b, 32 + points(hits) + fresh, offset, 0, excerpt=tag.value))
                offset += len(raw) + 1
                continue
            if hits or exact >= 0 or pending:
                evidence = True
                full_match |= exact >= 0
                score = points(hits)
                if exact >= 0:
                    score += 6
                if tag:
                    score += 20
                if decision and DIRECTIVE.search(line):
                    score += 7
                if outcome and OUTCOME.search(line):
                    score += 5
                if progress and PROGRESS.search(line):
                    score += 6
                    # 同一行同时出现查询主体和进度，优先于其他对象的更新。
                    for clause in re.split(r"[。！？；;]|\.\s", value):
                        if not PROGRESS.search(clause):
                            continue
                        if subject and not subject.intersection(terms(clause)):
                            continue
                        if IDENTIFIER.search(clause):
                            score += 6 + 16 * fresh
                            break
                if pending:
                    score += 10 * fresh + 5 * gap_strength(line)
                    # 同等相关时正文比“待确认”标题更能说明缺少哪一步。
                    if not line.startswith("#"):
                        score += 1
                if score > best[0]:
                    token = max(sorted(hits), key=weights.get, default="")
                    pos = exact if exact >= 0 else max(0, value.find(token))
                    if pending and not hits and GAP.search(value):
                        pos = GAP.search(value).start()
                    best = score, offset + pos
                    excerpt = tag.value if tag else ""
                    if pending:
                        excerpt = line.strip()
                        if not re.match(r"[-*] \[ \]", excerpt):
                            excerpt = "[check?] " + excerpt
                        best = score, offset
            offset += len(raw) + 1
        if not evidence:
            continue
        score = best[0] + 0.55 * points(matches) + 0.55 * points(title_words)
        score += fresh * (11 if progress or outcome or pending else 3)
        # 标题声明的范围强于在正文里顺带提及的其他版本或对象。
        if anchored_title:
            score += 12
        if identifier and full_match:
            score += 35 if PERMANENT.search(title) else 15
        if collection and table:
            score += 7 + (9 if COLLECTION.search(title) else 0)
            if PERMANENT.search(phrase) and PERMANENT.search(title):
                score += 18
        if outcome and not excerpt and b.line in links and (
            not anchor or anchor in normalize(clean(links[b.line].text))
        ):
            ranked.append(Hit(links[b.line], score + 1, 0, 0))
            continue
        related = related_result(b, best[1]) if not table else ""
        ranked.append(Hit(b, score, best[1], table, related, excerpt))
    ranked.sort(key=lambda h: (h.score, h.block.key), reverse=True)
    return snippets(ranked, budget, limit, collection or identifier, identifier, probe)


def probe_row(hit, space):
    """短读保留时间或标题和实际命中行。引用始终指回原始文本。"""
    block = hit.block
    start = block.text.rfind("\n", 0, hit.pos) + 1
    title = block.text.partition("\n")[0]
    context = ""
    if start and title.startswith("#"):
        context = short(clean(title.lstrip("# ")), 52) + " "
    ref = f"L{block.line}" + (f":{start}" if start else "")
    prefix = f"[{ref}] {context}"
    if hit.excerpt:
        body = hit.excerpt
    elif hit.related:
        body = hit.related
    else:
        # 若命中标题，附上第一段；标题本身很少说明处理结论。
        raw = block.text[start:]
        if start or not title.startswith("#"):
            raw = raw.partition("\n")[0]
        else:
            # 标题下的旧状态和围栏示例不能充当当前任务证据。
            lines = []
            for line in visible_lines(raw.split("\n")):
                marker = MARKER.match(line)
                if not marker or marker[1] not in STATES:
                    lines.append(line)
            raw = "\n".join(lines)
        body = clean(raw)
    if hit.table and not hit.excerpt:
        prefix += f"[{hit.table} rows] "
    if len(prefix) > space - 24:
        prefix = f"[{ref}] "
    center = len(clean(block.text[start:hit.pos]))
    return prefix + short(body, min(space, 245) - len(prefix), center)


def snippets(ranked, budget, limit, prefer_table, identifier, probe):
    rows = []
    seen = set()
    for hit in ranked:
        b = hit.block
        if rows and prefer_table and ranked[0].table and not ranked[0].excerpt:
            # 仅继续读取标题同类的清单，避免把每次提及编号的历史记录都装入结果。
            if identifier or not hit.table or not COLLECTION.search(b.text.partition("\n")[0]):
                continue
            if PERMANENT.search(ranked[0].block.text.partition("\n")[0]) and not PERMANENT.search(b.text.partition("\n")[0]):
                continue
        plain = hit.excerpt or clean(b.text)
        if plain in seen:
            continue
        seen.add(plain)
        space = budget - (1 if rows else 0)
        if space < 80 or len(rows) >= limit:
            break
        if probe and not (hit.table and not hit.excerpt and prefer_table):
            rows.append(probe_row(hit, space))
            budget -= len(rows[-1]) + 1
            continue
        if hit.table and not hit.excerpt and (prefer_table or not rows):
            # 清单保持完整行；预算不足时给出首个未读行的偏移。
            label = f"[L{b.line}]"
            content = label + " " + plain
            if len(content) > space:
                if rows:
                    rows.append(f"{label} [{hit.table} rows, --expand L{b.line}]")
                    budget -= len(rows[-1]) + 1
                    continue
                if identifier:
                    start = b.text.rfind("\n", 0, hit.pos) + 1
                    matched = b.text[start:].split("\n", 1)[0]
                    prefix = f"[L{b.line}:{start}] "
                    suffix = f" [{hit.table} rows, --expand L{b.line}]"
                    rows.append(prefix + short(matched, space - len(prefix + suffix), hit.pos - start) + suffix)
                    break
                parts = []
                offset = 0
                for line in b.text.split("\n"):
                    if offset + len(line) + 1 > space - 65:
                        break
                    parts.append(line)
                    offset += len(line) + 1
                n = sum(1 for _ in table_rows("\n".join(parts)))
                content = f"{label} {clean(' '.join(parts))} [{n}/{hit.table} rows, --expand L{b.line}:{offset}]"
                if len(content) > space:
                    content = f"{label} [{hit.table} rows; --expand L{b.line}]"
            rows.append(content)
            budget -= len(content) + 1
            continue
        offset = max(0, hit.pos - min(160, space // 3)) if hit.pos > space // 2 else 0
        if hit.excerpt:
            offset = b.text.rfind("\n", 0, hit.pos) + 1
        ref = f"L{b.line}" + (f":{offset}" if offset else "")
        cap = min(space, 600 if not rows else 355) if limit > 1 else space
        center = 0 if hit.excerpt else len(clean(b.text[:hit.pos]))
        if not hit.excerpt and hit.related and len(plain) > cap and len(hit.related) < cap - 32:
            plain = hit.related
            center = 0
        label = f"[{ref}] "
        rows.append(label + short(plain, cap - len(label), center))
        budget -= len(rows[-1]) + 1
    return "\n".join(rows) or "No matches."
