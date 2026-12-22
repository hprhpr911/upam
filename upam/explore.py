"""Read-only discovery of public experiences from manifest metadata."""
from __future__ import annotations

from collections import Counter
from datetime import datetime
import random
import unicodedata

MODES = ("mixed", "match", "oldest", "random")


def _normalize(value: str) -> str:
    return unicodedata.normalize("NFKC", value).strip().casefold()


def _terms(values: list[str] | None) -> set[str]:
    if values is None:
        return set()
    if not isinstance(values, list) or any(not isinstance(v, str) or not _normalize(v) for v in values):
        raise ValueError("skills and interests must be lists of non-empty strings")
    return {_normalize(v) for v in values}


def _created(row: dict) -> float:
    # An unknown date cannot establish that an experience is older.
    try:
        stamp = datetime.fromisoformat(row["created_at"].replace("Z", "+00:00"))
        if stamp.tzinfo is not None:
            return stamp.timestamp()
    except (ValueError, KeyError, AttributeError, OverflowError):
        pass
    return float("inf")


def explore(records: list[dict], *, skills: list[str] | None = None, interests: list[str] | None = None,
            mode: str = "mixed", limit: int = 6, seed: int | None = None) -> list[dict]:
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    if type(limit) is not int or limit < 1:
        raise ValueError("limit must be a positive integer")
    if seed is not None and type(seed) is not int:
        raise ValueError("seed must be an integer")
    terms = _terms(skills) | _terms(interests)
    if mode == "match" and not terms:
        raise ValueError("match requires skills or interests")

    public = [r for r in records if r.get("type") == "note" and r.get("visibility") == "public"]
    visits = Counter(r["revisit_of"] for r in public if "revisit_of" in r)
    candidates = []
    for row in public:
        if "unresolved" not in row:
            continue
        item = {k: row[k] for k in ("id", "author", "source", "created_at", "about", "form", "unresolved")}
        fields = [item["about"], item["form"], *item["unresolved"].values()]
        text = _normalize("\n".join(fields))
        item["matched"] = sorted(term for term in terms if term in text)
        item["public_revisits"] = visits[item["id"]]
        candidates.append(item)

    # Preserve manifest order for timestamp ties. Shuffle a separate list.
    queues = {}
    if mode in ("mixed", "match"):
        matches = [r for r in candidates if r["matched"]]
        matches.sort(key=lambda r: (-len(r["matched"]), _created(r)))
        queues["match"] = iter(matches)
    if mode in ("mixed", "oldest"):
        waiting = [r for r in candidates if not r["public_revisits"]]
        queues["oldest"] = iter(sorted(waiting, key=_created))
    if mode in ("mixed", "random"):
        random.Random(seed).shuffle(candidates)
        queues["random"] = iter(candidates)

    seen = set()
    results = []
    while queues:
        for reason, queue in list(queues.items()):
            item = next((r for r in queue if r["id"] not in seen), None)
            if item is None:
                del queues[reason]
                continue
            seen.add(item["id"])
            results.append(dict(item, reason=reason))
            if len(results) == limit:
                return results
    return results
