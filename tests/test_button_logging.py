import logging

import pytest

from gateway.button_logging import QuietSuccessfulRequests, quiet_access_logs


@pytest.mark.parametrize('status,visible', [(200,False),(201,False),(204,False),(304,False),(400,True),(403,True),(404,True),(500,True)])
def test_normal_http_requests_are_quiet_errors_remain_visible(status, visible):
    record = logging.LogRecord('uvicorn.access', logging.INFO, '', 0,
        '%s - "%s %s HTTP/%s" %d', ('127.0.0.1:1234','POST','/api/station/input','1.1',status), None)
    assert QuietSuccessfulRequests().filter(record) is visible


def test_button_log_and_unrecognised_records_are_preserved():
    button = logging.LogRecord('lockerhub.buttons', logging.INFO, '', 0, 'QR NHAN', (), None)
    unknown = logging.LogRecord('uvicorn.access', logging.ERROR, '', 0, 'Connection error', (), None)
    assert QuietSuccessfulRequests().filter(button)
    assert QuietSuccessfulRequests().filter(unknown)


def test_filter_is_installed_only_once():
    quiet_access_logs()
    quiet_access_logs()
    assert sum(isinstance(item, QuietSuccessfulRequests)
               for item in logging.getLogger('uvicorn.access').filters) == 1
