import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from gateway.ota_state import read_json, update_lock, write_json
from gateway.server import create_app
from gateway.settings import Settings
from tools import lockerhub_ota as ota
from tools import publish_ota


@pytest.fixture
def station(tmp_path, monkeypatch):
    root = tmp_path / 'station'
    baseline = root / 'releases' / '1.0.0'
    baseline.mkdir(parents=True)
    (baseline / 'VERSION').write_text('1.0.0')
    ota.switch(root, baseline)
    publisher = tmp_path / 'publisher'
    key = Ed25519PrivateKey.generate()
    private = tmp_path / 'private.pem'
    private.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                         serialization.NoEncryption()))
    public = tmp_path / 'public.pem'
    public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,
                                                    serialization.PublicFormat.SubjectPublicKeyInfo))
    publish_ota.publish('1.1.0', private, publisher)
    monkeypatch.setattr(ota, 'download', lambda url, target, maximum:
                        target.write_bytes((publisher / url.rsplit('/', 1)[-1]).read_bytes()))
    monkeypatch.setattr(ota, 'health', lambda: {'version':'1.0.0', 'otaReady':True})
    monkeypatch.setattr(ota, 'restart', lambda: None)
    monkeypatch.setattr(ota, 'verify_health', lambda expected:
                        assert_version(root, expected))
    return root, publisher, public


def assert_version(root, expected):
    assert (root / 'current/VERSION').read_text().strip() == expected


def run(root, key):
    ota.update(root, 'https://example.test/manifest.json', key)


def test_signed_release_waits_for_idle_then_activates(station):
    root, _, key = station
    with update_lock(root) as acquired:
        assert acquired
        run(root, key)
    assert read_json(root / 'status.json')['state'] == 'waiting_idle'
    assert_version(root, '1.0.0')
    run(root, key)
    assert_version(root, '1.1.0')
    assert read_json(root / 'status.json')['state'] == 'success'
    assert not (root / 'pending.json').exists()


def test_signed_manifest_modified_is_rejected(station):
    root, publisher, key = station
    with (publisher / 'manifest.json').open('ab') as manifest:
        manifest.write(b' ')
    run(root, key)
    assert_version(root, '1.0.0')
    assert read_json(root / 'status.json')['state'] == 'rejected'
    assert not (root / 'releases/1.1.0').exists()


def test_corrupted_package_is_never_activated(station):
    root, publisher, key = station
    with (publisher / 'lockerhub-1.1.0.tar.gz').open('ab') as artifact:
        artifact.write(b'tampered')
    with pytest.raises(ValueError, match='SHA-256'):
        run(root, key)
    assert_version(root, '1.0.0')
    assert not (root / 'pending.json').exists()


def test_bad_health_rolls_back_once(station, monkeypatch):
    root, _, key = station
    restarts = []
    monkeypatch.setattr(ota, 'restart', lambda: restarts.append((root / 'current').resolve().name))

    def verify(expected):
        assert_version(root, expected)
        assert (root / 'pending.json').exists()
        if expected == '1.1.0':
            raise RuntimeError('new service unhealthy')

    monkeypatch.setattr(ota, 'verify_health', verify)
    run(root, key)
    run(root, key)
    assert restarts == ['1.1.0', '1.0.0']
    assert_version(root, '1.0.0')
    assert read_json(root / 'status.json')['state'] == 'rolled_back'


def test_interrupted_switch_recovers_before_downloading(station):
    root, _, key = station
    write_json(root / 'pending.json', {'previous':'1.0.0', 'target':'1.1.0'})
    run(root, key)
    assert_version(root, '1.0.0')
    assert read_json(root / 'status.json')['state'] == 'rolled_back'
    assert not (root / 'pending.json').exists()


def test_gateway_refuses_mutations_during_switch_or_recovery(tmp_path, monkeypatch):
    monkeypatch.setenv('LOCKERHUB_OTA_ROOT', str(tmp_path))
    with TestClient(create_app(Settings(mode='demo'))) as client:
        with update_lock(tmp_path, exclusive=True) as acquired:
            assert acquired
            assert client.post('/api/demo/login', json={'role':'admin'}).status_code == 503
            assert client.get('/api/health').status_code == 200
        write_json(tmp_path / 'pending.json', {'previous':'1.0.0', 'target':'1.1.0'})
        assert client.post('/api/demo/login', json={'role':'admin'}).status_code == 503
        (tmp_path / 'pending.json').unlink()
        login = client.post('/api/demo/login', json={'role':'admin'}).json()
        assert client.get('/api/admin/ota').status_code == 401
        response = client.get('/api/admin/ota', headers={'Authorization':'Bearer ' + login['token']})
        assert response.json()['enabled'] is True
        service = client.app.state.service
        service.stop_monitor()
        assert client.get('/api/health').json()['otaReady'] is True
        service.start('VN1001', 'deposit')
        assert client.get('/api/health').json()['otaReady'] is False
