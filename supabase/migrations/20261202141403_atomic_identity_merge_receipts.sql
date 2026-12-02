-- Private undo material for newly recorded administrator merges. No identity backfill.
-- PT409 maps a deliberate stale-write conflict to HTTP 409. Native serialization failures
-- retain SQLSTATE 40001 and can follow the database client's normal transaction retry policy.
BEGIN;
SET LOCAL lock_timeout = '5s';

CREATE SCHEMA IF NOT EXISTS rhodesli_private;
REVOKE ALL ON SCHEMA rhodesli_private FROM PUBLIC, anon, authenticated;
GRANT USAGE ON SCHEMA rhodesli_private TO service_role;
CREATE TABLE rhodesli_private.identity_merge_receipts (
    merge_event_id uuid PRIMARY KEY,
    ordinal bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    source_id uuid NOT NULL,
    target_id uuid NOT NULL CHECK (source_id <> target_id),
    source_version integer NOT NULL,
    receipt jsonb,
    merge_digest bytea NOT NULL,
    undo_digest bytea,
    CHECK ((receipt IS NULL) = (undo_digest IS NOT NULL))
);
CREATE INDEX identity_merge_receipts_by_target ON rhodesli_private.identity_merge_receipts (target_id, ordinal DESC);
CREATE INDEX identity_merge_receipts_by_source ON rhodesli_private.identity_merge_receipts (source_id);
ALTER TABLE rhodesli_private.identity_merge_receipts ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON rhodesli_private.identity_merge_receipts FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON SEQUENCE rhodesli_private.identity_merge_receipts_ordinal_seq FROM PUBLIC, anon, authenticated, service_role;
GRANT SELECT, INSERT, UPDATE ON rhodesli_private.identity_merge_receipts TO service_role;
GRANT USAGE ON SEQUENCE rhodesli_private.identity_merge_receipts_ordinal_seq TO service_role;

-- A row can also be written by the ordinary identity upsert. Once it has participated
-- in a recorded merge, a new business revision must identify the version actually read.
CREATE FUNCTION rhodesli_private.guard_merge_participant_version() RETURNS trigger
LANGUAGE plpgsql SECURITY INVOKER SET search_path = '' AS $$
DECLARE
    bases jsonb;
BEGIN
    IF ROW(NEW.name, NEW.state, NEW.anchor_ids, NEW.candidate_ids, NEW.negative_ids, NEW.merged_into, NEW.version_id)
       IS NOT DISTINCT FROM
       ROW(OLD.name, OLD.state, OLD.anchor_ids, OLD.candidate_ids, OLD.negative_ids, OLD.merged_into, OLD.version_id)
    THEN
        RETURN NEW;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM rhodesli_private.identity_merge_receipts r
                   WHERE r.source_id = OLD.identity_id OR r.target_id = OLD.identity_id) THEN
        RETURN NEW;
    END IF;
    BEGIN
        bases := COALESCE(NULLIF(current_setting('rhodesli.merge_base_versions',true),'')::jsonb,
            (NULLIF(current_setting('request.headers',true),'')::jsonb->>'x-rhodesli-expected-versions')::jsonb);
    EXCEPTION WHEN invalid_text_representation THEN
        RAISE EXCEPTION 'Invalid identity write precondition' USING ERRCODE = 'PT409';
    END;
    IF (bases->(OLD.identity_id::text)) IS DISTINCT FROM to_jsonb(OLD.version_id)
        OR NEW.version_id IS NULL OR OLD.version_id IS NULL OR NEW.version_id <= OLD.version_id
    THEN
        RAISE EXCEPTION 'Identity changed since it was loaded' USING ERRCODE = 'PT409';
    END IF;
    RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION rhodesli_private.guard_merge_participant_version() FROM PUBLIC, anon, authenticated;
CREATE TRIGGER guard_merge_participant_version BEFORE UPDATE ON public.identities
FOR EACH ROW EXECUTE FUNCTION rhodesli_private.guard_merge_participant_version();

