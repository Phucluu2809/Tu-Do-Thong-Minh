"""One authenticated keep-alive over certificate-verified HTTPS."""
import os
from urllib.parse import urlsplit

import requests


def send(url, key):
    endpoint = urlsplit(url)
    if (endpoint.scheme != 'https' or not endpoint.hostname or endpoint.username is not None
            or endpoint.query or endpoint.fragment or endpoint.path != '/api/device/heartbeat'):
        raise ValueError('LOCKERHUB_HEARTBEAT_URL phải là HTTPS với đường dẫn /api/device/heartbeat.')
    if len(key) < 32:
        raise ValueError('Khóa heartbeat cần ít nhất 32 ký tự.')
    response = requests.post(url, headers={'X-Heartbeat-Key': key}, timeout=(3, 6),
                             verify=True, allow_redirects=False)
    if response.status_code != 200:
        raise RuntimeError(f'Heartbeat bị từ chối (HTTP {response.status_code}).')


if __name__ == '__main__':
    try:
        send(os.environ.get('LOCKERHUB_HEARTBEAT_URL', ''), os.environ.get('LOCKERHUB_HEARTBEAT_KEY', ''))
    except (ValueError, RuntimeError) as exc:
        raise SystemExit(str(exc))
    except requests.RequestException:
        raise SystemExit('Không gửi được heartbeat qua HTTPS. Kiểm tra kết nối và chứng chỉ.')
