"""Verify a signed release manifest and produce a fresh staged copy. Never installs."""
import argparse
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key


def stage_update(public_key, manifest, signature, artifact, output):
    key = load_pem_public_key(public_key.read_bytes())
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError('Khóa phát hành phải là Ed25519.')
    raw = manifest.read_bytes()
    if len(raw) > 65536:
        raise ValueError('Manifest quá lớn.')
    key.verify(signature.read_bytes(), raw)
    release = json.loads(raw)
    if (not isinstance(release, dict) or release.get('artifact') != artifact.name
            or not isinstance(release.get('version'), str) or not release['version'].strip()
            or not isinstance(release.get('sha256'), str)
            or not re.fullmatch(r'[a-f0-9]{64}', release['sha256'])):
        raise ValueError('Manifest thiếu phiên bản hoặc không khớp tên file và SHA-256.')
    digest = hashlib.sha256()
    with tempfile.NamedTemporaryFile(dir=output.parent, prefix='.lockerhub-update-', delete=False) as staged:
        temporary = Path(staged.name)
    try:
        with artifact.open('rb') as source, temporary.open('wb') as destination:
            while chunk := source.read(1024 * 1024):
                digest.update(chunk)
                destination.write(chunk)
        if digest.hexdigest() != release['sha256']:
            raise ValueError('SHA-256 gói cập nhật không khớp.')
        os.link(temporary, output)  # Publish only verified bytes. Never overwrite an existing release.
    finally:
        temporary.unlink(missing_ok=True)
    return release['version']


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for argument in ('public_key', 'manifest', 'signature', 'artifact', 'output'):
        parser.add_argument(argument, type=Path)
    args = parser.parse_args()
    try:
        version = stage_update(args.public_key, args.manifest, args.signature, args.artifact, args.output)
    except InvalidSignature:
        raise SystemExit('Từ chối cập nhật: chữ ký manifest không hợp lệ.')
    except (OSError, ValueError, TypeError) as exc:
        raise SystemExit(f'Từ chối cập nhật: {exc}')
    print(f'Đã xác minh và chuẩn bị bản {version}: {args.output}')
