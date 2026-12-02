"""Run the synthetic archive publication rehearsal on native loopback services."""

import argparse
import json
import os
import secrets
import socket
import subprocess
import sys
import time
from contextlib import ExitStack, closing, contextmanager
from dataclasses import dataclass, replace
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

import boto3
import httpx
import jwt
import psycopg2
from botocore.config import Config
from botocore.exceptions import ClientError, EndpointConnectionError
from postgrest import SyncPostgrestClient
from postgrest.exceptions import APIError
from psycopg2.sql import SQL, Literal
from supabase import Client, ClientOptions, create_client

from scripts.publish_archive_batch import R2PublicationStore, SupabasePublicationCatalog, publish
from scripts.rehearsals.archive_publication import run as continuity

HOST = '127.0.0.1'
CONFLICT_BUCKET = 'rehearsal-conflict'
CLIENT_VERSIONS = {'boto3': '1.42.42', 'postgrest': '2.28.0', 'supabase': '2.28.0', 'PyJWT': '2.11.0'}


def ports(count):
    with ExitStack() as stack:
        listeners = [stack.enter_context(socket.socket()) for _ in range(count)]
        for listener in listeners:
            listener.bind((HOST, 0))
        return [listener.getsockname()[1] for listener in listeners]


@contextmanager
def service(command, state, env, name):
    with (state / f'{name}.log').open('w') as log:
        child = subprocess.Popen(command, env=env, cwd=state, stdout=log, stderr=log)
        try:
            yield child
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=5)


def ready(check, child, exceptions, name):
    deadline = time.monotonic() + 24
    while child.poll() is None and time.monotonic() < deadline:
        try:
            return check()
        except exceptions:
            time.sleep(0.1)
    raise RuntimeError(f'{name} did not become ready. See its log in the private output directory.')


def database_ready(port, password):
    with closing(psycopg2.connect(host=HOST, port=port, dbname='postgres', user='postgres',
                                  password=password, sslmode='disable', connect_timeout=2)):
        pass


def load_fixtures(port, admin_password, api_password):
    with closing(psycopg2.connect(host=HOST, port=port, dbname='postgres', user='postgres',
                                  password=admin_password, sslmode='disable', connect_timeout=2)) as db:
        # Each actual migration owns its transaction. Match their order in the original rehearsal.
        db.autocommit = True
        with db.cursor() as cursor:
            cursor.execute((continuity.ROOT / 'fixture_schema.sql').read_text())
            cursor.execute(SQL('CREATE ROLE authenticator LOGIN NOINHERIT PASSWORD {}').format(Literal(api_password)))
            cursor.execute('GRANT anon, authenticated, service_role TO authenticator')
            for migration in continuity.MIGRATIONS:
                cursor.execute((continuity.REPO / 'supabase' / 'migrations' / migration).read_text())


def denial(call, code):
    try:
        call()
    except APIError as denied:
        assert denied.code == code, denied
    else:
        raise AssertionError(f'Expected the Data API to return PostgreSQL error {code}.')


@dataclass
class Native:
    catalog: Client
    catalog_url: str
    s3: object
    s3_url: str
    restricted: tuple

    def check_conflict(self, publication, catalog, port):
        item = publication.objects[0]
        self.s3.put_object(Bucket=CONFLICT_BUCKET, Key=item.key, Body=b'synthetic conflicting bytes',
                           ContentType='image/jpeg')
        conflict = R2PublicationStore(self.s3, CONFLICT_BUCKET)
        try:
            publish(publication, conflict, catalog)
        except ValueError as failure:
            assert 'Stored bytes differ' in str(failure), failure
        else:
            raise AssertionError('Publication unexpectedly accepted different bytes at an existing key.')
        assert conflict.read(item) == b'synthetic conflicting bytes'
        assert continuity.query(port, 'SELECT photo_id FROM public.photos WHERE job_id=%s', (publication.job_id,)) == []
        return {'conflicting_object_kept_original_bytes': True, 'object_conflict_left_catalog_empty': True}

    def check_permissions_and_retry(self, publication):
        item = publication.objects[0]
        try:
            self.s3.put_object(Bucket='rehearsal', Key=item.key, Body=item.content,
                               ContentType='image/jpeg', IfNoneMatch='*')
        except ClientError as failure:
            conditional_status = failure.response['ResponseMetadata']['HTTPStatusCode']
            assert conditional_status == 412
        else:
            raise AssertionError('S3 did not reject a second conditional create.')
        for reader in self.restricted:
            catalog = SupabasePublicationCatalog(reader)
            denial(lambda: catalog.apply(publication, verify_only=True), '42501')
            denial(lambda: reader.table('pending_uploads').select('processing_result').execute(), '42501')
        catalog = SupabasePublicationCatalog(self.catalog)
        photo, = publication.photos
        changed = replace(publication, photos=({**photo, 'source': 'Conflicting synthetic approval'},))
        denial(lambda: catalog.apply(changed, verify_only=False), 'P0001')
        catalog.apply(publication, verify_only=True)
        return {
            'conditional_s3_repeated_put_status': conditional_status,
            'denied_postgrest_roles': ['anon', 'authenticated'],
            'denied_catalog_rpc_and_pending_receipt_reads': True,
            'conflicting_catalog_rpc_preserved_original_row': True,
        }


