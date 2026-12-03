from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from tools.create_test_account import create_account


def test_test_account_gets_normal_resident_claims():
    auth = Mock()
    auth.create_user.return_value = SimpleNamespace(uid='test-uid')
    assert create_account(auth, email='test@example.com', password='test-secret',
                          name='Test', apt='A-0103', locker='LH-01') == 'test-uid'
    auth.set_custom_user_claims.assert_called_once_with('test-uid', {
        'role': 'resident', 'apt': 'A-0103', 'locker': 'LH-01',
    })
    auth.delete_user.assert_not_called()


def test_failed_claims_roll_back_only_new_user():
    auth = Mock()
    auth.create_user.return_value = SimpleNamespace(uid='new-test-uid')
    auth.set_custom_user_claims.side_effect = OSError('mock network error')
    with pytest.raises(RuntimeError, match='đã xóa tài khoản'):
        create_account(auth, email='test@example.com', password='test-secret',
                       name='Test', apt='A-0103', locker='LH-01')
    auth.delete_user.assert_called_once_with('new-test-uid')


@pytest.mark.parametrize('role,apt,expected', [
    ('user', ' a-0103 ', {'role': 'resident', 'apt': 'A-0103', 'locker': 'LH-01'}),
    ('admin', 'A-0103', {'role': 'admin', 'apt': '', 'locker': 'LH-01'}),
])
def test_explicit_role_is_provisioned(role, apt, expected):
    auth = Mock()
    auth.create_user.return_value = SimpleNamespace(uid='new-uid')
    create_account(auth, email='test@example.com', password='test-secret',
                   name='Test', apt=apt, locker='LH-01', role=role)
    auth.set_custom_user_claims.assert_called_once_with('new-uid', expected)


@pytest.mark.parametrize('role,apt', [('owner', 'A1'), ('resident', ' ')])
def test_invalid_role_or_missing_apartment_creates_nothing(role, apt):
    auth = Mock()
    with pytest.raises(ValueError):
        create_account(auth, email='test@example.com', password='test-secret',
                       name='Test', apt=apt, locker='LH-01', role=role)
    auth.create_user.assert_not_called()
