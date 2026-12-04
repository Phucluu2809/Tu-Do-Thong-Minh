"""Pi OTA updater. Run using the stable environment outside the release tree."""
import argparse
import fcntl
import json
import os
import re
import subprocess
import tarfile
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from urllib.parse import urljoin, urlsplit

import requests
from cryptography.exceptions import InvalidSignature

from gateway.ota_state import read_json, sync_dir, update_lock, write_json
from tools.verify_update import stage_update

APP = 'lockerhub-gateway'
SERVICE = 'lockerhub-ota-gateway.service'
HEALTH = 'http://127.0.0.1:8000/api/health'
LIMIT = 32 * 1024 * 1024
COMPONENTS = ('gateway', 'backend', 'hardware', 'ai', 'dist')


def version(value):
    if not isinstance(value, str) or not re.fullmatch(r'(0|[1-9]\d{0,8})\.(0|[1-9]\d{0,8})\.(0|[1-9]\d{0,8})', value):
        raise ValueError('Phiên bản phải có dạng major.minor.patch.')
    return tuple(map(int, value.split('.')))


def download(url, target, limit):
    endpoint = urlsplit(url)
    if endpoint.scheme != 'https' or not endpoint.hostname or endpoint.username is not None or endpoint.fragment:
        raise ValueError('URL OTA phải dùng HTTPS và không chứa thông tin đăng nhập.')
    deadline = time.monotonic() + 60
    with requests.get(url, stream=True, timeout=(4, 8), allow_redirects=False, verify=True) as response:
        if response.status_code != 200:
            raise RuntimeError(f'Máy chủ phát hành trả HTTP {response.status_code}.')
        with target.open('xb') as output:
            size = 0
            for chunk in response.iter_content(65536):
                size += len(chunk)
                if size > limit or time.monotonic() > deadline:
                    raise ValueError('Gói OTA quá lớn hoặc tải quá lâu.')
                output.write(chunk)


def unpack(artifact, target, expected):
    total = 0
    with tarfile.open(artifact, 'r:gz') as archive:
        for member in archive:
            relative = PurePosixPath(member.name)
            if (relative.is_absolute() or not relative.parts or '..' in relative.parts
                    or not member.isfile()
                    or (relative.parts[0] not in COMPONENTS and relative.parts != ('VERSION',))
                    or any(part.startswith('.') or part == '__pycache__' for part in relative.parts)):
                raise ValueError('Gói có đường dẫn hoặc loại tệp không được phép.')
            total += member.size
            if total > LIMIT * 4:
                raise ValueError('Nội dung giải nén vượt giới hạn.')
            destination = target.joinpath(*relative.parts)
            destination.parent.mkdir(parents=True, exist_ok=True)
            with archive.extractfile(member) as source, destination.open('xb') as output:
                while chunk := source.read(65536):
                    output.write(chunk)
                output.flush()
                os.fsync(output.fileno())
    for directory, _, _ in os.walk(target, topdown=False):
        sync_dir(directory)
    if ((target / 'VERSION').read_text().strip() != expected
            or not (target / 'gateway/server.py').is_file() or not (target / 'dist/index.html').is_file()):
        raise ValueError('Gói không đúng phiên bản hoặc thiếu gateway/giao diện.')


def health():
    response = requests.get(HEALTH, timeout=(2, 4), allow_redirects=False)
    if response.status_code != 200:
        raise RuntimeError('Gateway không trả HTTP 200.')
    return response.json()


def verify_health(expected, seconds=25):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            data = health()
            if data.get('version') == expected and data.get('status') == 'ok' and data.get('otaReady') is True:
                return
        except (requests.RequestException, ValueError, RuntimeError):
            pass
        time.sleep(1)
    raise RuntimeError(f'Gateway {expected} không vượt qua kiểm tra sau khởi động.')


def switch(root, release):
    link = root / '.next'
    link.unlink(missing_ok=True)
    link.symlink_to(release.relative_to(root), target_is_directory=True)
    os.replace(link, root / 'current')
    sync_dir(root)


def restart():
    subprocess.run(['systemctl', '--user', 'restart', SERVICE], check=True, timeout=40)


def status(root, state, running, target=None, detail=None, **extra):
    write_json(root / 'status.json', {'state': state, 'running': running, 'target': target, 'detail': detail,
                                     'at': datetime.now(timezone.utc).isoformat(), **extra})
    print(state, running, target, detail, flush=True)


def release_path(root, name):
    version(name)
    path = root / 'releases' / name
    if path.is_symlink() or not path.is_dir():
        raise ValueError('Thư mục phiên bản không hợp lệ.')
    return path


