"""Atomic publication of an already authorized archive selection."""

from contextlib import nullcontext

from app.fixture_supabase import FixtureClient, FixtureStore


def atomic_group(client, table: str, row_ids):
    """Pass all intended keys up front. Raise inside the group on any failed confirmation."""
    keys = tuple(row_ids)
    if len(keys) < 2:
        return nullcontext(client)
    if type(client) is not FixtureClient or type(client.store) is not FixtureStore:
        raise RuntimeError("Atomic multi-row archive writes require the in-memory fixture store")
    return client.transaction(table, keys)
