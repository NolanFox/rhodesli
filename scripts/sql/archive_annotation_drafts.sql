-- Review only. Apply before enabling stash. Retain immutable drafts even after
-- completion. Join to annotations on annotation_id to distinguish pending work.
BEGIN;
CREATE TABLE public.archive_annotation_drafts (
    annotation_id uuid PRIMARY KEY,
    data jsonb NOT NULL CHECK (jsonb_typeof(data) = 'object'
        AND data ? 'annotation_id' AND data->>'annotation_id' = annotation_id::text),
    created_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE public.archive_annotation_drafts ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.archive_annotation_drafts FROM PUBLIC, anon, authenticated, service_role;
GRANT SELECT, INSERT ON public.archive_annotation_drafts TO service_role;

CREATE FUNCTION public.archive_stash_annotation(p_draft jsonb)
RETURNS SETOF public.archive_annotation_drafts
LANGUAGE sql SECURITY INVOKER SET search_path = '' AS $$
    INSERT INTO public.archive_annotation_drafts(annotation_id, data)
    VALUES ((p_draft->>'annotation_id')::uuid, p_draft)
    RETURNING *;
$$;
REVOKE ALL ON FUNCTION public.archive_stash_annotation(jsonb) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.archive_stash_annotation(jsonb) TO service_role;
COMMIT;
