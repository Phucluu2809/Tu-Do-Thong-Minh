from unittest.mock import Mock

import numpy as np
import pytest
from fastapi.testclient import TestClient

from ai.camera.capture import ScanPreview, CAMERA_LOCK
from gateway.domain import Problem
from gateway.settings import Settings
from gateway.server import create_app


def test_preview_publishes_existing_frames_without_opening_camera(monkeypatch):
    import cv2
    open_camera = Mock(side_effect=AssertionError('preview must not open camera'))
    monkeypatch.setattr(cv2, 'VideoCapture', open_camera)
    preview = ScanPreview()
    preview.begin(1)
    assert preview.snapshot(1) == {'frame':None, 'active':True}
    preview.publish(1, np.zeros((480,640,3), dtype=np.uint8))
    assert preview.snapshot(1)['frame'].startswith('data:image/jpeg;base64,')
    open_camera.assert_not_called()
    assert not CAMERA_LOCK.locked()
    preview.finish(1)
    assert preview.snapshot(1) == {'frame':None, 'active':False}


def test_old_scan_cannot_overwrite_or_finish_new_preview():
    preview = ScanPreview()
    preview.begin(1)
    preview.begin(2)
    preview.publish(1, np.zeros((4,4,3), dtype=np.uint8))
    preview.finish(1)
    assert preview.snapshot(2) == {'frame':None, 'active':True}
    with pytest.raises(Problem):
        preview.snapshot(1)


def test_preview_encoding_failure_does_not_break_scanning(monkeypatch):
    import cv2
    monkeypatch.setattr(cv2, 'imencode', Mock(side_effect=RuntimeError('fake encoder failure')))
    preview = ScanPreview()
    preview.begin(1)
    preview.publish(1, np.zeros((4,4,3), dtype=np.uint8))
    assert preview.snapshot(1) == {'frame':None, 'active':True}


def test_live_preview_api_requires_local_station_and_correct_sequence():
    origin = 'http://127.0.0.1:8000'
    with TestClient(create_app(Settings(mode='demo')), base_url=origin,
                    client=('127.0.0.1', 1234)) as client:
        preview = client.app.state.scan_preview
        preview.begin(7)
        preview.publish(7, np.zeros((4,4,3), dtype=np.uint8))
        assert client.post('/api/station/scan-preview', json={'sequence':7}).status_code == 403
        assert client.post('/api/station/scan-preview', headers={'Origin':origin}, json={'sequence':6}).status_code == 404
        result = client.post('/api/station/scan-preview', headers={'Origin':origin}, json={'sequence':7})
        assert result.status_code == 200 and result.json()['frame']
