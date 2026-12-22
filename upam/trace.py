"""Read-only traversal of explicit references, without inferring causality."""
from __future__ import annotations

from collections import defaultdict, deque
import json
from pathlib import Path


def trace(records: list[dict], log: Path, start: str, depth: int = 4) -> dict:
    if type(depth) is not int or depth < 0:
        raise ValueError("depth must be a non-negative integer")
    by_id = {}
    neighbors = defaultdict(list)
    for row in records:
        key = row["id"]
        if key in by_id:
            raise ValueError(f"ambiguous record ID: {key}")
        by_id[key] = row
        # Links are records in their own right. Keep parallel judgments distinct.
        if row["type"] == "link":
            refs = [row["from"], row["to"]]
        else:
            refs = list(row.get("related", []))
            if "revisit_of" in row:
                refs.append(row["revisit_of"])
            if "influence" in row:
                refs.append(row["influence"]["target"])
            if "reply_to_link" in row:
                refs.append(row["reply_to_link"])
        for ref in refs:
            if not isinstance(ref, str):
                raise ValueError(f"invalid reference in {key}")
            neighbors[key].append(ref)
            neighbors[ref].append(key)

    if start not in by_id:
        raise KeyError(start)
    distances = {start: 0}
    via = {start: None}
    queue = deque([start])
    missing = []
    boundary = set()
    while queue:
        current = queue.popleft()
        for ref in neighbors[current]:
            if ref not in by_id:
                missing.append({"record": current, "missing": ref})
            elif ref not in distances:
                if distances[current] == depth:
                    boundary.add(current)
                else:
                    distances[ref] = distances[current] + 1
                    via[ref] = current
                    queue.append(ref)

    events = []
    warnings = []
    if log.is_file():
        with log.open(encoding="utf-8") as stream:
            for line_no, line in enumerate(stream, 1):
                try:
                    event = json.loads(line)
                    if event.get("op") != "merge":
                        continue
                    ids = event["ids"]
                    if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
                        raise ValueError
                    hits = [i for i in ids if i in distances]
                    if hits:
                        events.append({"at": event["at"], "ids": hits})
                except (ValueError, AttributeError, KeyError):
                    warnings.append(f"unreadable operations.jsonl line {line_no}")
    else:
        warnings.append("operations.jsonl unavailable")

    return {
        "start": start,
        "records": [dict(by_id[key], distance=d, via=via[key]) for key, d in distances.items()],
        "boundary": sorted(boundary),
        "unresolved": missing,
        "local_merges": events,
        "warnings": warnings,
    }
