from collections import Counter
from .contracts import link_reference
from .folio import evidence_issues, handoff


def run(case, prior):
    choices=prior["edition_ranking"]["ranked"]
    source={r["id"]:r for r in prior["imprint_archive"]["records"]}
    details=prior["headline_postings"]["hits"]
    terms={item["id"]:item["terms"] for item in details}
    links=prior["errata_links"]
    seams=prior.get("continuation_seams", {})
    articles={page: article for article in seams.get("articles", []) for page in article["pages"]}
    quotes={}
    for hit in seams.get("cross_page_hits", []):
        for page in hit["pages"]:
            quotes.setdefault(page, hit)
    results=[]
    for record in choices:
        ref=record["id"]
        extra = [link_reference(path, source[path["id"]]) for path in links["chains"].get(ref, [])]
        row = handoff(record,source[ref],terms.get(ref,prior["issue_request"]["keywords"]),case.get("historical_terms",{}),extra)
        if ref in articles:
            row["continuation"] = continuation_view(articles[ref], quotes.get(ref))
            if not articles[ref].get("complete"):
                row["continuation"]["note"] = "跨版整句尚不能逐段回读到原版，未计入引文"
        results.append(row)
    return {"results":results,"citation_audit":evidence_issues(results),
            "pending_seams": seams.get("pending", []),
            "rejected":links["rejected"],
            "by_edition":dict(Counter(row["edition"] for row in results)),
            "status":"ARCHIVE_CITATIONS_READY" if results else "NO_ISSUE_IN_SCOPE",
            "summary":{"版面证据":len(results),"关联勘误":sum(len(r["corrections"]) for r in results),
                       "跨版整句":sum(1 for row in results if row.get("continuation",{}).get("quote")),
                       "待核接缝":len(seams.get("pending", [])),"排除引用":len(links["rejected"])}}


def continuation_view(article, quote):
    """把一篇文章的跨版出处与待核接缝整理给回放页面。"""
    view = {
        "pages": article["pages"],
        "segments": [{"id": segment["id"], "published": segment["published"], "edition": segment["edition"],
                      "page": segment["page"], "text": segment["text"]} for segment in article["segments"]],
        "quote": None,
    }
    if quote:
        view["quote"] = {"phrase": quote["phrase"], "pieces": quote["pieces"]}
    return view
