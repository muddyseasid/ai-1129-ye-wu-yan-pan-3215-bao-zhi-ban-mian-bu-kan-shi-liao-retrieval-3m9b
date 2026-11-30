import pytest
from datetime import datetime

from proofline.continuation_seams.seams import inspect, read_clues, resolve, validate_clues
from proofline.continuation_seams.stitch import assemble, crossed, find_phrase, locate
from proofline.continuation_seams.contracts import Clue, fold_with_origin, page_number, stem, tail_marker

NOW = datetime.fromisoformat("2026-11-29T11:00+08:00")


def page(key, headline, extract, page_no=1, published="1988-01-01", city="枫湾", event="E1"):
    return {"id": key, "headline": headline, "extract": extract, "published": published,
            "edition": "晨刊", "page": page_no, "city_key": city, "event_id": event}


def clue(key, source, target, stamp="2026-10-01T00:00+08:00", **extra):
    return {"id": key, "from": source, "to": target, "registered_at": stamp, **extra}


# 续文标记与版号

def test_chinese_page_numbers_and_markers():
    assert page_number("十二") == 12 and page_number("四") == 4 and page_number("二十") == 20
    folded, _ = fold_with_origin("正文。下转第二版")
    assert tail_marker(folded)["page"] == 2


def test_title_stem_strips_part_markers():
    assert stem("古渡修通（上）") == stem("古渡修通（下）") == "古渡修通"


# 接缝判定

def first_and_second():
    return [
        page("A", "古渡修通（上）", "首班轮渡由东堤出发。下转第二版"),
        page("B", "古渡修通（下）", "上接第一版 沿江护堤巡查由镇防汛组每夜两次。", 2),
    ]


def test_clue_and_markers_verify_the_seam():
    records = first_and_second()
    clues, _ = read_clues({"continuation_clues": [clue("c1", "A", "B")]})
    clues, bad = validate_clues(clues, {r["id"]: r for r in records}, NOW)
    seams, pending = resolve(records, clues)
    assert [s["from"] for s in seams] == ["A"] and pending == [] and bad == []


def test_clue_arriving_in_reverse_order_still_resolves_by_content():
    records = first_and_second()
    clues, _ = read_clues({"continuation_clues": [clue("late", "B", "A")]})
    valid, _ = validate_clues(clues, {r["id"]: r for r in records}, NOW)
    seams, _ = resolve(records, valid)
    assert [s["from"] for s in seams] == ["A"]


def test_adjacent_pages_without_evidence_never_form_a_seam():
    records = [
        page("A", "芦苇编织社访谈", "芦编收购站秋季统购已开始。"),
        page("B", "镇防汛组开放通道", "西堤通道作为防汛调度辅线。", 2),
    ]
    seams, pending = resolve(records, [])
    assert seams == [] and pending == []


def test_marker_pointing_at_wrong_page_is_refused():
    records = first_and_second()
    # 右版首标写「上接第三版」，与左版版号不符
    records[1]["extract"] = "上接第三版 沿江护堤巡查由镇防汛组每夜两次。"
    seams, pending = resolve(records, [Clue("c", "A", "B", None)])
    assert seams == []
    assert any("HEAD_MARKER_POINTS_ELSEWHERE" in row["reasons"] for row in pending)


def test_single_family_of_evidence_stays_pending():
    records = [
        page("A", "古渡修通（上）", "首班轮渡由东堤出发。下转第二版"),
        page("B", "芦苇编织社访谈（下）", "上接第一版 沿江护堤巡查由镇防汛组每夜两次。", 2),
    ]
    seams, pending = resolve(records, [])
    # 只有版面标记一族证据，标题不成系列又没有线索，留在待核
    assert seams == []
    assert pending and "TITLE_SERIES_CONFLICT" in pending[0]["reasons"]


def test_title_conflict_needs_both_markers_and_a_clue():
    records = [
        page("A", "古渡修通（上）", "首班轮渡由东堤出发。下转第二版"),
        page("B", "芦苇编织社访谈（下）", "上接第一版 沿江护堤巡查由镇防汛组每夜两次。", 2),
    ]
    clues, _ = read_clues({"continuation_clues": [clue("c1", "A", "B")]})
    seams, pending = resolve(records, clues)
    # 同题不是必须，但线索加两侧标记齐全才算越过；这里证据齐全，放行
    assert [seam["from"] for seam in seams] == ["A"]
    assert seams[0]["title_match"] is False

    one_sided = [
        page("A", "古渡修通（上）", "首班轮渡由东堤出发。"),
        page("B", "芦苇编织社访谈（下）", "上接第一版 沿江护堤巡查由镇防汛组每夜两次。", 2),
    ]
    seams, pending = resolve(one_sided, clues)
    assert seams == [] and pending and "BOTH_MARKERS_REQUIRED_WITHOUT_TITLE" in pending[0]["reasons"]


# 拼接与回读

def test_pieces_map_back_to_each_original_page():
    records = {r["id"]: r for r in first_and_second()}
    built = assemble(["A", "B"], records)
    hit = find_phrase(built, "东堤出发。沿江护堤")[0]
    assert crossed(built, hit)
    assert [(p["id"], p["text"]) for p in hit["pieces"]] == [("A", "东堤出发。"), ("B", "沿江护堤")]


def test_quote_within_one_page_is_not_crossed():
    records = {r["id"]: r for r in first_and_second()}
    built = assemble(["A", "B"], records)
    hit = find_phrase(built, "首班轮渡")[0]
    assert not crossed(built, hit)


def test_fullwidth_ligature_offsets_survive_stitching():
    rows = {
        "A": page("A", "标题（上）", "附录 ＦＩ 单位。下转第二版"),
        "B": page("B", "标题（下）", "上接第一版 ﬁ 编号继续。", 2),
    }
    built = assemble(["A", "B"], rows)
    hit = find_phrase(built, "fi 单位。fi 编号")[0]
    for piece in hit["pieces"]:
        original = rows[piece["id"]]["extract"]
        assert original[piece["start"]:piece["end"]] == piece["text"]
        assert piece["verified"]


def test_locate_never_invents_text_outside_segment():
    rows = {r["id"]: r for r in first_and_second()}
    built = assemble(["A", "B"], rows)
    assert locate(built, 0, len(built["folded"]))
    pieces = locate(built, 0, len(built["folded"]))
    assert all(p["verified"] for p in pieces)
