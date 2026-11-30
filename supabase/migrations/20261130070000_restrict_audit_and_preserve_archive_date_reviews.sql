-- Keep accepted dates and their review history independent of model refreshes.
BEGIN;
SET LOCAL lock_timeout = '5s';

DROP POLICY IF EXISTS anon_read_all ON public.audit_log;
REVOKE SELECT ON TABLE public.audit_log FROM PUBLIC, anon, authenticated;
GRANT SELECT ON TABLE public.audit_log TO service_role;

CREATE TABLE IF NOT EXISTS public.archive_date_reviews (
    revision bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    photo_id text NOT NULL REFERENCES public.photos(photo_id),
    reviewed_by text NOT NULL,
    reviewed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    decision text NOT NULL CHECK (decision IN ('adjusted', 'confirmed')),
    previous jsonb NOT NULL,
    effective jsonb NOT NULL
);
CREATE INDEX IF NOT EXISTS archive_date_reviews_latest ON public.archive_date_reviews (photo_id, revision DESC);
ALTER TABLE public.archive_date_reviews ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.archive_date_reviews FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON SEQUENCE public.archive_date_reviews_revision_seq FROM PUBLIC, anon, authenticated, service_role;
GRANT SELECT, INSERT ON TABLE public.archive_date_reviews TO service_role;
GRANT USAGE ON SEQUENCE public.archive_date_reviews_revision_seq TO service_role;

CREATE OR REPLACE FUNCTION public.read_archive_date_reviews()
RETURNS TABLE (photo_id text, effective jsonb)
LANGUAGE sql STABLE SECURITY INVOKER SET search_path = ''
AS $$
    SELECT DISTINCT ON (r.photo_id) r.photo_id, r.effective
    FROM public.archive_date_reviews r ORDER BY r.photo_id, r.revision DESC
$$;

CREATE OR REPLACE FUNCTION public.record_archive_date_review(
    p_photo_id text,
    p_view_id text,
    p_seen jsonb,
    p_year integer,
    p_reviewer text
) RETURNS jsonb
LANGUAGE plpgsql SECURITY INVOKER SET search_path = ''
AS $$
DECLARE
    original_path text;
    view_alias text;
    proposal public.date_labels%ROWTYPE;
    previous_date jsonb;
    current_choice jsonb;
    reviewed_date jsonb;
BEGIN
    IF NULLIF(btrim(p_reviewer), '') IS NULL OR jsonb_typeof(p_seen) IS DISTINCT FROM 'object'
        OR (p_year IS NOT NULL AND p_year NOT BETWEEN 1850 AND 2030)
    THEN
        RAISE EXCEPTION 'Invalid archive date review' USING ERRCODE = '22023';
    END IF;

    SELECT p.path INTO original_path FROM public.photos p WHERE p.photo_id = p_photo_id FOR NO KEY UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Archive photo is missing' USING ERRCODE = '22023';
    END IF;
    view_alias := left(encode(sha256(convert_to(regexp_replace(original_path, '^.*/', ''), 'UTF8')), 'hex'), 16);
    IF p_view_id IS DISTINCT FROM p_photo_id AND p_view_id IS DISTINCT FROM view_alias THEN
        RAISE EXCEPTION 'Date review does not refer to this photo' USING ERRCODE = '22023';
    END IF;

    SELECT r.effective INTO previous_date FROM public.archive_date_reviews r WHERE r.photo_id = p_photo_id
    ORDER BY r.revision DESC LIMIT 1;
    IF previous_date IS NULL THEN
        SELECT d.* INTO proposal FROM public.date_labels d WHERE d.photo_id IN (p_photo_id, view_alias)
        ORDER BY (d.photo_id = p_view_id) DESC, (d.photo_id = p_photo_id) DESC LIMIT 1 FOR SHARE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'Archive date proposal is missing' USING ERRCODE = '40001';
        END IF;
        previous_date := jsonb_build_object(
            'estimated_decade', COALESCE(proposal.data->'estimated_decade', to_jsonb(proposal.estimated_decade)),
            'best_year_estimate', COALESCE(proposal.data->'best_year_estimate', to_jsonb(proposal.best_year_estimate)),
            'probable_range', COALESCE(proposal.data->'probable_range', jsonb_build_array(proposal.year_range_start, proposal.year_range_end)),
            'confidence', COALESCE(proposal.data->'confidence', to_jsonb(proposal.confidence)),
            'source', COALESCE(NULLIF(proposal.data->>'source', ''), 'gemini')
        );
    END IF;

    current_choice := jsonb_build_object(
        'estimated_decade', previous_date->'estimated_decade',
        'best_year_estimate', previous_date->'best_year_estimate',
        'source', previous_date->'source'
    );
    IF p_seen IS DISTINCT FROM current_choice THEN
        RAISE EXCEPTION 'Archive date changed after review opened' USING ERRCODE = '40001';
    END IF;
    IF p_year IS NULL AND previous_date->>'estimated_decade' IS NULL AND previous_date->>'best_year_estimate' IS NULL THEN
        RAISE EXCEPTION 'Archive date proposal has no date to confirm' USING ERRCODE = '22023';
    END IF;
    reviewed_date := previous_date || jsonb_build_object('source', 'human');
    IF p_year IS NOT NULL THEN
        reviewed_date := reviewed_date || jsonb_build_object(
            'estimated_decade', (p_year / 10) * 10, 'best_year_estimate', p_year,
            'probable_range', jsonb_build_array(p_year - 2, p_year + 2), 'confidence', 'high'
        );
    END IF;
    IF reviewed_date IS DISTINCT FROM previous_date OR NOT EXISTS (
        SELECT 1 FROM public.archive_date_reviews r WHERE r.photo_id = p_photo_id
    ) THEN
        INSERT INTO public.archive_date_reviews (photo_id, reviewed_by, decision, previous, effective)
        VALUES (p_photo_id, p_reviewer, CASE WHEN p_year IS NULL THEN 'confirmed' ELSE 'adjusted' END,
                previous_date, reviewed_date);
    END IF;
    RETURN reviewed_date;
END
$$;

REVOKE EXECUTE ON FUNCTION public.read_archive_date_reviews(),
    public.record_archive_date_review(text, text, jsonb, integer, text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.read_archive_date_reviews(),
    public.record_archive_date_review(text, text, jsonb, integer, text) TO service_role;

DO $$
BEGIN
    IF has_any_column_privilege('anon', 'public.audit_log', 'SELECT')
        OR has_any_column_privilege('authenticated', 'public.audit_log', 'SELECT')
        OR NOT has_table_privilege('service_role', 'public.audit_log', 'SELECT')
        OR NOT has_table_privilege('service_role', 'public.audit_log', 'INSERT')
    THEN
        RAISE EXCEPTION 'The audit table must be readable by the service role only';
    END IF;
    IF has_any_column_privilege('anon', 'public.archive_date_reviews', 'SELECT')
        OR has_any_column_privilege('authenticated', 'public.archive_date_reviews', 'SELECT')
        OR has_table_privilege('service_role', 'public.archive_date_reviews', 'UPDATE, DELETE')
    THEN
        RAISE EXCEPTION 'The archive date review ledger must be service-only and append-only';
    END IF;
END
$$;

COMMIT;
