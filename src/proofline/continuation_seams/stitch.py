"""把已核接缝拼成文章，并把每个拼接区间映射回各段原版。"""
from .contracts import fold_with_origin, head_marker, tail_marker


def _seam_points(page_id, position, total, by_id):
    """接缝处的折叠坐标：首段保留文首，末段保留文末，中间的续版两侧都剥标记。"""
    row = by_id[page_id]
    folded, offsets = fold_with_origin(row["extract"])
    low, high = 0, len(folded)
    if position > 0:
        marker = head_marker(folded)
        if marker:
            low = marker["end"]
    if position < total - 1:
        marker = tail_marker(folded)
        if marker:
            high = marker["start"]
    return folded, offsets, low, max(low, high)


def assemble(pages, by_id):
    """按版序拼一篇文章。续文标记剥掉，其余原文逐字保留；返回分段映射。"""
    built = []
    for position, page_id in enumerate(pages):
        folded, offsets, low, high = _seam_points(page_id, position, len(pages), by_id)
        row = by_id[page_id]
        if high > low:
            origin_start, origin_end = offsets[low][0], offsets[high - 1][1]
        else:
            origin_start = origin_end = 0
        built.append({
            "id": page_id, "published": row["published"], "edition": row["edition"],
            "page": row["page"], "city_key": row.get("city_key", ""), "extract": row["extract"],
            "text": row["extract"][origin_start:origin_end],
            "origin_start": origin_start, "origin_end": origin_end,
            "folded": folded[low:high], "offsets": offsets, "low": low, "high": high,
            "position": position, "last": position == len(pages) - 1,
            "first": position == 0,
        })
    return _join(built)


def _join(built):
    cursor = 0
    for segment in built:
        segment["folded_start"] = cursor
        segment["folded_end"] = cursor + len(segment["folded"])
        cursor += len(segment["folded"])
    return {"pages": [segment["id"] for segment in built], "segments": built,
            "folded": "".join(segment["folded"] for segment in built),
            "text": "".join(segment["text"] for segment in built)}


def locate(article, start, end):
    """把拼接文本中的 [start,end) 折回各段原版的区间；每段各自可回读。"""
    pieces = []
    for index, segment in enumerate(article["segments"]):
        left = max(start, segment["folded_start"])
        right = min(end, segment["folded_end"])
        if left >= right:
            continue
        low = segment["low"] + left - segment["folded_start"]
        high = segment["low"] + right - segment["folded_start"]
        origin_start = segment["offsets"][low][0]
        origin_end = segment["offsets"][high - 1][1]
        text = segment["extract"][origin_start:origin_end]
        expected = article["folded"][left:right]
        actual, _ = fold_with_origin(text)
        pieces.append({
            "id": segment["id"], "published": segment["published"], "edition": segment["edition"],
            "page": segment["page"], "start": origin_start, "end": origin_end, "text": text,
            "segment": index, "verified": actual == expected and text == segment["extract"][origin_start:origin_end],
        })
    return pieces


def find_phrase(article, phrase):
    """在拼接文本中找引号整句；返回全部命中，每个命中切成可回读的分段区间。"""
    needle, _ = fold_with_origin(phrase.strip())
    if not needle:
        return []
    found = []
    cursor = article["folded"].find(needle)
    while cursor >= 0:
        found.append({"start": cursor, "end": cursor + len(needle), "pieces": locate(article, cursor, cursor + len(needle))})
        cursor = article["folded"].find(needle, cursor + 1)
    return found


def crossed(article, hit):
    """命中是否真的跨了两段或更多版面。"""
    return len({piece["segment"] for piece in hit["pieces"]}) > 1
