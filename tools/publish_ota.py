"""Build a LockerHub release using a private key from the release machine."""
import argparse
import hashlib
import io
import json
import tarfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import load_pem_private_key

from tools.lockerhub_ota import APP, COMPONENTS, version

ROOT = Path(__file__).resolve().parents[1]


def publish(number, private_key, output):
    version(number)
    key = load_pem_private_key(private_key.read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError('Khóa phát hành phải là Ed25519.')
    output.mkdir(parents=True, exist_ok=False)
    artifact = output / f'lockerhub-{number}.tar.gz'
    with tarfile.open(artifact, 'x:gz') as archive:
        version_bytes = (number + '\n').encode()
        entry = tarfile.TarInfo('VERSION')
        entry.size = len(version_bytes)
        archive.addfile(entry, io.BytesIO(version_bytes))
        for component in COMPONENTS:
            for source in sorted((ROOT / component).rglob('*')):
                relative = source.relative_to(ROOT)
                if (source.is_file() and not source.is_symlink()
                        and all(not part.startswith('.') and part != '__pycache__' for part in relative.parts)
                        and source.suffix in {'.py', '.html', '.css', '.js', '.svg', '.woff', '.woff2'}):
                    archive.add(source, arcname=relative.as_posix(), recursive=False)
    with artifact.open('rb') as stream:
        checksum = hashlib.file_digest(stream, 'sha256').hexdigest()
    manifest = json.dumps({'app':APP, 'version':number, 'artifact':artifact.name,
                           'sha256':checksum,
                           'expires':(datetime.now(timezone.utc) + timedelta(days=7)).isoformat()}).encode()
    (output / 'manifest.sig').write_bytes(key.sign(manifest))
    (output / 'manifest.json').write_bytes(manifest)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('version')
    parser.add_argument('private_key', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    publish(args.version, args.private_key, args.output)
