from proofline.pipeline import execute


def row(key, page_no, headline, extract, event="FERRY-8211"):
    return {"id": key, "published": "1982-11-03", "edition": "晨刊", "page": page_no,
            "headline": headline, "extract": extract, "kind": "original", "event_id": event,
            "city": "柳埠", "revision": 1, "catalogued_at": "2026-07-21T10:30+08:00"}


REQUEST = {"from_day": "1982-11-01", "through": "1982-11-28", "as_at": "2026-11-29T11:00+08:00",
           "cities": ["柳城"], "edition": ["晨刊"], "event": "FERRY-8211"}


def case(archive, clues, phrase):
    return {"name": "续文接缝", "query": f'"{phrase}" 渡口 防汛', "request": REQUEST,
            "city_aliases": {"柳埠": ["柳城"]}, "archive": archive,
            "continuation_clues": clues, "links": []}


PAGE_ONE = row("A", 1, "古渡修通，首班轮渡五点开（上）",
               "民生版消息：古渡修通后，首班轮渡由东堤出发。东堤的候船棚改为售票处，巡夜由镇公所每夜（下转第二版）")
PAGE_TWO = row("C", 2, "古渡修通，首班轮渡五点开（下）",
               "（上接第一版）两次。候船棚每日五时开门。")
NEIGHBOUR = row("B", 3, "芦苇编织社访谈", "芦编收购站秋季统购已开始。渡口 防汛。", event="HANDCRAFT-1982")
PHRASE = "东堤的候船棚改为售票处，巡夜由镇公所每夜两次"
BAD_CLUE = {"id": "stale", "from": "A", "to": "C", "registered_at": "2026-12-01T09:00+08:00"}
GOOD_CLUE = {"id": "ok", "from": "A", "to": "C", "registered_at": "2026-07-23T09:00+08:00"}


def test_cross_page_phrase_is_readback_per_page():
    report = execute(case([PAGE_ONE, PAGE_TWO, NEIGHBOUR], [GOOD_CLUE], PHRASE))
    seams = report["stages"]["continuation_seams"]
    assert seams["summary"]["跨版可回读"] == 1
    hit = seams["cross_page_hits"][0]
    assert [piece["id"] for piece in hit["pieces"]] == ["A", "C"]
    for piece in hit["pieces"]:
        original = {"A": PAGE_ONE, "C": PAGE_TWO}[piece["id"]]["extract"]
        assert original[piece["start"]:piece["end"]] == piece["text"]


def test_adjacent_article_is_never_glued_into_the_quote():
    report = execute(case([PAGE_ONE, PAGE_TWO, NEIGHBOUR], [GOOD_CLUE], PHRASE))
    articles = report["stages"]["continuation_seams"]["articles"]
    assert [article["pages"] for article in articles] == [["A", "C"]]
    assert all("B" not in article["pages"] for article in articles)


def test_stale_clue_does_not_remove_independent_hits():
    kept = execute(case([PAGE_ONE, PAGE_TWO, NEIGHBOUR], [GOOD_CLUE], PHRASE))
    recomputed = execute(case([PAGE_ONE, PAGE_TWO, NEIGHBOUR], [BAD_CLUE], PHRASE))
    assert recomputed["stages"]["continuation_seams"]["rejected"][0]["reason"] == "LATE_CLUE"
    # A 与 C 都有版面上的续文标记和同题系列，线索失效后仍然接得上
    assert [row["id"] for row in kept["results"]] == [row["id"] for row in recomputed["results"]]
    # 邻稿 B 本来就是凭自己摘文命中的
    assert "B" in [row["id"] for row in recomputed["results"]]


def test_pending_seam_is_visible_and_does_not_rank():
    orphan = row("D", 9, "另一条消息（下）", "（上接第一版）无关文字。", event="OTHER")
    report = execute(case([PAGE_ONE, orphan], [], PHRASE))
    seams = report["stages"]["continuation_seams"]
    assert seams["seams"] == []
    # 只有一侧标记、标题又不同，接缝留在待核清单
    assert any(seam["to"] == "D" for seam in report["pending_seams"])


CLUELESS_ONE = row("E", 1, "夜航通告（上）", "渡口夜间通航。巡夜由镇公所每夜", event="")
CLUELESS_TWO = row("F", 2, "夜航通告（下）", "两次。镇公所加派值班。", event="")
CLUELESS_PHRASE = "巡夜由镇公所每夜两次"


def only_clue_case(clues):
    return execute(case([CLUELESS_ONE, CLUELESS_TWO], clues, CLUELESS_PHRASE))


def test_failed_clue_recomputes_and_keeps_only_independent_hits():
    good = only_clue_case([{"id": "ok", "from": "E", "to": "F", "registered_at": "2026-07-23T09:00+08:00"}])
    assert good["stages"]["continuation_seams"]["summary"]["跨版可回读"] == 1
    # 整句跨版可回读的文章只占一个排序名额，锚定首段
    assert [item["id"] for item in good["results"]] == ["E"]

    stale = only_clue_case([{"id": "stale", "from": "E", "to": "F", "registered_at": "2026-12-01T09:00+08:00"}])
    seams = stale["stages"]["continuation_seams"]
    assert seams["rejected"][0]["reason"] == "LATE_CLUE"
    # 线索是唯一的续文证据，失效后接缝与跨版命中一起撤销
    assert seams["seams"] == [] and seams["cross_page_hits"] == []
    ids = [item["id"] for item in stale["results"]]
    assert ids == ["E"]                                                   # 正文自己命中，照常保留
    assert "F" not in ids                                                 # 不再有跨版整句撑起的名额
