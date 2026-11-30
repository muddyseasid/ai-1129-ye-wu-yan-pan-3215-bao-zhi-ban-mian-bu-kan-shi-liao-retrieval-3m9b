"""续文接缝：把乱序到手的线索与版面自带的「下转/上接」标记对起来复核。

只有证据足够的接缝才会进入拼接，其余一律留在待核清单；相邻版面本身从不构成接缝。
"""
from .contracts import Clue, fold_with_origin, head_marker, points_at, stem, tail_marker

_CLUE_FIELDS = ("continuation_clues", "continuations", "continuation", "seams", "clues")
_CONTINUATION_TYPES = {"continues", "continuation", "continues_on", "续表", "续文", "跨版"}


def clue_rows(case):
    for field in _CLUE_FIELDS:
        value = case.get(field)
        if value is not None:
            if not isinstance(value, list):
                raise ValueError("续文线索须为列表")
            return value
    return []


def _link_clues(case):
    """兼容把续文线索混在补刊关系表里的单据：按类型挑出，不改写原表。"""
    rows = []
    for row in case.get("links") or []:
        if isinstance(row, dict) and row.get("type") in _CONTINUATION_TYPES:
            rows.append({key: value for key, value in row.items()
                         if key in {"id", "source", "target", "from", "to", "registered_at", "archived_at"}})
    return rows


def read_clues(case):
    """读出线索原文；排序、定向和去重都放到冻结目录可用之后。"""
    kept, rejected = [], []
    rows = clue_rows(case)
    if not rows:
        rows = _link_clues(case)
    for line, row in enumerate(rows, 1):
        try:
            kept.append(Clue.read(row))
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            rejected.append({"line": line, "reason": "MALFORMED_CLUE", "detail": str(error) or type(error).__name__})
    return kept, rejected


def _ordered(source, target):
    return (target["published"], target["page"], target["id"]) > (source["published"], source["page"], source["id"])


def validate_clues(clues, pages, as_at):
    """逐条核对线索能否在本期冻结目录里成立。

    无序线索按版序自行定向；定向线索方向相反或登记晚于检索截止，都算失效并记录原因。
    """
    valid, rejected = [], []
    seen = set()
    for clue in clues:
        source, target = pages.get(clue.source), pages.get(clue.target)
        reason = None
        if source is None or target is None:
            reason = "MISSING_PAGE"
        elif clue.source == clue.target:
            reason = "SELF_REFERENCE"
        elif clue.logged is not None and clue.logged > as_at:
            reason = "LATE_CLUE"
        elif source.get("city_key") != target.get("city_key"):
            reason = "LINK_REGION_CONFLICT"
        elif source.get("event_id") and target.get("event_id") and source["event_id"] != target["event_id"]:
            reason = "LINK_EVENT_CONFLICT"
        elif not _ordered(source, target):
            if clue.directed:
                reason = "INVERTED_CHRONOLOGY"
            else:
                clue = clue.turn(clue.target, clue.source)
                source, target = target, source
        if reason:
            rejected.append({"id": clue.key, "source": clue.source, "target": clue.target, "reason": reason})
            continue
        signature = (clue.source, clue.target)
        if signature in seen:
            continue
        seen.add(signature)
        valid.append(clue)
    return valid, rejected


def _marker_target(marker, records, source):
    """标记指向唯一一条同版期、同地区的版面；指向不明时宁可不认。"""
    if marker is None:
        return None
    candidates = [row for row in records if row["id"] != source["id"] and points_at(marker, row)]
    pool = [row for row in candidates if row["published"] == source["published"]] or candidates
    same_city = [row for row in pool if row.get("city_key") == source.get("city_key")]
    pool = same_city or pool
    return pool[0] if len(pool) == 1 else None


def candidates(records, clues):
    """候选接缝只来自线索或版面标记，绝不因版号相邻而生成。"""
    found = {}

    def note(source_id, target_id, clue=None, marker=False):
        entry = found.setdefault((source_id, target_id),
                                 {"from": source_id, "to": target_id, "clues": [], "marker": False})
        if clue is not None and clue.key and clue.key not in entry["clues"]:
            entry["clues"].append(clue.key)
        entry["marker"] = entry["marker"] or marker

    for clue in clues:
        note(clue.source, clue.target, clue=clue)
    for row in records:
        folded, _ = fold_with_origin(row["extract"])
        target = _marker_target(tail_marker(folded), records, row)
        if target is not None:
            note(row["id"], target["id"], marker=True)
        source = _marker_target(head_marker(folded), records, row)
        if source is not None:
            note(source["id"], row["id"], marker=True)
    return found