def weed_command(binary, state):
    master, volume, filer, s3, master_rpc, volume_rpc, filer_rpc, s3_rpc = ports(8)
    command = [
        str(binary), 'server', f'-dir={state}', '-filer', '-s3', f'-ip={HOST}', f'-ip.bind={HOST}',
        '-master.telemetry=false', '-s3.iam=false', '-s3.port.iceberg=0', '-s3.port.lance=0',
        '-volume.minFreeSpace=100MiB', '-master.volumeSizeLimitMB=32', '-volume.max=9',
        '-volume.preStopSeconds=0', f'-grpc.localSocketDir={state}', f'-s3.config={state / "identity.json"}',
    ]
    for name, http, grpc in [('master', master, master_rpc), ('volume', volume, volume_rpc),
                             ('filer', filer, filer_rpc), ('s3', s3, s3_rpc)]:
        command.extend([f'-{name}.port={http}', f'-{name}.port.grpc={grpc}'])
    return command, f'http://{HOST}:{s3}'


def exercise(arguments, state, env):
    pg = arguments.postgres_directory.resolve()
    rest = arguments.postgrest.resolve()
    weed = arguments.seaweed.resolve()
    service_env = {**env, 'HOME': str(state)}
    db_port, rest_port = ports(2)
    admin_password, api_password, secret_key, access_key, s3_secret = (secrets.token_hex(24) for _ in range(5))
    passfile = state / 'init-password'
    passfile.touch(mode=0o600)
    passfile.write_text(admin_password + '\n')
    db = state / 'postgres'
    with (state / 'initdb.log').open('w') as log:
        try:
            subprocess.run([str(pg / 'bin/initdb'), '-D', str(db), '-U', 'postgres', '--locale=C',
                            '-E', 'UTF8', '--auth=scram-sha-256', f'--pwfile={passfile}'], cwd=state,
                           env=service_env, check=True, timeout=45, stdout=log, stderr=log)
        finally:
            passfile.unlink()

    object_state = state / 's3'
    object_state.mkdir(mode=0o700)
    identity = object_state / 'identity.json'
    identity.touch(mode=0o600)
    identity.write_text(json.dumps({'identities': [
        {'name': 'fixture', 'credentials': [{'accessKey': access_key, 'secretKey': s3_secret}], 'actions': ['Admin']},
        {'name': 'anonymous', 'actions': ['Read:rehearsal']},
    ]}))
    weed_args, s3_url = weed_command(weed, object_state)
    catalog_url = f'http://{HOST}:{rest_port}'
    rest_env = dict(service_env, DYLD_LIBRARY_PATH=str(pg / 'lib'),
                    PGRST_DB_URI=f'postgresql://authenticator:{api_password}@{HOST}:{db_port}/postgres',
                    PGRST_DB_SCHEMAS='public', PGRST_DB_ANON_ROLE='anon', PGRST_JWT_SECRET=secret_key,
                    PGRST_SERVER_HOST=HOST, PGRST_SERVER_PORT=str(rest_port))
    version_commands = {
        'postgresql': ([str(pg / 'bin/postgres'), '--version'], service_env),
        'postgrest': ([str(rest), '--version'], rest_env),
        'seaweedfs': ([str(weed), 'version'], service_env),
    }
    providers = {
        name: subprocess.check_output(command, env=environment, cwd=state, text=True, timeout=15).strip().splitlines()[-1]
        for name, (command, environment) in version_commands.items()
    }
    with ExitStack() as stack:
        rest_client = stack.enter_context(httpx.Client(trust_env=False, timeout=4))
        postgres = stack.enter_context(service([str(pg / 'bin/postgres'), '-D', str(db), '-h', HOST,
                                                '-p', str(db_port), '-k', ''], state, service_env, 'postgres'))
        ready(lambda: database_ready(db_port, admin_password), postgres, psycopg2.OperationalError, 'PostgreSQL')
        load_fixtures(db_port, admin_password, api_password)
        postgrest = stack.enter_context(service([str(rest)], state, rest_env, 'postgrest'))
        object_server = stack.enter_context(service(weed_args, state, service_env, 'seaweedfs'))

        service_token = jwt.encode({'role': 'service_role'}, secret_key, algorithm='HS256')
        service_headers = {'Authorization': 'Bearer ' + service_token}
        viewer_headers = {'Authorization': 'Bearer ' + jwt.encode({'role': 'authenticated'}, secret_key, algorithm='HS256')}
        def catalog_client(headers=None):
            transport = stack.enter_context(httpx.Client(base_url=catalog_url, trust_env=False, timeout=4))
            return SyncPostgrestClient(catalog_url, headers=headers or {}, http_client=transport)

        options = ClientOptions(auto_refresh_token=False, persist_session=False, headers=service_headers,
                                httpx_client=rest_client)
        api = create_client(catalog_url, service_token, options=options)
        # The hosted gateway adds /rest/v1. The standalone PostgREST binary serves the same API at root.
        api.rest_url = api.supabase_url
        anon, viewer = catalog_client(), catalog_client(viewer_headers)

        def check_api():
            response = rest_client.get(catalog_url + '/pending_uploads', headers=service_headers)
            response.raise_for_status()
            assert response.json() == []
        ready(check_api, postgrest, (httpx.NetworkError, httpx.HTTPStatusError), 'PostgREST')
        with patch.dict(os.environ, {**env, 'PGPASSWORD': admin_password}, clear=True):
            s3 = boto3.client('s3', endpoint_url=s3_url, aws_access_key_id=access_key, aws_secret_access_key=s3_secret,
                              region_name='us-east-1', config=Config(s3={'addressing_style': 'path'},
                                                                     connect_timeout=2, read_timeout=30,
                                                                     retries={'total_max_attempts': 1}))
            stack.callback(s3.close)
            ready(s3.list_buckets, object_server, EndpointConnectionError, 'SeaweedFS')
            for bucket in ('rehearsal', CONFLICT_BUCKET):
                s3.create_bucket(Bucket=bucket)
            native = Native(api, catalog_url, s3, s3_url, (anon, viewer))
            return {**continuity.run(db_port, state, native=native), 'service_binaries': providers}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--postgres-directory', required=True, type=Path, help='Distribution root with bin/ and lib/.')
    parser.add_argument('--postgrest', required=True, type=Path, help='Local PostgREST executable.')
    parser.add_argument('--seaweed', required=True, type=Path, help='Local SeaweedFS weed executable.')
    parser.add_argument('--execute', action='store_true')
    arguments = parser.parse_args()
    if not arguments.execute:
        print('Dry run. Use --execute to start the disposable loopback services.')
        return
    state = arguments.output.resolve()
    if state.exists() or continuity.REPO in (state, *state.parents) or any((p / '.git').exists() for p in state.parents):
        parser.error('Choose a new output directory outside all Git checkouts.')
    requirements = dict(line.split('==', 1) for line in (continuity.ROOT / 'requirements-extra.txt').read_text().splitlines())
    for name, required in {**requirements, **CLIENT_VERSIONS}.items():
        if version(name) != required:
            parser.error(f'Use {name}=={required}.')
    for child in ('bin/postgres', 'bin/initdb'):
        if not (arguments.postgres_directory / child).is_file():
            parser.error('Use a PostgreSQL distribution with bin/postgres and bin/initdb.')
    for child in (arguments.postgrest, arguments.seaweed):
        if not child.is_file():
            parser.error('Use locally installed PostgREST and SeaweedFS executables.')

    state.mkdir(mode=0o700, parents=True)
    (state / 'tmp').mkdir(mode=0o700)
    env = {key: os.environ[key] for key in ('HOME', 'PATH', 'PLAYWRIGHT_BROWSERS_PATH') if key in os.environ}
    env.update(TMPDIR=str(state / 'tmp'), NO_PROXY=HOST, PYTHON_DOTENV_DISABLED='1', AWS_EC2_METADATA_DISABLED='true')
    checkout = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=continuity.REPO, text=True).strip()
    source = [continuity.ROOT / name for name in ('run.py', 'run_native.py', 'fixture_schema.sql')]
    source += [continuity.REPO / 'supabase' / 'migrations' / name for name in continuity.MIGRATIONS]
    sys.addaudithook(continuity.local_network)
    with patch.dict(os.environ, env, clear=True):
        result = exercise(arguments, state, env)
    result.update(checkout_head=checkout, rehearsal_source_sha256=sha256(
        b'\0'.join(path.read_bytes() for path in source)).hexdigest(), real_postgrest_api=True,
                  real_s3_protocol=True, python_clients=CLIENT_VERSIONS)
    receipt = state / 'native-continuity-receipt.json'
    receipt.write_text(json.dumps(result, indent=2) + '\n')
    print(f'PASS {receipt}', flush=True)


if __name__ == '__main__':
    main()
