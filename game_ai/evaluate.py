"""Evaluate offline intent predictions without retaining dialogue or player identifiers."""

import json
import sys
from collections import defaultdict


def compare(rows, threshold=0.7):
    result = defaultdict(
        lambda: dict(total=0, baseline=0, with_model=0, regressions=0, accepted=0)
    )
    for row in rows:
        score = row["confidence"]
        if not 0 <= score <= 1:
            raise ValueError("confidence out of range")
        stats = result[row["split"]]
        baseline = row["baseline"]
        # Only route previously unresolved requests to a classifier.
        accept = (
            baseline == "unknown"
            and score >= threshold
            and row["candidate"] in row["allowed"]
        )
        chosen = row["candidate"] if accept else baseline
        stats["total"] += 1
        stats["accepted"] += int(accept)
        stats["baseline"] += int(baseline == row["gold"])
        stats["with_model"] += int(chosen == row["gold"])
        stats["regressions"] += int(baseline == row["gold"] and chosen != row["gold"])
    return dict(result)


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf8") as source:
        rows = [json.loads(line) for line in source if line.strip()]
    print(
        json.dumps(
            compare(rows, float(sys.argv[2]) if len(sys.argv) > 2 else 0.7), indent=2
        )
    )