def _families(signals):
    """三类互相独立的证据族：登记线索、版面续文标记、同题系列。"""
    return {"clue": bool(signals["clue"]), "marker": bool(signals["marker"]), "title": bool(signals["title"])}


def inspect(source, target, origin):
    """给一条候选接缝定级：证据足够，且没有任何相反的指向。

    同题是常态要求：两篇相邻但不同题的稿子，即使各有一条线索也不接。
    标题不成系列时，只有「线索 + 两侧标记都对上」才足以越过；任何一侧标记指向别处都直接否决。
    """
    s_folded, _ = fold_with_origin(source["extract"])
    t_folded, _ = fold_with_origin(target["extract"])
    tail, head = tail_marker(s_folded), head_marker(t_folded)
    tail_ok = points_at(tail, target)
    head_ok = points_at(head, source)
    title_ok = bool(stem(source["headline"])) and stem(source["headline"]) == stem(target["headline"])
    conflicts = []
    if tail is not None and not tail_ok:
        conflicts.append("TAIL_MARKER_POINTS_ELSEWHERE")
    if head is not None and not head_ok:
        conflicts.append("HEAD_MARKER_POINTS_ELSEWHERE")
    if not _ordered(source, target):
        conflicts.append("INVERTED_ORDER")
    signals = {"clue": bool(origin["clues"]), "marker": bool(tail_ok or head_ok), "title": title_ok,
               "tail": bool(tail_ok), "head": bool(head_ok)}
    evidence = _families(signals)
    families = sum(evidence.values())
    if title_ok:
        verified = families >= 2
    else:
        verified = bool(signals["clue"] and tail_ok and head_ok)
    verified = verified and not conflicts
    reasons = conflicts + ([] if verified else _missing(signals, families, title_ok))
    return {
        "from": source["id"],
        "to": target["id"],
        "clues": sorted(set(origin["clues"])),
        "evidence": evidence,
        "families": families,
        "title_match": title_ok,
        "tail_marker": tail if tail_ok else None,
        "head_marker": head if head_ok else None,
        "status": "VERIFIED" if verified else "PENDING",
        "reasons": reasons,
    }


def _missing(signals, families, title_ok):
    reasons = []
    if not signals["title"]:
        reasons.append("TITLE_SERIES_CONFLICT")
    if families < 2:
        reasons.append("INSUFFICIENT_EVIDENCE")
    if not signals["clue"]:
        reasons.append("NO_VALID_CLUE")
    if not (signals["tail"] or signals["head"]):
        reasons.append("NO_CONTINUATION_MARKER")
    if not title_ok and not (signals["tail"] and signals["head"]):
        reasons.append("BOTH_MARKERS_REQUIRED_WITHOUT_TITLE")
    return reasons


def resolve(records, clues):
    """确定真正能拼接的接缝；同一版面只保留一条出边和一条入边。"""
    by_id = {row["id"]: row for row in records}
    pending, verified = [], []
    for (source_id, target_id), origin in candidates(records, clues).items():
        source, target = by_id.get(source_id), by_id.get(target_id)
        if source is None or target is None:
            continue
        report = inspect(source, target, origin)
        (verified if report["status"] == "VERIFIED" else pending).append(report)
    verified.sort(key=lambda row: (-row["families"], by_id[row["from"]]["published"], by_id[row["from"]]["page"],
                                   by_id[row["to"]]["published"], by_id[row["to"]]["page"], row["from"], row["to"]))
    accepted, outgoing, incoming = [], {}, {}
    for seam in verified:
        conflict = []
        if seam["from"] in outgoing:
            conflict.append("MULTIPLE_OUTGOING_SEAMS")
        if seam["to"] in incoming:
            conflict.append("MULTIPLE_INCOMING_SEAMS")
        if conflict:
            pending.append(seam | {"status": "PENDING", "reasons": conflict})
        else:
            outgoing[seam["from"]] = seam["to"]
            incoming[seam["to"]] = seam["from"]
            accepted.append(seam)
    accepted.sort(key=lambda row: (by_id[row["from"]]["published"], by_id[row["from"]]["page"], row["from"]))
    pending.sort(key=lambda row: (by_id[row["from"]]["published"], by_id[row["from"]]["page"], row["from"], row["to"]))
    return accepted, pending


def chains(accepted):
    """把已核接缝串成文章链；线索乱序不影响结果。"""
    outgoing = {seam["from"]: seam["to"] for seam in accepted}
    incoming = {seam["to"] for seam in accepted}
    result = []
    for start in outgoing:
        if start in incoming:
            continue
        chain = [start]
        while chain[-1] in outgoing:
            nxt = outgoing[chain[-1]]
            if nxt in chain:
                break
            chain.append(nxt)
        result.append(chain)
    return sorted(result, key=lambda chain: chain[0])
