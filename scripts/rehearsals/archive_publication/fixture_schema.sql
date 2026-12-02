CREATE ROLE anon;
CREATE ROLE authenticated;
CREATE ROLE service_role BYPASSRLS;
CREATE TABLE public.communities (id uuid PRIMARY KEY, slug text NOT NULL UNIQUE, is_public bool, config jsonb, created_at timestamptz DEFAULT now());
CREATE TABLE public.photos (
  photo_id text PRIMARY KEY, path text NOT NULL, source text, collection text, source_url text, upload_date timestamptz,
  width int, height int, face_count int, uploaded_by text, job_id text,
  created_at timestamptz DEFAULT now(), updated_at timestamptz DEFAULT now()
);
CREATE TABLE public.photo_faces (
  face_id text PRIMARY KEY, photo_id text NOT NULL REFERENCES public.photos(photo_id),
  bbox jsonb, det_score double precision, quality double precision
);
CREATE TABLE public.photo_communities (
  photo_id text NOT NULL, community_id uuid NOT NULL REFERENCES public.communities(id), PRIMARY KEY(photo_id, community_id)
);
CREATE TABLE public.date_labels (
  photo_id text UNIQUE, estimated_decade int, best_year_estimate int, data jsonb,
  year_range_start int, year_range_end int, confidence text
);
CREATE TABLE public.audit_log (id bigint PRIMARY KEY);
CREATE TABLE public.annotations (annotation_id text PRIMARY KEY, data jsonb);
CREATE TABLE public.face_gemini_alignments (photo_id text PRIMARY KEY, alignment_data jsonb);
CREATE TABLE public.ml_proposals (
  source_identity_id text, target_identity_id text, score double precision, tier text, status text, run_id text
);
CREATE TABLE public.pending_uploads (
  id bigserial PRIMARY KEY, job_id text NOT NULL, filename text NOT NULL,
  status text DEFAULT 'pending', uploaded_by text, source text, collection text,
  processing_result jsonb, processed_at timestamptz
);
ALTER TABLE public.pending_uploads ENABLE ROW LEVEL SECURITY;
CREATE POLICY anon_read_all ON public.pending_uploads FOR SELECT TO public USING (true);
GRANT SELECT ON public.pending_uploads TO PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA public TO service_role;
INSERT INTO public.communities (id, slug, is_public, config) VALUES
  ('6cf0f714-7dc1-41af-9b14-7e453ab66a39', 'fixture', true, '{}'),
  ('20000000-0000-0000-0000-000000000002', 'private-fixture', true, '{"privacy":"private"}');
INSERT INTO public.photos(photo_id,path,source,collection,width,height,face_count)
  VALUES ('existing-photo','raw_photos/existing.jpg','Owner confirmed fixture','Public fixture collection',32,24,1);
INSERT INTO public.photo_faces VALUES ('inbox_aaaaaaaaaaaa','existing-photo','[1,1,15,12]',0.9,0.9);
INSERT INTO public.photo_communities VALUES ('existing-photo','6cf0f714-7dc1-41af-9b14-7e453ab66a39');
