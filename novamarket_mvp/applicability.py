"""Deterministic applicability of regulation editions (NM-14).

Rules are selected from the catalog by:
- applicability scope: seller type/id, category, region, loyalty tier;
- date basis of the rule (purchase / event / request) and edition period;
- source priority (platform > company > seller policy);
- explicit equal-priority conflicts, which are never silently resolved.

The module never calls a language model and never reads evaluation references.
"""
from . import kb

DATE_FACT_KEYS = {
    "purchase": ("purchase_date", "order_date", "created_at"),
    "event": ("event_date", "delivered_at", "occurred_at", "created_at"),
    "request": ("request_date", "as_of", "created_at"),
}
SCOPE_FIELDS = ("seller_type", "category", "region", "loyalty")
CONTEXT_FIELDS = ("channel", "carrier", "payment_method", "method", "delivery_executor")


def day(value):
    if not value:
        return None
    return str(value)[:10]


def _facts_day(entry, facts, as_of):
    basis = entry.get("date_basis", "request")
    for key in DATE_FACT_KEYS.get(basis, ()):
        value = day(facts.get(key))
        if value:
            return value
    return day(as_of or facts.get("as_of"))


def scope_matches(entry, facts):
    scope = entry.get("scope") or {}
    for field in SCOPE_FIELDS:
        wanted = scope.get(field)
        if wanted and wanted != "any":
            if facts.get(field) != wanted:
                return False
    seller_ids = scope.get("seller_ids")
    if seller_ids and facts.get("seller_id") not in seller_ids:
        return False
    return True


def _specificity(entry, facts):
    score = 0
    scope = entry.get("scope") or {}
    for field in SCOPE_FIELDS:
        if scope.get(field) not in (None, "any"):
            score += 2
    if scope.get("seller_ids"):
        score += 3
    text = (entry.get("condition", "") + " " + entry.get("action", "")).casefold()
    for field in CONTEXT_FIELDS:
        value = facts.get(field)
        if value and str(value).casefold() in text:
            score += 4
    return score


def _active_for_date(entry, facts, as_of):
    published = day(entry.get("published_at"))
    visible = day(as_of or facts.get("as_of") or facts.get("request_date"))
    if published and visible and published > visible:
        return False
    target = _facts_day(entry, facts, as_of)
    if target is None:
        return False
    start = day(entry.get("effective_from"))
    end = day(entry.get("effective_to"))
    return (start is None or start <= target) and (end is None or target <= end)


def select(profile, rule_key, facts, as_of=None, *, catalog=None, with_citation=True):
    """Select one applicable edition for a rule key.

    Returns a dict with status:
      ok        -> ``entry`` (and ``citation`` when requested) are set;
      missing   -> no applicable edition (not an error: report no_rule);
      conflict  -> equally ranked active editions disagree; show both.
    """
    catalog = catalog if catalog is not None else kb.load_catalog(profile)
    facts = facts or {}
    candidates = [e for e in catalog.values()
                  if e.get("rule_key") == rule_key
                  and scope_matches(e, facts)
                  and _active_for_date(e, facts, as_of)]
    if not candidates:
        return {"rule_key": rule_key, "status": "missing", "entry": None,
                "entries": [], "conflict_entries": [], "citation": None}
    top_priority = max(int(e.get("priority", 0)) for e in candidates)
    top = [e for e in candidates if int(e.get("priority", 0)) == top_priority]
    conflict_groups = {e.get("conflict_group") for e in top if e.get("conflict_group")}
    if conflict_groups and (len(conflict_groups) > 1 or any(
            sum(1 for e in top if e.get("conflict_group") == g) > 1 for g in conflict_groups)):
        conflict_entries = sorted(
            [e for e in top if e.get("conflict_group") in conflict_groups],
            key=lambda e: e["source_id"])
        return {"rule_key": rule_key, "status": "conflict", "entry": None,
                "entries": conflict_entries, "conflict_entries": conflict_entries,
                "citation": None, "conflict_group": sorted(conflict_groups)[0]}
    # Parametric variants (channel/carrier/payment method) share scope and priority.
    ranked = sorted(top, key=lambda e: (-_specificity(e, facts), e["source_id"]))
    chosen = ranked[0]
    return {"rule_key": rule_key, "status": "ok", "entry": chosen,
            "entries": top, "conflict_entries": [],
            "citation": citation_for(profile, chosen) if with_citation else None}


def citation_for(profile, entry):
    return kb.citation(profile, entry["source_id"], "Действие")


def resolve(profile, rule_keys, facts, as_of=None, *, catalog=None, section="Действие",
            with_citation=True):
    """Resolve several rule keys for one decision context.

    Returns {"grounds": [...], "missing": [...], "conflicts": [...], "entries": {...}}.
    Citation uses the requested section (usually "Действие" or "Условие").
    """
    catalog = catalog if catalog is not None else kb.load_catalog(profile)
    grounds, missing, conflicts, entries = [], [], [], {}
    seen = set()
    for rule_key in rule_keys:
        if not rule_key or rule_key in seen:
            continue
        seen.add(rule_key)
        result = select(profile, rule_key, facts, as_of, catalog=catalog,
                        with_citation=with_citation)
        if result["status"] == "ok":
            entry = result["entry"]
            entries[rule_key] = entry
            if with_citation:
                citation = (result["citation"] if section == "Действие"
                            else kb.citation(profile, entry["source_id"], section))
                if citation:
                    grounds.append(citation)
        elif result["status"] == "conflict":
            conflict = {"rule_key": rule_key, "group": result.get("conflict_group"),
                        "sources": [e["source_id"] for e in result["conflict_entries"]],
                        "actions": [e["action"] for e in result["conflict_entries"]]}
            if with_citation:
                conflict["grounds"] = [kb.citation(profile, e["source_id"], section)
                                       for e in result["conflict_entries"]]
            conflicts.append(conflict)
        else:
            missing.append(rule_key)
    return {"grounds": grounds, "missing": missing, "conflicts": conflicts, "entries": entries}


def eligible_editions(profile, rule_key, facts, as_of=None, *, catalog=None):
    """Return all editions of a key active on the relevant date and matching scope."""
    catalog = catalog if catalog is not None else kb.load_catalog(profile)
    return sorted([e for e in catalog.values()
                   if e.get("rule_key") == rule_key
                   and scope_matches(e, facts or {})
                   and _active_for_date(e, facts or {}, as_of)],
                  key=lambda e: (int(e.get("priority", 0)), e.get("effective_from", ""),
                                 e["source_id"]))
