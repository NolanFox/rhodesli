"""Resolve undo through the effective decisions of an append-only ledger."""


def effective_decision(row, lookup, *, state_key, empty_state):
    """Resolve the active decision behind a materialized audit event."""
    if row is None or row[state_key] == empty_state:
        return None
    if row.get("undo_of") is None:
        return row
    restored = lookup(row["restores"])
    if restored is None or restored.get("undo_of") is not None or restored[state_key] == empty_state:
        raise ValueError("The review history is missing a restorable decision.")
    return restored


def undo_step(head, lookup, *, state_key, empty_state):
    """Return the active revision being undone and its effective predecessor."""
    current = effective_decision(head, lookup, state_key=state_key, empty_state=empty_state)
    if current is None:
        raise ValueError("There is no active decision to undo.")
    predecessor = lookup(current["supersedes"])
    if predecessor is None and current["supersedes"] is not None:
        raise ValueError("The review history is missing a prior decision.")
    previous = effective_decision(predecessor, lookup, state_key=state_key, empty_state=empty_state)
    return current["revision"], previous
