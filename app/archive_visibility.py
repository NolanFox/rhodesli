"""Proposed archive visibility. Only the owner and a verified administrator have private access."""


def listed(community):
    # Real loader projections must include the column. Offline fixture dictionaries
    # may omit it, in which case the schema default applies. Explicit null never does.
    return isinstance(community, dict) and community.get("privacy", "public") == "public"


def visible(community, user, path):
    if not isinstance(community, dict):
        return False
    if listed(community):
        return True
    if path in {"/sitemap.xml", "/api/onboarding/discover"}:
        return False
    if community.get("privacy") == "unlisted":
        return "search" not in path.split("/")[-1] and path != "/api/search"
    if user is None:
        return False
    owner = community.get("owner_id")
    return user.is_admin is True or (
        isinstance(owner, str) and bool(owner.strip()) and owner == user.id
    )
