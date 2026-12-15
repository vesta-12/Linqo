"""init_storage_env.py keeps existing credentials and adds only the monitoring ones."""
import importlib.util
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / 'scripts' / 'init_storage_env.py'
WORKER_URI = (
    'mongodb://linqo_worker:wp%2Fw@mongo1:27017,mongo2:27017,mongo3:27017/linqo'
    '?replicaSet=linqo-rs&authSource=linqo&w=majority&serverSelectionTimeoutMS=5000'
)
OLD_TEXT = (
    '# generated earlier\n'
    'MONGO_ROOT_USER=linqo_admin\n'
    'MONGO_WORKER_PASSWORD=wp/w\n'
    f'MONGODB_WORKER_URI={WORKER_URI}\n'
    'MONGODB_DATABASE=linqo'
)


@pytest.fixture
def script(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location('init_storage_env_under_test', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, 'ROOT', tmp_path)
    monkeypatch.chdir(tmp_path)
    return module


def read(path):
    return dict(
        line.split('=', 1)
        for line in path.read_text().splitlines()
        if '=' in line and not line.startswith('#')
    )


def test_appends_only_missing_names_and_keeps_existing_bytes(script, tmp_path, capsys):
    target = tmp_path / '.env.storage'
    target.write_bytes(OLD_TEXT.encode())  # no trailing newline on purpose
    script.main()
    data = target.read_bytes()
    assert data.startswith(OLD_TEXT.encode() + b'\n')
    added = data[len(OLD_TEXT) + 1:].decode().splitlines()
    assert [line.split('=', 1)[0] for line in added] == ['MONGO_MONITOR_PASSWORD', 'MONGODB_MONITOR_URI']
    values = read(target)
    uri = urlsplit(values['MONGODB_MONITOR_URI'])
    assert uri.username == 'linqo_monitor'
    assert unquote(uri.password) == values['MONGO_MONITOR_PASSWORD']
    worker = urlsplit(WORKER_URI)
    assert uri.hostname == worker.hostname
    assert uri.netloc.split('@', 1)[1] == worker.netloc.split('@', 1)[1]
    assert uri.path == worker.path
    assert uri.query == worker.query
    out = capsys.readouterr().out
    assert values['MONGO_MONITOR_PASSWORD'] not in out
    assert 'preserved' in out


def test_second_run_changes_nothing(script, tmp_path, capsys):
    target = tmp_path / '.env.storage'
    target.write_text(OLD_TEXT + '\n')
    script.main()
    first = target.read_bytes()
    capsys.readouterr()
    script.main()
    assert target.read_bytes() == first
    assert capsys.readouterr().out.strip() == 'Existing .env.storage preserved.'


def test_existing_password_is_reused_for_missing_uri(script, tmp_path):
    target = tmp_path / '.env.storage'
    target.write_text(OLD_TEXT + '\nMONGO_MONITOR_PASSWORD=keep me/1\n')
    before = target.read_bytes()
    script.main()
    data = target.read_bytes()
    assert data.startswith(before)
    appended = data[len(before):].decode().splitlines()
    assert len(appended) == 1 and appended[0].startswith('MONGODB_MONITOR_URI=')
    uri = urlsplit(appended[0].split('=', 1)[1])
    assert unquote(uri.password) == 'keep me/1'


def test_existing_uri_keeps_its_password_for_missing_variable(script, tmp_path):
    uri = script.monitor_uri('pw/with@odd:chars', WORKER_URI)
    target = tmp_path / '.env.storage'
    target.write_text(f'{OLD_TEXT}\nMONGODB_MONITOR_URI={uri}\n')
    script.main()
    assert read(target)['MONGO_MONITOR_PASSWORD'] == 'pw/with@odd:chars'


def test_missing_worker_uri_falls_back_to_default_shape(script):
    uri = script.monitor_uri('secret')
    assert uri == script.mongo_uri('linqo_monitor', 'secret', 'linqo')
    assert uri.startswith('mongodb://linqo_monitor:secret@mongo1:27017,mongo2:27017,mongo3:27017/linqo?')


def test_crlf_files_get_crlf_lines(script, tmp_path):
    target = tmp_path / '.env.storage'
    target.write_bytes(b'A=1\r\nB=2')
    script.main()
    data = target.read_bytes()
    assert data.startswith(b'A=1\r\nB=2\r\n')
    assert data.count(b'\n') == data.count(b'\r\n')


def test_new_file_contains_monitoring_values_and_is_private(script, tmp_path, monkeypatch, capsys):
    (tmp_path / '.env').write_text(
        'RABBITMQ_DEFAULT_USER=u\nRABBITMQ_DEFAULT_PASS=p\nRABBITMQ_DEFAULT_VHOST=v\n'
    )
    monkeypatch.setattr(script.subprocess, 'run', lambda *a, **k: type('R', (), {'returncode': 0})())
    monkeypatch.setattr(script.subprocess, 'check_output', lambda *a, **k: b'')
    script.main()
    values = read(tmp_path / '.env.storage')
    assert values['MONGO_MONITOR_PASSWORD']
    uri = urlsplit(values['MONGODB_MONITOR_URI'])
    assert uri.username == 'linqo_monitor'
    assert unquote(uri.password) == values['MONGO_MONITOR_PASSWORD']
    assert uri.path == '/linqo'
    worker = urlsplit(values['MONGODB_WORKER_URI'])
    assert uri.netloc.split('@', 1)[1] == worker.netloc.split('@', 1)[1]
    assert uri.query == worker.query
    assert values['MONGO_MONITOR_PASSWORD'] not in capsys.readouterr().out
    # A freshly created file is already complete.
    before = (tmp_path / '.env.storage').read_bytes()
    script.main()
    assert (tmp_path / '.env.storage').read_bytes() == before


def test_example_lists_the_new_names():
    names = {
        line.split('=', 1)[0]
        for line in (SCRIPT.parents[1] / '.env.storage.example').read_text().splitlines()
        if '=' in line
    }
    assert {'MONGO_MONITOR_PASSWORD', 'MONGODB_MONITOR_URI'} <= names
