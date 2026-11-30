from datetime import datetime

from .seams import chains, read_clues, resolve, validate_clues
from .stitch import assemble, crossed, find_phrase


def run(case, prior):
    records = prior["imprint_archive"]["records"]
    by_id = {row["id"]: row for row in records}
    clues, malformed = read_clues(case)
    clues, rejected = validate_clues(clues, by_id, datetime.fromisoformat(prior["issue_request"]["as_at"]))
    accepted, pending = resolve(records, clues)
    phrases = prior["issue_request"].get("phrases", [])
    articles, hits = [], []
    for chain in chains(accepted):
        built = assemble(chain, by_id)
        quotes = []
        for phrase in phrases:
            for hit in find_phrase(built, phrase):
                quotes.append({"phrase": phrase, "crossed": crossed(built, hit), **hit})
        complete = bool(quotes) and all(quote["crossed"] and all(piece["verified"] for piece in quote["pieces"])
                                        for quote in quotes)
        article = {
            "pages": chain,
            "text": built["text"],
            "segments": [_public(segment) for segment in built["segments"]],
            "quotes": quotes,
            "complete": complete,
        }
        articles.append(article)
        for quote in quotes:
            if not (quote["crossed"] and all(piece["verified"] for piece in quote["pieces"])):
                continue
            hits.append({
                "id": chain[0],
                "phrase": quote["phrase"],
                "pages": chain,
                "pieces": quote["pieces"],
                "complete": True,
            })
    articles.sort(key=lambda article: (by_id[article["pages"][0]]["published"], by_id[article["pages"][0]]["page"],
                                       article["pages"][0]))
    hits.sort(key=lambda hit: (hit["id"], hit["phrase"]))
    return {
        "phrases": phrases,
        "clues": [{"id": clue.key, "from": clue.source, "to": clue.target} for clue in clues],
        "malformed": malformed,
        "rejected": rejected,
        "seams": accepted,
        "pending": pending,
        "articles": articles,
        "cross_page_hits": hits,
        "summary": {
            "续文线索": len(clues) + len(rejected),
            "已核接缝": len(accepted),
            "待核接缝": len(pending),
            "整句引文": sum(len(article["quotes"]) for article in articles),
            "跨版可回读": len(hits),
        },
    }


def _public(segment):
    return {key: value for key, value in segment.items()
            if key not in {"offsets", "folded", "low", "high", "folded_start", "folded_end"}}
