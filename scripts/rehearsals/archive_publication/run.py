"""Rehearse one synthetic archive publication from intake through receipt."""

import argparse
import base64
import json
import os
import re
import secrets
import select
import shutil
import socket
import subprocess
import sys
import threading
import time
from contextlib import ExitStack, closing
from functools import partial
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from importlib.metadata import PackageNotFoundError, version
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlsplit

import numpy as np
import psycopg2
import uvicorn
from botocore.exceptions import ClientError
from itsdangerous import TimestampSigner
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright
from psycopg2.extras import Json, RealDictCursor
from psycopg2.sql import SQL, Identifier

from scripts import inspect_staged_backlog
from scripts.publish_archive_batch import R2PublicationStore, SupabasePublicationCatalog, build_publication, publish
from app.upload_staging import stage_manifest_digest

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[2]
ADMIN = 'fixture-admin@example.test'
SECRET = secrets.token_urlsafe(32)
SYNC_TOKEN = secrets.token_urlsafe(32)
COMMUNITY = '6cf0f714-7dc1-41af-9b14-7e453ab66a39'
TABLES = {'photos', 'photo_faces', 'photo_communities', 'communities', 'pending_uploads'}
MIGRATIONS = (
    '20261130064500_publish_archive_batch.sql',
    '20261130070000_restrict_audit_and_preserve_archive_date_reviews.sql',
    '20261130060038_restrict_pending_upload_receipt_reads.sql',
)


def local_network(event, arguments):
    """Block Python TCP listeners, connections and name lookups beyond this fixture."""
    if event in {'socket.connect', 'socket.bind', 'socket.sendto'}:
        address = arguments[1]
        if isinstance(address, tuple) and address[0] != '127.0.0.1':
            raise PermissionError('The rehearsal only permits IPv4 loopback sockets.')
    elif event in {'socket.getaddrinfo', 'socket.gethostbyname', 'socket.gethostbyaddr'} and arguments[0] not in {None, '127.0.0.1'}:
        raise PermissionError('The rehearsal does not resolve external hostnames.')


def isolated_context(browser, *origins, **options):
    context = browser.new_context(**options, service_workers='block')
    allowed = {f'{url.scheme}://{url.netloc}' for url in map(urlsplit, origins)}

    def route_request(route):
        url = urlsplit(route.request.url)
        if f'{url.scheme}://{url.netloc}' in allowed:
            route.continue_()
        else:
            route.abort()

    context.route('**/*', route_request)
    return context


def query(port, statement, values=(), *, service=True):
    with closing(psycopg2.connect(
        host='127.0.0.1', port=port, dbname='postgres', user='postgres', sslmode='disable', connect_timeout=4,
    )) as db:
        with db, db.cursor(cursor_factory=RealDictCursor) as cursor:
            if service:
                cursor.execute('SET LOCAL ROLE service_role')
            cursor.execute(statement, values)
            return [dict(row) for row in cursor.fetchall()]


class CatalogApi:
    """Translate the app's provider API shape to real local SQL with service grants."""

    def __init__(self, port):
        self.port = port

    def rpc(self, name, values=None):
        if name == 'read_archive_date_reviews':
            def read():
                return SimpleNamespace(data=query(self.port, 'SELECT * FROM public.read_archive_date_reviews()'))
            return SimpleNamespace(range=lambda *_: SimpleNamespace(execute=read))
        assert name == 'publish_archive_batch', name
        arguments = [values[name] for name in ('p_community_id', 'p_community_slug', 'p_job_id', 'p_photos', 'p_verify_only')]
        arguments[3] = Json(arguments[3])

        def execute():
            rows = query(self.port, 'SELECT public.publish_archive_batch(%s,%s,%s,%s,%s) AS affected', arguments)
            return SimpleNamespace(data=rows[0]['affected'])

        return SimpleNamespace(execute=execute)

    def table(self, name):
        return Table(self.port, name)


