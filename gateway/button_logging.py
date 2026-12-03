"""Small console logger for operator button diagnostics, including under uvicorn."""
import logging


class QuietSuccessfulRequests(logging.Filter):
    """Keep HTTP failures visible while suppressing routine access-log noise."""
    def filter(self, record):
        if record.name != 'uvicorn.access':
            return True
        args = record.args
        if not isinstance(args, tuple) or len(args) != 5:
            return True
        try:
            status = int(args[4])
        except (TypeError, ValueError):
            return True
        return not 100 <= status < 400


def quiet_access_logs():
    access = logging.getLogger('uvicorn.access')
    if not any(isinstance(item, QuietSuccessfulRequests) for item in access.filters):
        access.addFilter(QuietSuccessfulRequests())

button_log = logging.getLogger('lockerhub.buttons')
if not button_log.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter('%(asctime)s [BUTTON] %(message)s', datefmt='%H:%M:%S'))
    button_log.addHandler(handler)
button_log.setLevel(logging.INFO)
button_log.propagate = False
