-- Upload receipts can contain reviewer and original-media provenance.
-- Disable access through the old public-read policy while preserving service access.
BEGIN;
SET LOCAL lock_timeout = '5s';

DROP POLICY IF EXISTS anon_read_all ON public.pending_uploads;
REVOKE SELECT ON TABLE public.pending_uploads FROM PUBLIC, anon, authenticated;
GRANT SELECT ON TABLE public.pending_uploads TO service_role;

DO $$
BEGIN
    IF has_any_column_privilege('anon', 'public.pending_uploads', 'SELECT')
        OR has_any_column_privilege('authenticated', 'public.pending_uploads', 'SELECT')
        OR NOT has_table_privilege('service_role', 'public.pending_uploads', 'SELECT')
    THEN
        RAISE EXCEPTION 'Pending upload receipt privileges did not reach the expected state';
    END IF;
END
$$;

COMMIT;