class Table:
    def __init__(self, port, name):
        self.port, self.name = port, name
        self.columns, self.filters = ['*'], []
        self.page = self.sort = self.change = None

    def select(self, columns):
        self.columns = [col.strip() for col in columns.split(',')]
        return self

    def eq(self, column, value):
        self.filters.append((column, '=', value))
        return self

    def lt(self, column, value):
        self.filters.append((column, '<', value))
        return self

    def order(self, column):
        self.sort = column
        return self

    def limit(self, count):
        self.page = (count, 0)
        return self

    def range(self, start, end):
        self.page = (end - start + 1, start)
        return self

    def upsert(self, row, *, on_conflict, ignore_duplicates):
        assert self.name == 'pending_uploads' and on_conflict == 'id' and ignore_duplicates
        self.change = ('create', row)
        return self

    def update(self, row):
        assert self.name == 'pending_uploads'
        self.change = ('update', row)
        return self

    def execute(self):
        if self.name not in TABLES:
            return SimpleNamespace(data=[])
        table = Identifier(self.name)
        values = []
        if self.change:
            mode, row = self.change
            keys = list(map(Identifier, row))
            values.extend(Json(v) if k == 'processing_result' else v for k, v in row.items())
            if mode == 'create':
                statement = SQL('INSERT INTO public.{} ({}) VALUES ({}) ON CONFLICT (id) DO NOTHING').format(
                    table, SQL(',').join(keys), SQL(',').join([SQL('%s')] * len(row)),
                )
            else:
                statement = SQL('UPDATE public.{} SET {}').format(
                    table, SQL(',').join(SQL('{} = %s').format(key) for key in keys),
                )
        else:
            columns = [SQL('*') if col == '*' else Identifier(col) for col in self.columns]
            statement = SQL('SELECT {} FROM public.{}').format(SQL(',').join(columns), table)
        if self.filters:
            statement += SQL(' WHERE ') + SQL(' AND ').join(
                SQL('{} {} %s').format(Identifier(col), SQL(op)) for col, op, _ in self.filters
            )
            values.extend(value for _, _, value in self.filters)
        if self.sort:
            statement += SQL(' ORDER BY {}').format(Identifier(self.sort))
        if self.page:
            statement += SQL(' LIMIT %s OFFSET %s')
            values.extend(self.page)
        if self.change:
            statement += SQL(' RETURNING id')
        return SimpleNamespace(data=query(self.port, statement, values))


class LocalObjectStore:
    def __init__(self, root):
        self.root = root

    def put_object(self, *, Bucket, Key, Body, ContentType, IfNoneMatch):
        assert Bucket == 'rehearsal' and IfNoneMatch == '*' and ContentType == 'image/jpeg'
        file = self.root / Key
        file.parent.mkdir(exist_ok=True, parents=True)
        try:
            with file.open('xb') as target:
                target.write(Body)
        except FileExistsError:
            raise ClientError({'ResponseMetadata': {'HTTPStatusCode': 412}}, 'PutObject')

    def get_object(self, *, Bucket, Key):
        assert Bucket == 'rehearsal'
        return {'Body': (self.root / Key).open('rb'), 'ContentType': 'image/jpeg'}


def png():
    stream = BytesIO()
    with Image.new('RGB', (120, 90), '#7d94a5') as image:
        pen = ImageDraw.Draw(image)
        pen.ellipse((24, 10, 96, 78), fill='#e0b18b')
        pen.ellipse((41, 30, 48, 37), fill='#3d291b')
        pen.ellipse((67, 30, 74, 37), fill='#3d291b')
        pen.arc((41, 42, 76, 62), 20, 150, fill='#53342b', width=2)
        image.save(stream, 'PNG')
    return stream.getvalue()


def detect_fixture(path, **_):
    with Image.open(path) as image:
        width, height = image.size
    vector = np.zeros(512, dtype=np.float32)
    vector[0] = 1
    return [{'mu': vector, 'sigma_sq': np.ones(512, dtype=np.float32), 'bbox': [24, 10, 97, 79],
             'det_score': 0.99, 'quality': 0.9, 'filename': str(path), 'filepath': str(path)}], width, height


