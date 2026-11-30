from collections import defaultdict
from .contracts import Rated, ordered


def assign(indexed, hits, links, continuation=None):
    """按直接证据与链路衰减排序。

    跨版整句只有每段都能回读到原版时才在这里占一个排序名额（`continuation["cross_page_hits"]`）；
    待核接缝与回读失败的命中不参与排序。正文自己命中的版面始终凭原文依据照常参赛。
    """
    by_key={row["id"]:row for row in indexed}
    choices=[]
    contributions=defaultdict(list)
    for result in hits:
        ref=result["id"]
        entry=by_key[ref]
        links_for=links.get(ref,[])
        for event in links_for:
            contributions[event["id"]].append((result["recall"] * (0.72 ** event["depth"]),ref))
        score=5*result["recall"]+0.05*len(result["terms"])+0.12*result["event_match"]
        choices.append(Rated(ref,score,entry["kind"],len(links_for),len(result["terms"])))
    preferred = {row.key for row in choices}
    for ref, parent_values in contributions.items():
        if ref in preferred:
            continue
        strongest = max(value for value, _ in parent_values)
        choices.append(Rated(ref,5*strongest,by_key[ref]["kind"],0,0))
    for hit in (continuation or {}).get("cross_page_hits", []):
        anchor = hit["pages"][0]
        if anchor in preferred or anchor not in by_key:
            continue
        choices.append(Rated(anchor, 5.0, by_key[anchor]["kind"], 0, len(hit["pieces"]), "跨版续文"))
        preferred.add(anchor)
    return ordered(choices,by_key), dict(contributions)


def editions(ranked, index, limit):
    if type(limit) is not int or not 1 <= limit <= 12:
        raise ValueError("编目查阅单限制为 1–12 份")
    representatives=[]
    cache=set()
    for item in ranked:
        source=index[item.key]
        key=source["published"],source["edition"],source["page"],source["city_key"]
        if key in cache:
            continue
        representatives.append(item)
        cache.add(key)
        if len(representatives)==limit:
            break
    return representatives



def coverage(eligible, chosen, sources):
    kept = {entry.key for entry in chosen}
    groups = defaultdict(list)
    for item in eligible:
        location = sources[item.key]
        groups[(location["city_key"], location["published"], location["edition"], location["page"])].append(item.key)
    return [
        {"city": signature[0], "issue": signature[1], "edition": signature[2],
         "page": signature[3], "competing_items": len(keys),
         "selected": next((key for key in keys if key in kept), None),
         "omitted": [key for key in keys if key not in kept]}
        for signature, keys in groups.items()
    ]
