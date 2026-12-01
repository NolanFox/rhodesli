import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { PGlite } from "@electric-sql/pglite";
import { PGLiteSocketServer } from "@electric-sql/pglite-socket";

const pg = await PGlite.create();
await pg.exec(`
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
`);
const migration = await readFile(process.argv[2], "utf8");
await pg.exec(migration);
await pg.exec(migration);
await pg.exec(await readFile(process.argv[3], 'utf8'));
await pg.exec(await readFile(process.argv[4], 'utf8'));
const grants = await pg.query(`SELECT has_table_privilege('anon','public.pending_uploads','SELECT') AS guest,
 has_table_privilege('authenticated','public.pending_uploads','SELECT') AS viewer,
 has_table_privilege('service_role','public.pending_uploads','SELECT') AS service`);
assert.deepEqual(grants.rows[0], {guest:false,viewer:false,service:true});
const roles = await pg.query("SELECT has_function_privilege('anon','public.publish_archive_batch(uuid,text,text,jsonb,boolean)','execute') AS guest, has_function_privilege('authenticated','public.publish_archive_batch(uuid,text,text,jsonb,boolean)','execute') AS viewer, has_function_privilege('service_role','public.publish_archive_batch(uuid,text,text,jsonb,boolean)','execute') AS service");
assert.deepEqual(roles.rows[0], {guest:false,viewer:false,service:true});
// Reload and navigation can overlap reads. PGlite queues their SQL execution.
const server = new PGLiteSocketServer({db:pg,host:'127.0.0.1',port:0,maxConnections:8});
await server.start(); console.log(server.getServerConn());
for (const signal of ["SIGINT","SIGTERM"]) {
  process.on(signal, async () => {
    await server.stop();
    await pg.close();
    process.exit(0);
  });
}