CREATE FUNCTION public.active_identity_merge_receipts(p_target_id uuid) RETURNS jsonb
LANGUAGE sql STABLE SECURITY INVOKER SET search_path = '' AS $$
    SELECT COALESCE(jsonb_agg(r.receipt ORDER BY r.ordinal), '[]'::jsonb)
    FROM rhodesli_private.identity_merge_receipts r
    WHERE r.target_id = p_target_id AND r.receipt IS NOT NULL
$$;

CREATE FUNCTION public.apply_identity_merge(
    p_action text, p_event_id uuid, p_source_id uuid, p_target_id uuid,
    p_before jsonb, p_after jsonb, p_receipt jsonb, p_history_event jsonb
) RETURNS jsonb LANGUAGE plpgsql SECURITY INVOKER SET search_path = '' AS $$
DECLARE
    live public.identities%ROWTYPE;
    recorded rhodesli_private.identity_merge_receipts%ROWTYPE;
    side text;
    field text;
    live_field jsonb;
    normalized_field jsonb;
    live_projection jsonb;
    target_storage jsonb := '{}';
    expected jsonb;
    proposed jsonb;
    current_rows jsonb := '{}';
    before_rows jsonb := '{}';
    after_rows jsonb := '{}';
    fields text[] := ARRAY['name','state','anchor_ids','candidate_ids','negative_ids','version_id','merged_into'];
    request_digest bytea;
    source_event jsonb;
    previous_bases text;
    latest_id uuid;
    retained_candidates jsonb;
    promotion_count integer;
    merged_at_version integer;
    observed_versions integer;
    observed_ids jsonb;
    unprotected_merge boolean;
    touched integer;
    is_merge boolean := p_action = 'merge';
    result jsonb := jsonb_build_object('merge_event_id', p_event_id);
