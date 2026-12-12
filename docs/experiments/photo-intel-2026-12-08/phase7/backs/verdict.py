"""Aggregate the fixed queues after caller validation of custody, keys and readings."""

from finite import interval

MARKED = "BACK_WITH_WRITING_OR_STAMP"
BLANK = "BACK_BLANK"
UNSURE = "UNSURE"
LABELS = ("PHOTO_FRONT", MARKED, BLANK, "MOUNT_OR_CARD", "DOCUMENT", "OTHER", UNSURE)
CANDIDATES = ("suffix", "ink")


def _controls(key, originals, reader):
    positive = sum(reader[r["id"]] == MARKED for r in key if r["group"] == "positive")
    negative = sum(reader[r["id"]] == MARKED for r in key if r["group"] == "negative")
    matches = sum(
        reader[r["id"]] == reader[originals[r["key"]]]
        for r in key if r["group"] == "repeat"
    )
    return dict(positive_hits=positive, negative_hits=negative, repeat_matches=matches,
                passed=positive >= 2 and negative == 0 and matches >= 4)


def _summary(items, votes, unresolved, population=None):
    n = len(items)
    consensus = {label: sum(votes[k] == (label, label) for k in items) for label in LABELS}
    agreement = sum(consensus.values())
    hits = consensus[MARKED]
    secure = hits + consensus[BLANK]
    unknown = len(items & unresolved)
    counts = {"hits": hits, "secure_backs": secure}
    bounds = {metric: [count, count + unknown] for metric, count in counts.items()}
    report = dict(n=n, consensus=consensus, agreement=agreement, disagreements=n - agreement,
                  unresolved=unknown, bounds=bounds, **counts)
    report["abstentions"] = {
        name: sum(votes[k][i] == UNSURE for k in items)
        for i, name in enumerate(("first", "second"))
    }
    report["yield"] = hits / n
    report["secure_back_yield"] = secure / n
    report["yield_bounds"] = {metric: [value / n for value in limits] for metric, limits in bounds.items()}
    if population is not None:
        report["intervals"] = {}
        for metric, count in counts.items():
            limits = interval(count, n, population)
            report["intervals"][metric] = dict(population=population, count=limits,
                                                fraction=[v / population for v in limits])
    return report


def _comparison(candidate, blind, hits, unresolved, valid):
    shared = candidate & blind
    only, other = candidate - blind, blind - candidate
    gain = len(only & hits) - len(other & hits)
    low = gain - len(other & unresolved)
    high = gain + len(only & unresolved)
    decision = "INCONCLUSIVE"
    if valid:
        if low >= 5:
            decision = "ADOPT"
        elif high < 5:
            decision = "REJECT"
    return dict(
        n=len(candidate), candidate_hits=len(candidate & hits), blind_hits=len(blind & hits),
        shared=len(shared), shared_hits=len(shared & hits), shared_unresolved=len(shared & unresolved),
        candidate_only_hits=len(only & hits), blind_only_hits=len(other & hits),
        candidate_only_unresolved=len(only & unresolved), blind_only_unresolved=len(other & unresolved),
        gain=gain, gain_fraction=gain / len(candidate), bounds=[low, high], decision=decision,
    )


def assess(lists, key, first, second):
    """Accept verified inputs. Control failures retain descriptions but block action."""
    originals = {row["key"]: row["id"] for row in key if row["group"] == "study"}
    controls = dict(first=_controls(key, originals, first), second=_controls(key, originals, second))
    valid = controls["passed"] = controls["first"]["passed"] and controls["second"]["passed"]

    votes = {k: (first[identifier], second[identifier]) for k, identifier in originals.items()}
    hits = {k for k, pair in votes.items() if pair == (MARKED, MARKED)}
    unresolved = {k for k, (a, b) in votes.items() if a != b or a == UNSURE}
    queues = {name: set(lists[name]) for name in (*CANDIDATES, "blind")}
    populations = {"suffix": 65, "blind": 321}
    arms = {name: _summary(items, votes, unresolved, populations.get(name)) for name, items in queues.items()}
    comparisons = {
        name: _comparison(queues[name], queues["blind"], hits, unresolved, valid)
        for name in CANDIDATES
    }
    passing = [name for name in CANDIDATES if comparisons[name]["decision"] == "ADOPT"]

    def priority(name):
        result = comparisons[name]
        return result["bounds"][0], result["gain"], name == "suffix"

    recommended = max(passing, key=priority, default=None)
    decision = "INCONCLUSIVE"
    if passing:
        decision = "ADOPT"
    elif all(c["decision"] == "REJECT" for c in comparisons.values()):
        decision = "REJECT"
    return dict(
        decision=decision, recommended=recommended, passing=passing, controls=controls,
        inference_valid=valid, union=_summary(set(votes), votes, unresolved),
        arms=arms, comparisons=comparisons, propose_blind_documentary_year=valid and bool(hits),
    )
