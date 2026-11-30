from .question import parse, quoted_phrases, scope_summary


def run(case, prior):
    req, terms, places, aliases = parse(case["request"],case["query"],case.get("city_aliases",{}))
    phrases = quoted_phrases(case.get("query", ""))
    return {"keywords":list(terms),"phrases":phrases,"city_keys":places,"known_cities":aliases,"from_day":req.from_day.isoformat(),
            "through":req.through.isoformat(),"as_at":req.as_at.isoformat(),"editions":list(req.editions),
            "include_corrections":req.include_corrections,"target_event":req.event,
            "summary":scope_summary(req, places, terms)}