BEGIN
    IF p_action IS NULL OR p_action NOT IN ('merge','undo') OR p_event_id IS NULL
        OR p_source_id IS NULL OR p_target_id IS NULL OR p_source_id = p_target_id
        OR p_receipt->>'merge_event_id' IS DISTINCT FROM p_event_id::text
        OR p_receipt->>'source_id' IS DISTINCT FROM p_source_id::text
        OR jsonb_typeof(p_receipt->'promoted_candidates') IS DISTINCT FROM 'array'
        OR jsonb_typeof(p_history_event->'face_ids') IS DISTINCT FROM 'array'
        OR (p_history_event->>'event_id')::uuid IS NULL
        OR (p_history_event->>'timestamp')::timestamptz IS NULL
        OR NULLIF(btrim(p_history_event->>'user_source'), '') IS NULL
        OR p_history_event->>'identity_id' IS DISTINCT FROM p_target_id::text
        OR p_history_event#>>'{metadata,merge_event_id}' IS DISTINCT FROM p_event_id::text
        OR p_history_event->>'action' IS DISTINCT FROM (CASE WHEN is_merge THEN 'merge' ELSE 'undo_merge' END)
        OR p_history_event->'metadata'->>(CASE WHEN is_merge THEN 'source_identity_id' ELSE 'restored_source_id' END)
            IS DISTINCT FROM p_source_id::text
    THEN
        RAISE EXCEPTION 'Invalid identity merge event or pair' USING ERRCODE = '22023';
    END IF;

    -- Every writer using this RPC acquires the same two existing row locks in UUID order.
    -- Compare complete face entries and their order, including legacy strings and provenance objects.
    FOR live IN SELECT i.* FROM public.identities i
                WHERE i.identity_id IN (p_source_id,p_target_id) ORDER BY i.identity_id FOR UPDATE
    LOOP
        side := CASE WHEN live.identity_id = p_source_id THEN 'source' ELSE 'target' END;
        expected := p_before->side;
        proposed := p_after->side;
        IF (expected ?& fields AND proposed ?& fields) IS DISTINCT FROM true
            OR jsonb_typeof(proposed->'name') IS DISTINCT FROM 'string'
            OR jsonb_typeof(proposed->'state') IS DISTINCT FROM 'string'
            OR jsonb_typeof(proposed->'anchor_ids') IS DISTINCT FROM 'array'
            OR jsonb_typeof(proposed->'candidate_ids') IS DISTINCT FROM 'array'
            OR jsonb_typeof(proposed->'negative_ids') IS DISTINCT FROM 'array'
            OR jsonb_typeof(proposed->'version_id') IS DISTINCT FROM 'number'
            OR jsonb_typeof(expected->'version_id') IS DISTINCT FROM 'number'
            OR (proposed->>'version_id')::integer <> (expected->>'version_id')::integer + 1
            OR (proposed->>'updated_at')::timestamptz IS NULL
            OR (expected - fields - 'updated_at') <> '{}'::jsonb
            OR (proposed - fields - 'updated_at') <> '{}'::jsonb
        THEN
            RAISE EXCEPTION 'Invalid identity merge snapshot' USING ERRCODE = '22023';
        END IF;
        before_rows := before_rows || jsonb_build_object(side, expected - 'updated_at');
        after_rows := after_rows || jsonb_build_object(side, proposed - 'updated_at');
        live_projection := jsonb_build_object('name',live.name,'state',live.state,
            'version_id',live.version_id,'merged_into',live.merged_into);
        FOREACH field IN ARRAY ARRAY['anchor_ids','candidate_ids','negative_ids'] LOOP
            live_field := to_jsonb(live)->field;
            -- Old shadow writes stored some arrays as JSON text. Compare their entries and
            -- retain their storage representation. Invalid non-array content must stay intact.
            normalized_field := CASE jsonb_typeof(live_field)
                WHEN 'string' THEN (live_field #>> '{}')::jsonb WHEN 'null' THEN '[]'::jsonb ELSE live_field END;
            IF jsonb_typeof(normalized_field) IS DISTINCT FROM 'array' THEN
                RAISE EXCEPTION 'Invalid stored face list' USING ERRCODE = '22023';
            END IF;
            live_projection := live_projection || jsonb_build_object(field,normalized_field);
            IF side = 'target' THEN
                target_storage := target_storage || jsonb_build_object(field,CASE
                    WHEN normalized_field = proposed->field THEN live_field
                    WHEN jsonb_typeof(live_field) = 'string' THEN to_jsonb((proposed->field)::text)
                    ELSE proposed->field END);
            END IF;
        END LOOP;
        current_rows := current_rows || jsonb_build_object(side,live_projection);
    END LOOP;
    IF NOT current_rows ?& ARRAY['source','target'] THEN
        RAISE EXCEPTION 'Identity merge pair no longer exists' USING ERRCODE = 'PT409';
    END IF;

    IF before_rows#>>'{target,merged_into}' IS NOT NULL OR after_rows#>>'{target,merged_into}' IS NOT NULL
        OR before_rows#>>'{source,merged_into}' IS DISTINCT FROM (CASE WHEN NOT is_merge THEN p_target_id::text END)
        OR after_rows#>>'{source,merged_into}' IS DISTINCT FROM (CASE WHEN is_merge THEN p_target_id::text END)
        OR ((before_rows->'source') - ARRAY['version_id','merged_into'])
           IS DISTINCT FROM ((after_rows->'source') - ARRAY['version_id','merged_into'])
        OR p_history_event->'previous_version_id' IS DISTINCT FROM before_rows#>'{target,version_id}'
    THEN
        RAISE EXCEPTION 'Identity merge direction or history version mismatch' USING ERRCODE = '22023';
    END IF;

    -- A survivor can later be absorbed and restored. Record both identities' version
    -- histories so that an earlier receipt can account for those two revisions on reload.
    source_event := jsonb_build_object(
        'event_id',md5('rhodesli.merge.source:' || p_action || ':' || p_event_id::text)::uuid,
        'action',CASE WHEN is_merge THEN 'merge_source' ELSE 'undo_merge_source' END,
        'identity_id',p_source_id,'previous_version_id',before_rows#>'{source,version_id}',
        'timestamp',p_history_event->'timestamp','user_source',p_history_event->'user_source',
        'face_ids','[]'::jsonb,'confidence_weight',p_history_event->'confidence_weight',
        'metadata',jsonb_build_object('merge_event_id',p_event_id,'target_identity_id',p_target_id));
    IF source_event->>'event_id' = p_history_event->>'event_id' THEN
        RAISE EXCEPTION 'Conflicting source and target event identifiers' USING ERRCODE = '22023';
    END IF;
    result := result || jsonb_build_object('source_history_event',source_event);
    request_digest := sha256(convert_to(jsonb_build_array(
        p_action,p_event_id,p_source_id,p_target_id,p_before,p_after,p_receipt,p_history_event
    )::text,'UTF8'));
    SELECT r.* INTO recorded FROM rhodesli_private.identity_merge_receipts r WHERE r.merge_event_id = p_event_id;
    IF FOUND THEN
        IF recorded.source_id <> p_source_id OR recorded.target_id <> p_target_id THEN
            RAISE EXCEPTION 'Identity merge receipt belongs to another pair' USING ERRCODE = 'PT409';
        END IF;
        IF is_merge OR recorded.undo_digest IS NOT NULL THEN
            IF (CASE WHEN is_merge AND recorded.receipt IS NOT NULL THEN recorded.merge_digest
                     WHEN NOT is_merge THEN recorded.undo_digest END) = request_digest
                AND current_rows = after_rows
            THEN
                RETURN result || '{"status":"already_applied"}'::jsonb;
            END IF;
            RAISE EXCEPTION 'Identity merge event already used or superseded' USING ERRCODE = 'PT409';
        END IF;
    ELSIF NOT is_merge THEN
        RAISE EXCEPTION 'Identity merge receipt is missing' USING ERRCODE = 'PT409';
    END IF;
    IF current_rows <> before_rows THEN
        RAISE EXCEPTION 'Identity merge snapshots are stale' USING ERRCODE = 'PT409';
    END IF;

    IF is_merge THEN
        IF p_receipt->>'merged_by' IS DISTINCT FROM p_history_event->>'user_source'
            OR p_receipt#>'{source_snapshot,name}' IS DISTINCT FROM before_rows#>'{source,name}'
            OR p_receipt#>'{source_snapshot,state}' IS DISTINCT FROM before_rows#>'{source,state}'
            OR p_receipt#>'{source_snapshot,anchor_ids}' IS DISTINCT FROM before_rows#>'{source,anchor_ids}'
            OR p_receipt#>'{source_snapshot,candidate_ids}' IS DISTINCT FROM before_rows#>'{source,candidate_ids}'
            OR p_receipt#>'{source_snapshot,negative_ids}' IS DISTINCT FROM before_rows#>'{source,negative_ids}'
            OR p_receipt#>'{target_snapshot_before,name}' IS DISTINCT FROM before_rows#>'{target,name}'
            OR p_receipt#>'{target_snapshot_before,state}' IS DISTINCT FROM before_rows#>'{target,state}'
            OR p_receipt#>'{target_snapshot_after,name}' IS DISTINCT FROM after_rows#>'{target,name}'
            OR p_receipt#>'{target_snapshot_after,state}' IS DISTINCT FROM after_rows#>'{target,state}'
            OR p_receipt#>'{target_snapshot_after,version_id}' IS DISTINCT FROM after_rows#>'{target,version_id}'
            OR jsonb_typeof(p_receipt#>'{faces_added,anchors}') IS DISTINCT FROM 'array'
            OR jsonb_typeof(p_receipt#>'{faces_added,candidates}') IS DISTINCT FROM 'array'
            OR jsonb_typeof(p_receipt#>'{faces_added,negatives}') IS DISTINCT FROM 'array'
        THEN
            RAISE EXCEPTION 'Invalid identity merge receipt snapshots' USING ERRCODE = '22023';
        END IF;
        -- A receipt must describe the same ordered additions and candidate promotions as
        -- the write. Otherwise a swapped or truncated delta could commit an irreversible merge.
        SELECT count(DISTINCT (p->>'index')::integer) INTO promotion_count
        FROM jsonb_array_elements(p_receipt->'promoted_candidates') p
        WHERE jsonb_typeof(p->'index') = 'number' AND (p->>'index')::integer >= 0
          AND (before_rows#>'{target,candidate_ids}')->((p->>'index')::integer) = p->'entry';
        SELECT COALESCE(jsonb_agg(c.entry ORDER BY c.position),'[]'::jsonb) INTO retained_candidates
        FROM jsonb_array_elements(before_rows#>'{target,candidate_ids}') WITH ORDINALITY c(entry,position)
        WHERE NOT EXISTS (SELECT 1 FROM jsonb_array_elements(p_receipt->'promoted_candidates') p
                          WHERE (p->>'index')::integer = c.position - 1);
        IF promotion_count <> jsonb_array_length(p_receipt->'promoted_candidates')
            OR (before_rows#>'{target,anchor_ids}') || (p_receipt#>'{faces_added,anchors}') <> after_rows#>'{target,anchor_ids}'
            OR (before_rows#>'{target,negative_ids}') || (p_receipt#>'{faces_added,negatives}') <> after_rows#>'{target,negative_ids}'
            OR retained_candidates || (p_receipt#>'{faces_added,candidates}') <> after_rows#>'{target,candidate_ids}'
        THEN
            RAISE EXCEPTION 'Identity merge face deltas disagree with the target' USING ERRCODE = '22023';
        END IF;
    ELSE
        SELECT r.merge_event_id INTO latest_id FROM rhodesli_private.identity_merge_receipts r
        WHERE r.target_id = p_target_id AND r.receipt IS NOT NULL ORDER BY r.ordinal DESC LIMIT 1;
        IF latest_id IS DISTINCT FROM p_event_id OR recorded.receipt IS DISTINCT FROM p_receipt
            OR recorded.source_version <> (before_rows#>>'{source,version_id}')::integer
            OR NOT (recorded.receipt->'source_snapshot') @> ((before_rows->'source') - ARRAY['version_id','merged_into'])
            OR EXISTS (SELECT 1 FROM unnest(ARRAY['anchor_ids','candidate_ids','negative_ids']) AS k(field)
                WHERE recorded.receipt->'source_snapshot'->k.field IS DISTINCT FROM before_rows->'source'->k.field)
        THEN
            RAISE EXCEPTION 'Identity merge is no longer reversible from this receipt' USING ERRCODE = 'PT409';
        END IF;
        merged_at_version := (recorded.receipt#>>'{target_snapshot_after,version_id}')::integer;
        -- Every intervening target revision must have one recoverable identity history event.
        -- A stale shadow writer can otherwise hide later face reviews from the core undo logic.
        IF (before_rows#>>'{target,version_id}')::integer > merged_at_version THEN
            SELECT count(DISTINCT (e.data->>'previous_version_id')::integer),
                jsonb_agg(e.data->>'event_id' ORDER BY e.data->>'event_id'),
                bool_or(e.action IN ('merge','undo_merge','merge_source','undo_merge_source') AND NOT EXISTS (
                    SELECT 1 FROM rhodesli_private.identity_merge_receipts later
                    WHERE later.merge_event_id = (e.data#>>'{metadata,merge_event_id}')::uuid
                      AND later.undo_digest IS NOT NULL AND (
                        (e.action IN ('merge','undo_merge') AND later.target_id = p_target_id) OR
                        (e.action IN ('merge_source','undo_merge_source') AND later.source_id = p_target_id)
                      )
                ))
            INTO observed_versions, observed_ids, unprotected_merge
            FROM public.audit_log e WHERE e.target_id = p_target_id::text AND e.target_type = 'identity_event'
                AND e.data->>'identity_id' = e.target_id AND e.data->>'action' = e.action
                AND jsonb_typeof(e.data->'face_ids') = 'array' AND jsonb_typeof(e.data->'metadata') = 'object'
                AND e.data->>'event_id' IS NOT NULL AND e.data->>'timestamp' IS NOT NULL
                AND (e.data->>'previous_version_id')::integer >= merged_at_version
                AND (e.data->>'previous_version_id')::integer < (before_rows#>>'{target,version_id}')::integer;
            IF observed_versions <> (before_rows#>>'{target,version_id}')::integer - merged_at_version
                OR observed_ids IS DISTINCT FROM p_before->'review_event_ids' OR unprotected_merge THEN
                RAISE EXCEPTION 'Intervening identity review history is incomplete' USING ERRCODE = 'PT409';
            END IF;
        ELSIF (before_rows#>>'{target,version_id}')::integer < merged_at_version THEN
            RAISE EXCEPTION 'Target revision predates identity merge' USING ERRCODE = 'PT409';
        END IF;
    END IF;

    previous_bases := current_setting('rhodesli.merge_base_versions',true);
    PERFORM set_config('rhodesli.merge_base_versions',jsonb_build_object(
        p_source_id::text,before_rows#>'{source,version_id}',p_target_id::text,before_rows#>'{target,version_id}'
    )::text,true);
    UPDATE public.identities SET merged_into = (after_rows#>>'{source,merged_into}')::uuid,
        version_id = (after_rows#>>'{source,version_id}')::integer, updated_at = (p_after#>>'{source,updated_at}')::timestamptz
    WHERE identity_id = p_source_id;
    IF NOT FOUND THEN RAISE EXCEPTION 'Identity merge source write failed' USING ERRCODE = 'PT409'; END IF;
    proposed := p_after->'target';
    UPDATE public.identities SET name = proposed->>'name', state = proposed->>'state',
        anchor_ids = NULLIF(target_storage->'anchor_ids','null'::jsonb),
        candidate_ids = NULLIF(target_storage->'candidate_ids','null'::jsonb),
        negative_ids = NULLIF(target_storage->'negative_ids','null'::jsonb),
        version_id = (proposed->>'version_id')::integer, updated_at = (proposed->>'updated_at')::timestamptz
    WHERE identity_id = p_target_id;
    IF NOT FOUND THEN RAISE EXCEPTION 'Identity merge target write failed' USING ERRCODE = 'PT409'; END IF;
    PERFORM set_config('rhodesli.merge_base_versions',COALESCE(previous_bases,''),true);

    IF is_merge THEN
        INSERT INTO rhodesli_private.identity_merge_receipts(merge_event_id,source_id,target_id,source_version,receipt,merge_digest)
        VALUES (p_event_id,p_source_id,p_target_id,(after_rows#>>'{source,version_id}')::integer,p_receipt,request_digest);
    ELSE
        -- Clear private snapshots after undo. Retain only the request fingerprints for exact retries.
        UPDATE rhodesli_private.identity_merge_receipts SET receipt = NULL, undo_digest = request_digest
        WHERE merge_event_id = p_event_id AND receipt IS NOT NULL;
    END IF;
    GET DIAGNOSTICS touched = ROW_COUNT;
    IF touched <> 1 THEN RAISE EXCEPTION 'Identity merge receipt write failed' USING ERRCODE = 'PT409'; END IF;
    INSERT INTO public.audit_log(action,target_id,target_type,actor,data)
    VALUES (p_history_event->>'action',p_target_id::text,'identity_event',p_history_event->>'user_source',p_history_event),
           (source_event->>'action',p_source_id::text,'identity_event',source_event->>'user_source',source_event);
    GET DIAGNOSTICS touched = ROW_COUNT;
    IF touched <> 2 THEN RAISE EXCEPTION 'Identity merge audit write failed' USING ERRCODE = 'PT409'; END IF;
    RETURN result || '{"status":"applied"}'::jsonb;
END $$;

REVOKE ALL ON FUNCTION public.apply_identity_merge(text,uuid,uuid,uuid,jsonb,jsonb,jsonb,jsonb),
    public.active_identity_merge_receipts(uuid) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.apply_identity_merge(text,uuid,uuid,uuid,jsonb,jsonb,jsonb,jsonb),
    public.active_identity_merge_receipts(uuid) TO service_role;
COMMIT;
