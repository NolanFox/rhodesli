"""Project the connection finder from confirmed, archive-local evidence only."""

from collections import Counter, defaultdict
from itertools import combinations

from app.archive_tree import _manual_adjacency, archive_people, person_photos
from core.registry import IdentityState
from rhodesli_ml.graph.social_graph import build_social_graph


def connection_people(scope, registry):
    """A candidate face alone cannot establish a person's presence in this network."""
    people = {}
    photos = {}
    for iid, row in archive_people(scope, registry).items():
        if row.get("state") != IdentityState.CONFIRMED.value or not isinstance(row.get("name"), str):
            continue
        owned = person_photos({**row, "candidate_ids": []}, scope)
        if owned:
            people[iid] = row
            photos[iid] = owned
    return people, photos


def connection_graph(scope, people, photos):
    """Rebuild edges before pathfinding. Never read the global co-occurrence file."""
    children, _, spouses = _manual_adjacency(scope, people, show_theory=False)
    relationships = [
        {"person_a": a, "person_b": b, "type": kind}
        for kind, adjacency in (("parent_child", children), ("spouse", spouses))
        for a in sorted(adjacency)
        for b in sorted(adjacency[a])
        if kind != "spouse" or a < b
    ]

    # Each authorized canonical photo contributes at most one count per pair.
    by_photo = defaultdict(set)
    for iid, ids in photos.items():
        for pid in ids:
            by_photo[pid].add(iid)
    counts = Counter(pair for group in by_photo.values() for pair in combinations(sorted(group), 2))
    shared = [{"person_a": a, "person_b": b, "count": count} for (a, b), count in sorted(counts.items())]
    graph = build_social_graph({"relationships": relationships}, {"edges": shared})
    # Preserve isolates and use only direct manual edges or observed co-occurrences.
    graph["nodes"] = sorted(people)
    graph["edges"] = [edge for edge in graph["edges"] if edge["type"] != "sibling_of"]
    return graph