def rollback(root, pending):
    previous, target = pending['previous'], pending['target']
    switch(root, release_path(root, previous))
    restart()
    verify_health(previous)
    status(root, 'rolled_back', previous, target, 'Bản mới không vượt qua kiểm tra hoặc cập nhật bị gián đoạn.')
    (root / 'pending.json').unlink()
    sync_dir(root)


def update(root, feed, public_key):
    with (root / 'agent.lock').open('a') as agent:
        try:
            fcntl.flock(agent, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        pending = read_json(root / 'pending.json')
        if pending:
            with update_lock(root, exclusive=True) as acquired:
                if acquired:
                    rollback(root, pending)
            return
        running = (root / 'current' / 'VERSION').read_text().strip()
        if (root / 'current').resolve() != release_path(root, running):
            raise ValueError('Gateway phải chạy từ một thư mục phát hành đã chuẩn bị.')
        target = None
        try:
            with tempfile.TemporaryDirectory(prefix='.download-', dir=root) as temp:
                work = Path(temp)
                manifest, signature = work / 'manifest.json', work / 'manifest.sig'
                download(feed, manifest, 65536)
                data = json.loads(manifest.read_text())
                if not isinstance(data, dict):
                    raise ValueError('Manifest phải là JSON object.')
                target = data.get('version')
                if version(target) <= version(running):
                    return
                previous_status = read_json(root / 'status.json')
                if previous_status.get('state') == 'rolled_back' and previous_status.get('target') == target:
                    return
                artifact_name = f'lockerhub-{target}.tar.gz'
                if data.get('app') != APP or data.get('artifact') != artifact_name:
                    raise ValueError('Manifest không dành cho gateway LockerHub.')
                download(urljoin(feed, 'manifest.sig'), signature, 64)
                artifact, verified = work / artifact_name, work / 'verified.tar.gz'
                download(urljoin(feed, artifact_name), artifact, LIMIT)
                stage_update(public_key, manifest, signature, artifact, verified)
                expires = datetime.fromisoformat(data['expires'])
                if expires.tzinfo is None or expires <= datetime.now(timezone.utc):
                    raise ValueError('Manifest hết hạn hoặc thiếu múi giờ.')
                staging = work / 'release'
                staging.mkdir()
                unpack(verified, staging, target)
                with update_lock(root, exclusive=True) as acquired:
                    current = health() if acquired else {}
                    if not acquired or current.get('otaReady') is not True:
                        status(root, 'waiting_idle', running, target, 'Chờ tủ rảnh.')
                        return
                    if current.get('version') != running:
                        raise RuntimeError('Dịch vụ đang chạy sai phiên bản đã chuẩn bị.')
                    release = root / 'releases' / target
                    if release.exists() or release.is_symlink():
                        # A version directory left by an interrupted install is never reused.
                        raise ValueError('Thư mục đích đã tồn tại; phát hành phiên bản mới.')
                    staging.rename(release)
                    sync_dir(release.parent)
                    pending = {'previous': running, 'target': target}
                    write_json(root / 'pending.json', pending)
                    status(root, 'installing', running, target)
                    try:
                        switch(root, release)
                        restart()
                        verify_health(target)
                    except (RuntimeError, OSError, subprocess.SubprocessError):
                        rollback(root, pending)
                    else:
                        status(root, 'success', target, target)
                        (root / 'pending.json').unlink()
                        sync_dir(root)
        except InvalidSignature:
            status(root, 'rejected', running, target, 'Chữ ký manifest không hợp lệ.')
        except (ValueError, KeyError, TypeError, OSError, RuntimeError, requests.RequestException, tarfile.TarError,
                subprocess.SubprocessError) as exc:
            detail = str(exc) if isinstance(exc, (ValueError, RuntimeError)) else type(exc).__name__
            status(root, 'error', running, target, detail[:250])
            raise


def publish_cloud_status(root, locker):
    import firebase_admin
    from firebase_admin import firestore

    if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', locker):
        raise ValueError('Mã cụm tủ cho Firestore không hợp lệ.')
    result = read_json(root / 'status.json')
    if not result:
        return
    app = firebase_admin.initialize_app()
    try:
        reference = firestore.client(app).collection('lockers').document(locker).collection('telemetry').document('ota')
        reference.set(result, timeout=8)
    finally:
        firebase_admin.delete_app(app)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--feed', required=True)
    parser.add_argument('--public-key', type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    before = read_json(root / 'status.json')
    try:
        update(root, args.feed, args.public_key)
    finally:
        locker = os.getenv('LOCKERHUB_OTA_FIRESTORE_LOCKER')
        if locker and read_json(root / 'status.json') != before:
            try:
                publish_cloud_status(root, locker)
            except Exception as exc:
                print(f'Không đồng bộ được trạng thái OTA ({type(exc).__name__}).', flush=True)


if __name__ == '__main__':
    main()
