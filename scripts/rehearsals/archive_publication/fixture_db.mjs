import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { PGlite } from "@electric-sql/pglite";
import { PGLiteSocketServer } from "@electric-sql/pglite-socket";

const pg = await PGlite.create();
await pg.exec(await readFile(process.argv[2], 'utf8'));
const migration = await readFile(process.argv[3], "utf8");
await pg.exec(migration);
await pg.exec(migration);
await pg.exec(await readFile(process.argv[4], 'utf8'));
await pg.exec(await readFile(process.argv[5], 'utf8'));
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