def approve(bundle, workdir, job, web, objects):
    receipt = json.loads((bundle / 'receipt.json').read_text())
    assert len(receipt['input_outcomes']) == 1 and receipt['input_outcomes'][0]['outcome'] == 'prepared'
    original = receipt['input_outcomes'][0]
    row = json.loads((bundle / 'data/photo_index.json').read_text())['photos'][original['photo_id']]
    face_id, = row['face_ids']
    derivatives = workdir / 'derivatives'
    derivatives.mkdir()
    with Image.open(bundle / row['path']) as image:
        image.convert('RGB').save(derivatives / 'approved.jpg', 'JPEG', quality=92)
    shutil.copyfile(bundle / 'crops' / f'{face_id}.jpg', derivatives / 'crop.jpg')

    def pin(file):
        return {'file': file, 'sha256': sha256((derivatives / file).read_bytes()).hexdigest()}

    approval = {
        'schema': 'rhodesli-publication/1', 'job_id': job, 'community_id': COMMUNITY,
        'community_slug': 'fixture', 'approval': {'scope': 'public', 'reviewed_by': 'Synthetic fixture operator',
                                                 'authority_ref': 'synthetic-rehearsal-releasable'},
        'destination': {'r2_endpoint': objects, 'r2_bucket': 'rehearsal', 'supabase_url': web},
        'photos': [{'prepared_photo_id': original['photo_id'], 'prepared_sha256': original['sha256'],
                    'public_source': 'Synthetic approved source', 'public_collection': 'Synthetic approved album',
                    'derivative': pin('approved.jpg'), 'crops': [{'face_id': face_id, 'bbox': [24, 10, 97, 79], **pin('crop.jpg')}]}],
    }
    path = workdir / 'approval.json'
    path.write_text(json.dumps(approval), encoding='utf-8')
    return build_publication(bundle, path)


def wait_server(server):
    for _ in range(200):
        if server.started:
            return
        time.sleep(0.05)
    raise AssertionError('FastHTML fixture server did not start')


def run(port, state, *, native=None):
    stage_parent = state / 'app'
    stage_parent.mkdir()
    os.environ.update(RHODESLI_SKIP_DOTENV='1', NO_ALBUMENTATIONS_UPDATE='1', SESSION_SECRET=SECRET,
                      ADMIN_EMAILS=ADMIN, RHODESLI_ARCHIVE_UPLOADS_PAUSED='false', RHODESLI_PENDING_RECEIPTS_PRIVATE='true',
                      STORAGE_DIR=str(stage_parent), DATA_DIR=str(stage_parent), DATA_SOURCE='postgres',
                      RHODESLI_SYNC_TOKEN=SYNC_TOKEN, RHODESLI_SITE_URL='http://127.0.0.1:9')
    from app import main, supabase_data
    from core import storage
    from core.registry import IdentityRegistry
    from scripts import download_staged
    from scripts.prepare_staged_upload import prepare_batch

    catalog_api = native.catalog if native else CatalogApi(port)
    storage_root = state / 'objects'
    (storage_root / 'raw_photos').mkdir(parents=True)
    with Image.new('RGB', (32, 24), 'green') as image:
        image.save(storage_root / 'raw_photos/existing.jpg', 'JPEG')
    old_hash = sha256((storage_root / 'raw_photos/existing.jpg').read_bytes()).hexdigest()
    old_metadata = query(port, "SELECT * FROM public.photos WHERE photo_id='existing-photo'")
    server_objects = object_thread = None
    if native:
        native.s3.put_object(Bucket='rehearsal', Key='raw_photos/existing.jpg', ContentType='image/jpeg',
                             Body=(storage_root / 'raw_photos/existing.jpg').read_bytes())
        objects = f'{native.s3_url}/rehearsal'
    else:
        server_objects = ThreadingHTTPServer(('127.0.0.1', 0), partial(SimpleHTTPRequestHandler, directory=str(storage_root)))
        object_thread = threading.Thread(target=server_objects.serve_forever, daemon=True)
        objects = f'http://127.0.0.1:{server_objects.server_port}'
    store = R2PublicationStore(native.s3 if native else LocalObjectStore(storage_root), 'rehearsal')
    sock = socket.socket()
    sock.bind(('127.0.0.1', 0))
    base = f'http://127.0.0.1:{sock.getsockname()[1]}'
    server = uvicorn.Server(uvicorn.Config(main.app, lifespan='off', log_level='error', loop='asyncio', proxy_headers=False))
    server_thread = threading.Thread(target=server.run, kwargs={'sockets': [sock]}, daemon=True)
    try:
        with ExitStack() as stack:
            stack.enter_context(patch.object(supabase_data, 'get_supabase_client', return_value=catalog_api))
            stack.enter_context(patch.object(main, 'is_auth_enabled', return_value=True))
            stack.enter_context(patch.object(main, 'load_registry', return_value=IdentityRegistry()))
            stack.enter_context(patch.object(main, 'data_path', stage_parent))
            stack.enter_context(patch.object(main, 'photos_path', storage_root / 'raw_photos'))
            stack.enter_context(patch.object(storage, 'STORAGE_MODE', 'r2'))
            stack.enter_context(patch.object(storage, 'R2_PUBLIC_URL', objects))
            stack.enter_context(patch.object(download_staged, 'SITE_URL', base))
            main._invalidate_all_caches()
            assert query(port, 'SELECT * FROM public.pending_uploads') == []
            if object_thread is not None:
                object_thread.start()
            server_thread.start()
            wait_server(server)
            original = png()
            original_hash = sha256(original).hexdigest()
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(args=[
                    '--disable-background-networking', '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'
                ])
                try:
                    return browser_flow(browser, base, objects, port, state, stage_parent, catalog_api,
                                        store, old_metadata, old_hash, original, original_hash,
                                        prepare_batch, download_staged, native=native)
                finally:
                    browser.close()
    finally:
        server.should_exit = True
        if server_thread.ident is not None:
            server_thread.join(timeout=8)
        if server_objects is not None:
            if object_thread.ident is not None:
                server_objects.shutdown()
                object_thread.join(timeout=5)
            server_objects.server_close()
        sock.close()


