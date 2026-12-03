"""Password sign-in and bounded local login throttling."""
import hashlib
import threading
import time
from collections import defaultdict, deque

import requests

from .domain import Problem

MIN_NEW_PASSWORD_LENGTH = 6


class LoginLimit:
    def __init__(self):
        self.lock = threading.Lock()
        self.attempts = defaultdict(deque)

    def check(self, address, email):
        account = hashlib.sha256(email.encode()).digest()
        with self.lock:
            now = time.monotonic()
            for key, attempts in list(self.attempts.items()):
                while attempts and attempts[0] <= now - 60:
                    attempts.popleft()
                if not attempts:
                    del self.attempts[key]
            keys = ((('global',), 120), (('ip', address), 30), (('account', account), 5))
            if any(len(self.attempts.get(key, ())) >= limit for key, limit in keys):
                raise Problem('Thử đăng nhập quá nhiều lần. Vui lòng chờ một phút.', 429)
            for key, _ in keys:
                self.attempts[key].append(now)


def acceptable_password(password):
    return len(password) >= MIN_NEW_PASSWORD_LENGTH and len(set(password)) > 1 and password.casefold() not in {
        '123456', 'password', 'password1234', '123456789012', 'administrator',
    }


def firebase_password_token(api_key, email, password):
    if not api_key:
        raise Problem('Chưa cấu hình đăng nhập Firebase.', 503)
    try:
        response = requests.post(
            'https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword',
            params={'key': api_key}, json={'email': email, 'password': password, 'returnSecureToken': True},
            timeout=(3, 8), allow_redirects=False, verify=True,
        )
        if response.status_code == 200:
            token = response.json().get('idToken')
            if isinstance(token, str) and token:
                return token
        elif response.status_code == 429:
            raise Problem('Firebase giới hạn đăng nhập. Vui lòng thử lại sau.', 429)
        elif response.status_code == 400:
            if response.json().get('error', {}).get('message', '').startswith('TOO_MANY_ATTEMPTS_TRY_LATER'):
                raise Problem('Firebase giới hạn đăng nhập. Vui lòng thử lại sau.', 429)
            raise Problem('Không đăng nhập được. Kiểm tra thông tin hoặc liên hệ quản lý.', 401)
    except (requests.RequestException, ValueError, AttributeError):
        pass
    raise Problem('Dịch vụ đăng nhập Firebase chưa phản hồi hợp lệ.', 503)
