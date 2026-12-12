-- PROPOSAL ONLY. Owner and DB authority approval required. NO DEPLOY. DO NOT APPLY.
-- Assumes the repository's public tables, keys, UTF-8 database and existing roles.
-- Review actual DDL, triggers, default privileges and service_role access before use.
-- p_archive is the canonical community UUID string. p_members is the complete raw
-- photo ID array in UTF-8 byte order. Never add display IDs or resolve aliases here.
-- The trusted service must authenticate the caller, bind the account and email itself,
-- and retain route, privacy, cache/alias and form checks. Never forward client JSON.
-- Each RPC has one conditional DML statement. Zero rows or an error means failure.
-- No fallback. A statement snapshot does not exclude later membership additions.
-- row_security = off makes a policy-filtered view an error for an ordinary invoker.
BEGIN;

CREATE FUNCTION public.archive_insert_story(p_archive text, p_members text[], p_row jsonb)
RETURNS SETOF public.annotations
LANGUAGE sql VOLATILE STRICT SECURITY INVOKER
SET search_path = pg_catalog, pg_temp
SET row_security = off
AS $story$
WITH scope AS (
    SELECT c.id, c.slug, p_row -> 'data' AS d
    FROM public.communities AS c
    WHERE current_user = 'service_role'
      AND c.id::text = p_archive
      AND c.slug ~ '[^[:space:]]'
      AND (c.privacy IN ('public', 'unlisted')
           OR (c.privacy = 'private' AND c.owner_id::text = p_row #>> '{data,user_id}'))
      -- Compare every durable row, without DISTINCT, pagination or alias expansion.
      -- The composite PK excludes duplicates. Lock the existing membership rows.
      AND cardinality(p_members) > 0
      AND p_members COLLATE "C" = ARRAY(
          SELECT pc.photo_id FROM public.photo_communities AS pc
          WHERE pc.community_id = c.id
          ORDER BY pc.photo_id COLLATE "C" FOR SHARE OF pc
      )
      AND NOT EXISTS (
          SELECT FROM unnest(p_members) AS m(pid)
          LEFT JOIN public.photos AS p ON p.photo_id = m.pid
          WHERE p.photo_id IS NULL OR m.pid !~ '[^[:space:]]'
             OR m.pid IN ('.', '..') OR m.pid ~ '[[:cntrl:]/]' OR strpos(m.pid, chr(92)) > 0
      )
    FOR SHARE OF c
), person_target AS (
    SELECT s.*, i.identity_id, i.anchor_ids
    FROM scope AS s
    JOIN public.identities AS i ON i.identity_id = CASE
        WHEN s.d ->> 'target_id' ~ '^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$'
        THEN (s.d ->> 'target_id')::uuid END
    WHERE s.d ->> 'target_type' = 'identity'
      AND i.merged_into IS NULL AND i.state = 'CONFIRMED'
      AND i.name ~ '[^[:space:]]' AND i.name !~ '^[[:space:]]*Unidentified'
      AND jsonb_typeof(i.anchor_ids) = 'array'
    FOR SHARE OF i
), anchors AS (
    SELECT CASE WHEN jsonb_typeof(e) = 'string' THEN e #>> '{}'
                WHEN jsonb_typeof(e -> 'face_id') = 'string' THEN e ->> 'face_id'
           END AS fid
    FROM person_target AS t
    CROSS JOIN LATERAL jsonb_array_elements(t.anchor_ids) AS item(e)
), photo_target AS (
    -- Membership alone does not prove the photo still exists. Lock the raw target.
    SELECT s.*, p.photo_id
    FROM scope AS s
    JOIN public.photos AS p ON p.photo_id = s.d ->> 'target_id'
    WHERE s.d ->> 'target_type' = 'photo'
      AND p.photo_id COLLATE "C" = ANY(p_members)
    FOR SHARE OF p
), verified AS (
    SELECT t.id, t.slug, t.d, 'identity' AS target_type,
           t.identity_id::text AS identity_id, NULL::text AS photo_id
    FROM person_target AS t
    WHERE (
        -- Only an actual anchor linked to a raw member can establish person visibility.
        SELECT bool_and(p.photo_id IS NOT NULL AND a.fid ~ '[^[:space:]]'
                        AND coalesce(to_jsonb(f) -> 'identity_id', 'null'::jsonb)
                            IN ('null'::jsonb, to_jsonb(t.identity_id)))
           AND bool_or(p.photo_id = ANY(p_members))
        FROM anchors AS a
        LEFT JOIN public.photo_faces AS f ON f.face_id = a.fid
        LEFT JOIN public.photos AS p ON p.photo_id = f.photo_id
    )
    UNION ALL
    SELECT id, slug, d, 'photo', NULL::text, photo_id
    FROM photo_target
)
INSERT INTO public.annotations (annotation_id, identity_id, photo_id, type, status, data, updated_at)
SELECT d ->> 'annotation_id', t.identity_id, t.photo_id, 'story', d ->> 'status',
       d, (d ->> 'submitted_at')::timestamptz
FROM verified AS t
-- Rebuild both objects to check the complete key sets, JSON types and mirrors.
WHERE p_row = jsonb_build_object(
      'annotation_id', d ->> 'annotation_id', 'identity_id', t.identity_id,
      'photo_id', t.photo_id, 'type', 'story', 'status', d ->> 'status',
      'data', d, 'updated_at', d ->> 'submitted_at')
  AND d = jsonb_build_object(
      'community_id', t.id, 'community_slug', t.slug,
      'annotation_id', d ->> 'annotation_id', 'target_type', t.target_type,
      'target_id', coalesce(t.identity_id, t.photo_id), 'type', 'story', 'value', d ->> 'value',
      'author', d ->> 'author', 'submitted_at', d ->> 'submitted_at',
      'reviewed_by', NULL, 'reviewed_at', NULL)
      || CASE
          WHEN d ->> 'status' = 'pending_unverified' THEN
              jsonb_build_object('status', 'pending_unverified', 'submitted_by', 'anonymous')
          WHEN d ->> 'status' = 'pending'
           AND d ->> 'user_id' ~ '^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$'
           AND d ->> 'user_id' <> '00000000-0000-0000-0000-000000000000'
           AND d ->> 'submitted_by' ~ '^[^@[:space:][:cntrl:]]+@[^@[:space:][:cntrl:]]+$'
          THEN jsonb_build_object('status', 'pending', 'submitted_by', d ->> 'submitted_by',
                                  'user_id', d ->> 'user_id')
         END
  AND d ->> 'annotation_id' ~ '^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$'
  AND d ->> 'submitted_at' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}T([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]([.][0-9]{6})?[+]00:00$'
  AND char_length(d ->> 'value') BETWEEN 1 AND 10000
  AND d ->> 'value' !~ '^[[:space:]]|[[:space:]]$'
  AND char_length(d ->> 'author') BETWEEN 1 AND 200
  AND d ->> 'author' !~ '^[[:space:]]|[[:space:]]$'
ON CONFLICT (annotation_id) DO NOTHING
RETURNING *;
$story$;

REVOKE ALL ON FUNCTION public.archive_insert_story(text, text[], jsonb) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.archive_insert_story(text, text[], jsonb) TO service_role;

CREATE FUNCTION public.archive_mark_read(p_archive text, p_members text[], p_expected jsonb)
RETURNS SETOF public.notifications
LANGUAGE sql VOLATILE STRICT SECURITY INVOKER
SET search_path = pg_catalog, pg_temp
SET row_security = off
AS $receipt$
WITH scope AS (
    SELECT c.id
    FROM public.communities AS c
    WHERE current_user = 'service_role'
      AND c.id::text = p_archive
      AND (c.privacy IN ('public', 'unlisted')
           OR (c.privacy = 'private' AND c.owner_id::text = p_expected ->> 'user_id'))
      AND cardinality(p_members) > 0
      AND p_members COLLATE "C" = ARRAY(
          SELECT pc.photo_id FROM public.photo_communities AS pc
          WHERE pc.community_id = c.id
          ORDER BY pc.photo_id COLLATE "C" FOR SHARE OF pc
      )
      AND NOT EXISTS (
          SELECT FROM unnest(p_members) AS m(pid)
          LEFT JOIN public.photos AS p ON p.photo_id = m.pid
          WHERE p.photo_id IS NULL OR m.pid !~ '[^[:space:]]'
             OR m.pid IN ('.', '..') OR m.pid ~ '[[:cntrl:]/]' OR strpos(m.pid, chr(92)) > 0
      )
    FOR SHARE OF c
), target AS (
    SELECT i.identity_id, coalesce(i.anchor_ids, '[]'::jsonb) || coalesce(i.candidate_ids, '[]'::jsonb) AS entries
    FROM public.identities AS i
    WHERE i.identity_id = CASE
              WHEN p_expected ->> 'identity_id' ~ '^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$'
              THEN (p_expected ->> 'identity_id')::uuid END
      AND i.merged_into IS NULL
      AND (i.anchor_ids IS NULL OR jsonb_typeof(i.anchor_ids) = 'array')
      AND (i.candidate_ids IS NULL OR jsonb_typeof(i.candidate_ids) = 'array')
    FOR SHARE OF i
), faces AS (
    SELECT t.identity_id,
           CASE WHEN jsonb_typeof(e) = 'string' THEN e #>> '{}'
                WHEN jsonb_typeof(e -> 'face_id') = 'string' THEN e ->> 'face_id'
           END AS fid
    FROM target AS t
    CROSS JOIN LATERAL jsonb_array_elements(t.entries) AS item(e)
)
UPDATE public.notifications AS n
SET is_read = true
FROM scope AS s
WHERE n.is_read IS FALSE
  AND n.id = CASE WHEN p_expected ->> 'id' ~ '^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$'
                  THEN (p_expected ->> 'id')::uuid END
  AND n.user_id::text = p_expected ->> 'user_id'
  AND n.user_id <> '00000000-0000-0000-0000-000000000000'::uuid
  -- Compare the current row directly in UPDATE, including both nullable targets.
  -- A physical community_id column requires an exact, non-null archive match.
  AND p_expected = jsonb_build_object(
      'id', n.id, 'user_id', n.user_id, 'photo_id', n.photo_id, 'identity_id', n.identity_id)
      || CASE WHEN to_jsonb(n) ? 'community_id'
              THEN jsonb_build_object('community_id', s.id) ELSE '{}'::jsonb END
  AND (NOT (to_jsonb(n) ? 'community_id') OR to_jsonb(n) -> 'community_id' = to_jsonb(s.id))
  AND (n.photo_id IS NOT NULL OR n.identity_id IS NOT NULL OR p_expected ? 'community_id')
  AND (n.photo_id IS NULL OR n.photo_id = ANY(p_members))
  AND (n.identity_id IS NULL OR (
      -- A legacy identity-only notice requires every entry to be local.
      -- With a proven archive or photo, at least one local entry is required.
      SELECT bool_and(p.photo_id IS NOT NULL AND a.fid ~ '[^[:space:]]'
                      AND coalesce(to_jsonb(f) -> 'identity_id', 'null'::jsonb)
                          IN ('null'::jsonb, to_jsonb(a.identity_id)))
         AND CASE WHEN p_expected ? 'community_id' OR n.photo_id IS NOT NULL
                  THEN bool_or(p.photo_id = ANY(p_members))
                  ELSE bool_and(p.photo_id = ANY(p_members)) END
      FROM faces AS a
      LEFT JOIN public.photo_faces AS f ON f.face_id = a.fid
      LEFT JOIN public.photos AS p ON p.photo_id = f.photo_id
      WHERE a.identity_id = n.identity_id
  ))
RETURNING n.*;
$receipt$;

REVOKE ALL ON FUNCTION public.archive_mark_read(text, text[], jsonb) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.archive_mark_read(text, text[], jsonb) TO service_role;

COMMIT;