def browser_flow(browser, base, objects, port, state, stage_parent, api, store, old_metadata, old_hash,
                 original, original_hash, prepare_batch, download, *, native=None):
    admin = isolated_context(browser, base, objects, viewport={'width': 390, 'height': 900})
    page = admin.new_page()
    upload_url = f'{base}/c/fixture/upload'
    assert page.request.get(upload_url).status == 401
    cookie = TimestampSigner(SECRET).sign(base64.b64encode(json.dumps({'auth': {'id': 'fixture-admin', 'email': ADMIN}}).encode()))
    admin.add_cookies([{'name': 'session_', 'value': cookie.decode(), 'url': base}])
    assert page.goto(upload_url, wait_until='domcontentloaded').status == 200
    page.locator('#upload-file-input').set_input_files({'name': 'synthetic.png', 'mimeType': 'image/png', 'buffer': original})
    page.locator('#upload-collection').fill('Synthetic intake album')
    page.locator('#upload-source').fill('Synthetic intake source')
    with page.expect_response(lambda response: response.url == upload_url and response.request.method == 'POST') as stage_event:
        page.locator('#upload-submit-btn').click()
    staged_response = stage_event.value
    assert staged_response.status == 200, staged_response.text()
    job = re.search(r'Reference: ([0-9a-f]{32}|[0-9a-f]{8})', staged_response.text())[1]
    staged_row, = query(port, 'SELECT id,status,processing_result FROM public.pending_uploads WHERE job_id=%s', (job,))
    assert staged_row['id'] < 0 and staged_row['status'] == 'staged'
    db_intake = staged_row['processing_result']['intake']
    assert db_intake['manifest'][0]['sha256'] == original_hash

    status = page.locator('#upload-status')
    status.get_by_text('1 photo staged').wait_for()
    status.get_by_role('link', name='View in Pending Uploads').click()
    page.wait_for_url('**/admin/pending')
    (stage_parent / 'pending_uploads.json').rename(state / 'synthetic-mirror-before-publication.json')
    page.reload(wait_until='domcontentloaded')
    card = page.locator(f'#pending-card-{job}')
    preview = card.locator("img[src*='staging-preview']").first
    preview.scroll_into_view_if_needed()
    assert preview.evaluate('async img => { await img.decode(); return img.naturalWidth; }') == 120
    assert sha256(page.request.get(base + preview.get_attribute('src')).body()).hexdigest() == original_hash
    staged = stage_parent / 'staging'
    listing = download.fetch_json('/api/sync/staged')
    assert listing['total_files'] == 2
    backup = state / 'backup'
    downloaded = download.download_job(job, backup, listing['files'])
    trusted = inspect_staged_backlog._checksums(inspect_staged_backlog.read_local_copy(staged))
    restored = state / 'restored'
    shutil.copytree(backup, restored)
    restore = inspect_staged_backlog.compare_backup(inspect_staged_backlog.read_local_copy(restored), trusted)
    assert restore['matches_operator_supplied_snapshot'] and len(trusted['files']) == 2
    assert sha256((downloaded / db_intake['files'][0]).read_bytes()).hexdigest() == original_hash

    bundle = state / 'review'
    from app import main, supabase_data
    with patch.object(supabase_data, 'get_supabase_client', wraps=supabase_data.get_supabase_client) as provider_lookup:
        assert prepare_batch(downloaded, bundle, detector=detect_fixture)['status'] == 'success'
        provider_lookup.assert_not_called()
    publication = approve(bundle, state, job, native.catalog_url if native else base,
                          native.s3_url if native else objects)
    assert publication.stage_manifest_sha256 == stage_manifest_digest(db_intake['manifest']) and publication.complete_batch
    catalog = SupabasePublicationCatalog(api)
    native_checks = native.check_conflict(publication, catalog, port) if native else {}
    if native:
        # Simulate a worker stopping after object creation and before the catalog transaction.
        apply_catalog = catalog.apply

        def interrupt_write(publication, *, verify_only, check_only=False):
            if verify_only:
                return apply_catalog(publication, verify_only=verify_only, check_only=check_only)
            raise InterruptedError('synthetic publication interruption')

        with patch.object(catalog, 'apply', side_effect=interrupt_write):
            try:
                publish(publication, store, catalog)
            except InterruptedError:
                pass
            else:
                raise AssertionError('Expected publication to stop before catalog commit.')
        assert all(sha256(store.read(item)).hexdigest() == item.sha256 for item in publication.objects)
        assert query(port, 'SELECT photo_id FROM public.photos WHERE job_id=%s', (job,)) == []
        assert query(port, 'SELECT id,status,processing_result FROM public.pending_uploads WHERE job_id=%s',
                     (job,)) == [staged_row]
        native_checks['interrupted_before_catalog_objects_verified'] = len(publication.objects)
        native_checks['interrupted_job_receipt_unchanged'] = True
    receipt = publish(publication, store, catalog)
    new_id, = receipt['photo_ids']
    assert publish(publication, store, catalog)['objects'] == receipt['objects']
    if native:
        native_checks.update(native.check_permissions_and_retry(publication))
    assert query(port, 'SELECT photo_id FROM public.photo_communities WHERE community_id=%s ORDER BY photo_id', (COMMUNITY,)) == [
        {'photo_id': 'existing-photo'}, {'photo_id': new_id},
    ]
    assert query(port, "SELECT * FROM public.photos WHERE photo_id='existing-photo'") == old_metadata

    main._invalidate_all_caches()
    fresh = isolated_context(browser, base, objects)
    viewer = fresh.new_page()
    view_cases = [(new_id, publication.objects[0].key, 120, publication.objects[0].sha256),
                  ('existing-photo', 'raw_photos/existing.jpg', 32, old_hash)]
    for photo_id, key, width, digest in view_cases:
        assert viewer.goto(f'{base}/c/fixture/photo/{photo_id}', wait_until='domcontentloaded').status == 200
        viewer.reload(wait_until='domcontentloaded')
        image = viewer.locator(f"img[src$='/{key}']").first
        assert image.evaluate('async img => { await img.decode(); return img.naturalWidth; }') == width
        assert sha256(viewer.request.get(f'{objects}/{key}').body()).hexdigest() == digest
    crop = publication.objects[1]
    faces = viewer.request.get(f'{base}/c/fixture/api/photo/{new_id}').json()['faces']
    assert [face['face_id'] for face in faces] == [crop.key.removeprefix('crops/').removesuffix('.jpg')]
    assert sha256(viewer.request.get(f'{objects}/{crop.key}').body()).hexdigest() == crop.sha256
    viewer.goto(f'{objects}/{crop.key}', wait_until='domcontentloaded')
    assert viewer.locator('img').evaluate('async img => { await img.decode(); return img.naturalWidth; }') > 0
    fresh.close()

    card.get_by_label('Publication receipt').set_input_files({'name': 'receipt.json', 'mimeType': 'application/json',
                                                              'buffer': json.dumps(receipt).encode()})
    with page.expect_response(lambda response: response.url.endswith(f'/admin/pending/{job}/mark-processed')) as processed_event:
        card.get_by_role('button', name='Verify and Mark Processed').click()
    processed = processed_event.value
    assert processed.status == 200 and 'Processed' in processed.text(), processed.text()
    result, = query(port, 'SELECT id,status,processing_result FROM public.pending_uploads WHERE job_id=%s', (job,))
    assert result['id'] == staged_row['id'] and result['status'] == 'processed'
    assert result['processing_result']['intake']['publication']['photo_ids'] == receipt['photo_ids']
    assert result['processing_result']['intake']['publication']['stage_manifest_sha256'] == publication.stage_manifest_sha256
    assert inspect_staged_backlog.compare_backup(inspect_staged_backlog.read_local_copy(staged), trusted)['matches_operator_supplied_snapshot']
    admin.close()
    return {
        'schema': 'rhodesli-synthetic-continuity/1', 'synthetic': True, 'provider_network': 'loopback_only',
        'browser': f'Chromium {browser.version}', 'staged_from_browser': 1,
        'pending_database_read_after_mirror_removed': True, 'backup_files_restored_and_verified': len(trusted['files']),
        'offline_prepare_provider_lookups': provider_lookup.call_count, 'published_catalog_photos': 1,
        'published_region_crops': len(faces), 'identical_publication_retry': True,
        'fresh_browser_verified_assets': len(view_cases) + 1, 'preexisting_row_unchanged': True,
        'processed_in_same_database_receipt': True, 'retained_staged_original': True, **native_checks,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path, help='New external directory for synthetic artifacts.')
    parser.add_argument('--node-modules', default=ROOT / 'node_modules', type=Path, help='Already installed dependencies.')
    parser.add_argument('--execute', action='store_true')
    arguments = parser.parse_args()
    if not arguments.execute:
        print('Dry run. Use --execute to start the disposable loopback rehearsal.')
        return

    state = arguments.output.resolve()
    if REPO in (state, *state.parents) or any((path / '.git').exists() for path in state.parents):
        parser.error('Use a new output directory outside all Git checkouts.')
    if state.exists():
        parser.error('Choose a new output directory.')
    for requirement in (ROOT / 'requirements-extra.txt').read_text().splitlines():
        distribution, release = requirement.split('==')
        try:
            installed = version(distribution)
        except PackageNotFoundError:
            installed = None
        if installed != release:
            parser.error(f'Use {requirement}.')
    node = shutil.which('node')
    if not node:
        parser.error('Node must be installed.')
    modules = arguments.node_modules.resolve()
    packages = json.loads((ROOT / 'package.json').read_text())['dependencies']
    for name, release in packages.items():
        package = modules / name / 'package.json'
        if not package.is_file() or json.loads(package.read_text()).get('version') != release:
            parser.error(f'Install {name}@{release} before running the rehearsal.')

    state.mkdir(mode=0o700, parents=True)
    (state / 'tmp').mkdir(mode=0o700)
    fixture = state / 'fixture_db.mjs'
    shutil.copyfile(ROOT / fixture.name, fixture)
    (state / 'node_modules').symlink_to(modules, target_is_directory=True)
    migrations = REPO / 'supabase' / 'migrations'
    args = [node, str(fixture), str(ROOT / 'fixture_schema.sql'), *(str(migrations / name) for name in MIGRATIONS)]
    checkout = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=REPO, text=True).strip()
    tracked_patch = subprocess.check_output(['git', 'diff', '--binary', 'HEAD'], cwd=REPO)
    local_env = {key: os.environ[key] for key in ('HOME', 'PATH', 'PLAYWRIGHT_BROWSERS_PATH') if key in os.environ}
    local_env.update(TMPDIR=str(state / 'tmp'), NO_PROXY='127.0.0.1', PYTHON_DOTENV_DISABLED='1')
    sys.addaudithook(local_network)
    with (state / 'postgres.err').open('w') as log:
        pg = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=log, text=True, env=local_env)
        try:
            if not select.select([pg.stdout], [], [], 30)[0]:
                raise RuntimeError('The disposable database did not start. See postgres.err in the private output.')
            line = pg.stdout.readline().strip()
            local_address = re.fullmatch(r'127\.0\.0\.1:(\d+)', line)
            if not local_address:
                raise RuntimeError('The disposable database did not report an IPv4 loopback listener.')
            with patch.dict(os.environ, local_env, clear=True):
                result = run(int(local_address[1]), state)
            result['checkout_head'] = checkout
            result['tracked_patch_sha256'] = sha256(tracked_patch).hexdigest() if tracked_patch else None
            receipt = state / 'continuity-receipt.json'
            receipt.write_text(json.dumps(result, indent=2) + '\n')
            print(f'PASS {receipt}', flush=True)
        finally:
            pg.terminate()
            try:
                pg.wait(timeout=10)
            except subprocess.TimeoutExpired:
                pg.kill()
                pg.wait(timeout=5)


if __name__ == '__main__':
    main()
