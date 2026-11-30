# Rhodesli Permission Model

**Last updated:** 2026-11-30 (recovery candidate)

The shared service allows browsing public archives and administrator-only archive contributions. Existing sign-in and account actions retain their own permission checks. The registered viewer role has the public archive’s browse access and its own account actions.

---

## Auth Configuration

Auth is enabled when both `SUPABASE_URL` and `SUPABASE_ANON_KEY` environment variables are set. When auth is disabled (local development), all permission checks pass through.

| Variable | Purpose |
|----------|---------|
| `SUPABASE_URL` | Supabase project URL |
| `SUPABASE_ANON_KEY` | Legacy JWT anon key (must start with `eyJ...`) |
| `ADMIN_EMAILS` | Comma-separated list of admin emails |
| `SESSION_SECRET` | Cookie signing secret |

**Admin email:** `NolanFox@gmail.com` (configured via `ADMIN_EMAILS` env var)

---

## Auth Methods

- **Google OAuth** -- via Supabase, enabled in production
- **Email/password** -- via Supabase Auth REST API
- **Invite codes** -- required for signup (configured via `INVITE_CODES` env var)

Sessions are stored in httpOnly cookies. The `User` dataclass in `app/auth.py` has fields: `id`, `email`, `is_admin`.

---

## Current Permission Matrix

| Action | Anonymous | Logged-in User | Admin |
|--------|-----------|----------------|-------|
| Browse photos | Yes | Yes | Yes |
| View identities | Yes | Yes | Yes |
| Search | Yes | Yes | Yes |
| View photo context | Yes | Yes | Yes |
| Upload photos | No | No | Yes |
| Confirm identity | No | No | Yes |
| Reject identity | No | No | Yes |
| Merge identities | No | No | Yes |
| Rename identity | No | No | Yes |
| Detach face | No | No | Yes |
| Skip identity | No | No | Yes |
| Manage pending uploads | No | No | Yes |

A request guard requires an administrator for archive writes before parsing the body. It also protects upload status and staged previews. Synchronization endpoints authenticate the operator with a separate bearer token. Guest annotation routes are closed. Legacy submissions remain visible to administrators for review. Hosted receipt writes require verified service-only table reads. The rollout sequence is in the recovery runbook.

---

## Auth Guard Functions

Defined in `app/main.py`:

**`_check_admin(sess)`** -- Returns 401 (unauthenticated) or 403 (not admin), or `None` (allowed). When auth is disabled, always returns `None`.

**`_check_login(sess)`** -- Returns 401 (unauthenticated) or `None` (allowed). When auth is disabled, always returns `None`.

Both return HTTP 401 (not 303 redirect) so that HTMX `beforeSwap` handlers can intercept the response and show a login modal instead of replacing page content with a redirect target.

---

## HTMX Auth Pattern

Protected HTMX endpoints must return 401 status codes, not 303 redirects. HTMX silently follows redirects, which would cause the login page HTML to be swapped into the target element.

The client-side `htmx:beforeSwap` handler intercepts 401 responses and displays a login modal.

---

## Collection visibility

The shared application denies nonpublic community routes and omits those communities from the archive directory. The existing shared media bucket, caches and identifiers serve public material. Create private review bundles in an isolated local workspace and use the approved evidence exporter for derivatives. See [recovery and integration](../session_context/controlled-archive-recovery-2026-11-30.md).
