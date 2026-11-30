-- Commit one already verified public batch to the canonical catalog.
BEGIN;
SET LOCAL lock_timeout = '5s';

CREATE OR REPLACE FUNCTION public.publish_archive_batch(
    p_community_id uuid,
    p_community_slug text,
    p_job_id text,
    p_photos jsonb,
    p_verify_only boolean
) RETURNS integer
LANGUAGE plpgsql SECURITY INVOKER SET search_path = ''
AS $$
DECLARE
    photo jsonb;
    region jsonb;
    matching integer := 0;
    photo_key text;
    face_key text;
    object_key text;
    photo_width integer;
    photo_height integer;
    face_total integer;
BEGIN
    IF p_job_id IS NULL OR p_job_id !~ '^([0-9a-f]{8}|[0-9a-f]{32})$'
        OR p_verify_only IS NULL OR jsonb_typeof(p_photos) IS DISTINCT FROM 'array'
        OR jsonb_array_length(p_photos) > 200
        OR (jsonb_array_length(p_photos) = 0 AND NOT p_verify_only)
    THEN
        RAISE EXCEPTION 'Invalid publication batch';
    END IF;

    PERFORM 1 FROM public.communities c
    WHERE c.id = p_community_id AND c.slug = p_community_slug AND c.is_public IS TRUE
      AND COALESCE(c.config->>'privacy', 'public') = 'public'
      AND COALESCE(c.config->>'is_personal', 'false') = 'false'
    FOR SHARE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Publication destination is not a public archive';
    END IF;

    IF (SELECT count(DISTINCT entry->>'photo_id') FROM jsonb_array_elements(p_photos) entries(entry))
        <> jsonb_array_length(p_photos)
    THEN
        RAISE EXCEPTION 'Publication photo identifiers must be unique';
    END IF;

    FOR photo IN SELECT entry FROM jsonb_array_elements(p_photos) entries(entry) LOOP
        photo_key := photo->>'photo_id';
        object_key := photo->>'path';
        photo_width := (photo->>'width')::integer;
        photo_height := (photo->>'height')::integer;
        face_total := jsonb_array_length(photo->'faces');
        IF photo_key IS NULL OR photo_key !~ ('^inbox_' || p_job_id || '_[0-9a-f]{24}$')
            OR object_key IS DISTINCT FROM ('raw_photos/archive-' || p_job_id || '-' || right(photo_key, 24) || '.jpg')
            OR COALESCE(photo_width, 0) < 1 OR COALESCE(photo_height, 0) < 1
            OR NULLIF(btrim(photo->>'source'), '') IS NULL OR NULLIF(btrim(photo->>'collection'), '') IS NULL
            OR jsonb_typeof(photo->'faces') IS DISTINCT FROM 'array' OR face_total > 1000
        THEN
            RAISE EXCEPTION 'Invalid publication photo';
        END IF;
        IF EXISTS (SELECT 1 FROM public.photos p WHERE p.path = object_key AND p.photo_id <> photo_key) THEN
            RAISE EXCEPTION 'Publication path already belongs to another photo';
        END IF;
        IF NOT p_verify_only THEN
            INSERT INTO public.photos (
                photo_id, path, source, collection, source_url, width, height, face_count, job_id
            ) VALUES (
                photo_key, object_key, photo->>'source', photo->>'collection', photo->>'source_url',
                photo_width, photo_height, face_total, p_job_id
            ) ON CONFLICT (photo_id) DO NOTHING;
        END IF;
        PERFORM 1 FROM public.photos p
        WHERE p.photo_id = photo_key AND p.path = object_key AND p.job_id = p_job_id
          AND p.source = photo->>'source' AND p.collection = photo->>'collection'
          AND p.source_url IS NOT DISTINCT FROM (photo->>'source_url')
          AND p.width = photo_width AND p.height = photo_height AND p.face_count = face_total
        FOR SHARE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'Publication photo differs from the canonical row';
        END IF;

        FOR region IN SELECT entry FROM jsonb_array_elements(photo->'faces') entries(entry) LOOP
            face_key := region->>'face_id';
            IF face_key IS NULL OR face_key !~ '^inbox_[0-9a-f]{12}$' THEN
                RAISE EXCEPTION 'Invalid publication region';
            END IF;
            IF NOT p_verify_only THEN
                INSERT INTO public.photo_faces (face_id, photo_id, bbox)
                VALUES (face_key, photo_key, NULLIF(region->'bbox', 'null'::jsonb))
                ON CONFLICT (face_id) DO NOTHING;
            END IF;
            PERFORM 1 FROM public.photo_faces f
            WHERE f.face_id = face_key AND f.photo_id = photo_key
              AND f.bbox IS NOT DISTINCT FROM NULLIF(region->'bbox', 'null'::jsonb)
            FOR SHARE;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'Publication region differs from the canonical row';
            END IF;
        END LOOP;
        IF (SELECT count(*) FROM public.photo_faces f WHERE f.photo_id = photo_key) <> face_total THEN
            RAISE EXCEPTION 'Publication region count differs from the canonical rows';
        END IF;

        IF NOT p_verify_only THEN
            INSERT INTO public.photo_communities (photo_id, community_id) VALUES (photo_key, p_community_id)
            ON CONFLICT (photo_id, community_id) DO NOTHING;
        END IF;
        PERFORM 1 FROM public.photo_communities pc
        WHERE pc.photo_id = photo_key AND pc.community_id = p_community_id
        FOR SHARE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'Publication membership is missing';
        END IF;
        matching := matching + 1;
    END LOOP;
    RETURN matching;
END
$$;

REVOKE EXECUTE ON FUNCTION public.publish_archive_batch(uuid, text, text, jsonb, boolean)
FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.publish_archive_batch(uuid, text, text, jsonb, boolean) TO service_role;

DO $$
BEGIN
    IF has_function_privilege('anon', 'public.publish_archive_batch(uuid,text,text,jsonb,boolean)', 'EXECUTE')
        OR has_function_privilege('authenticated', 'public.publish_archive_batch(uuid,text,text,jsonb,boolean)', 'EXECUTE')
        OR NOT has_function_privilege('service_role', 'public.publish_archive_batch(uuid,text,text,jsonb,boolean)', 'EXECUTE')
    THEN
        RAISE EXCEPTION 'Archive publication must be restricted to the service role';
    END IF;
END
$$;

COMMIT;
