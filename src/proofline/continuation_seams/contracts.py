import re
from dataclasses import dataclass
from datetime import datetime, timezone
from unicodedata import combining, normalize

EDITIONS = ("晨刊", "晚刊", "补刊", "专页")

# 版面上的续文标记：左版文末的「下转…版」，右版文首的「上接…版」。
_EDITION = r'(?:(晨刊|晚刊|补刊|专页)\s*)?'
_NUMBER = r'([一二三四五六七八九十百零〇两\d]+)'
_TAIL = re.compile(
    r'[（(]?\s*下转\s*' + _EDITION + r'第?\s*' + _NUMBER + r'\s*版\s*[）)]?\s*[。．.，,；;、：:]?[ \t　]*$'
)
_HEAD = re.compile(
    r'^\s*[（(]?\s*上接\s*' + _EDITION + r'第?\s*' + _NUMBER + r'\s*版\s*[）)]?\s*[。．.，,；;、：:]?[ \t　]*'
)
_STEM = re.compile(r'[（(]\s*(?:续[一二三四五六七八九十\d]*|上篇|下篇|上|下)\s*[）)]')

_DIGITS = {
    "零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
    "五": 5, "六": 6, "七": 7, "八": 8, "九": 9,
}


def page_number(raw):
    """把「四」「十二」「二十三」「4」这类版号写法折成整数。"""
    raw = raw.strip()
    if raw.isdigit():
        return int(raw)
    if raw == "十":
        return 10
    if "百" in raw:
        hundreds, _, rest = raw.partition("百")
        return _DIGITS.get(hundreds, 1) * 100 + (page_number(rest) if rest else 0)
    if "十" in raw:
        tens, _, ones = raw.partition("十")
        return (_DIGITS.get(tens, 1) if tens else 1) * 10 + (_DIGITS.get(ones, 0) if ones else 0)
    return _DIGITS.get(raw, 0)


def marker_at(folded, side):
    """在折叠后的版面文字中找续文标记，返回折叠坐标与所指版号。"""
    found = (_TAIL.search if side == "tail" else _HEAD.match)(folded)
    if not found:
        return None
    return {"side": side, "edition": found.group(1) or "", "page": page_number(found.group(2)),
            "start": found.start(), "end": found.end()}


def head_marker(folded):
    return marker_at(folded, "head")


def tail_marker(folded):
    return marker_at(folded, "tail")


def points_at(marker, record):
    """标记所指版号是否落在某条版面记录上；未写版次时只看版号。"""
    if marker is None or not marker["page"] or marker["page"] != record.get("page"):
        return False
    return not marker["edition"] or marker["edition"] == record.get("edition")


def stem(headline):
    """标题主文：去掉「（上）」「（下）」「（续二）」这类版序标记。"""
    text = normalize("NFKC", headline).casefold()
    previous = None
    while previous != text:
        previous = text
        text = _STEM.sub("", text)
    return "".join(text.split())


def clock(raw):
    moment = datetime.fromisoformat(raw)
    if moment.utcoffset() is None:
        raise ValueError("续文线索登记时间缺少时区")
    return moment.astimezone(timezone.utc)


@dataclass(frozen=True)
class Clue:
    key: str
    source: str
    target: str
    logged: datetime | None
    directed: bool = True

    @classmethod
    def read(cls, row):
        if not isinstance(row, dict):
            raise TypeError("续文线索须为对象")
        pair = row.get("pair") or row.get("pages")
        if pair is not None:
            if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                raise ValueError("续文线索的版面对须为两项")
            source, target = pair
            directed = False
        else:
            source = _first(row, "from", "source", "from_page", "from_id", "continues_from")
            target = _first(row, "to", "target", "to_page", "to_id", "continues_to")
            directed = True
        if not _text(source) or not _text(target):
            raise ValueError("续文线索缺少起止版面")
        identity = _first(row, "id", "key", "clue_id") or f"{_text(source)}->{_text(target)}"
        stamp = _first(row, "registered_at", "archived_at", "catalogued_at", "recorded_at")
        return cls(_text(identity), _text(source), _text(target), clock(stamp) if stamp else None, directed)

    def turn(self, source, target):
        return Clue(self.key, source, target, self.logged, self.directed)


def _text(value):
    return value.strip() if isinstance(value, str) else ""


def _first(row, *names):
    for name in names:
        value = row.get(name)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def fold_with_origin(body):
    """把原文折成 NFKC + casefold，同时保留每个折叠字符对应的原始区间。

    跨版拼接沿用馆藏回读的同一套映射，拼好的每一段仍能切回各自原版。
    """
    folded, offsets = [], []
    start = 0
    while start < len(body):
        end = start + 1
        while end < len(body) and combining(body[end]):
            end += 1
        normalized = normalize("NFKC", body[start:end]).casefold()
        folded.append(normalized)
        offsets.extend([(start, end)] * len(normalized))
        start = end
    return "".join(folded), offsets
