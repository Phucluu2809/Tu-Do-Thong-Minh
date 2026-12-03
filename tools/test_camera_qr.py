"""Test webcam + QR independently of Firebase, face recognition and GPIO.

python tools/test_camera_qr.py                  # preview: http://127.0.0.1:8765
python tools/test_camera_qr.py --camera 2       # choose another camera
python tools/test_camera_qr.py --no-preview     # terminal only
python tools/test_camera_qr.py --image qr.png   # decode a file, no webcam
"""
import argparse
import json
import math
import os
import re
import sys
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = """<!doctype html><html lang="vi"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>LockerHub · Test webcam & QR</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f2f6f3;color:#214333;font:16px system-ui,sans-serif}
main{max-width:850px;margin:auto;padding:24px}h1{font-size:26px}p{line-height:1.6}
img{display:block;width:100%;min-height:160px;background:#17352b;border-radius:14px}
section{background:white;border:1px solid #dce7df;border-radius:14px;padding:20px;margin-top:18px}
pre{white-space:pre-wrap;overflow-wrap:anywhere;color:#216043}small{color:#64796b}
</style><main><h1>Test webcam & QR</h1>
<p>Đưa một mã QR vào camera. Kết quả hiển thị dưới đây; không kết nối Firebase hay điều khiển tủ.</p>
<img id="camera" alt="Đang chờ hình ảnh từ webcam">
<section><strong>Nội dung QR gần nhất</strong><pre id="raw">Chưa đọc được QR</pre>
<p id="code"></p><small id="status">Đang kết nối…</small></section>
<p><small>Để dừng camera: quay lại terminal và nhấn Ctrl+C. Đóng trang này không dừng script.</small></p>
</main><script>
async function update(){
 try{
  const response=await fetch('/state',{cache:'no-store'});
  if(!response.ok)throw new Error('HTTP '+response.status);
  const state=await response.json();
  document.getElementById('raw').textContent=state.raw||'Chưa đọc được QR';
  document.getElementById('code').textContent=state.raw
   ?(state.code?'Mã vận đơn đúng định dạng: '+state.code:'Đã đọc QR; nội dung chưa đúng định dạng mã vận đơn LockerHub.')
   :'';
  document.getElementById('status').textContent=state.error||('Camera '+state.camera+' · '+state.frames+' khung hình'+
   (state.seen_at?' · Đọc QR lúc '+new Date(state.seen_at).toLocaleTimeString('vi-VN'):''));
  document.getElementById('camera').src='/frame.jpg?t='+Date.now();
 }catch(error){document.getElementById('status').textContent='Mất kết nối script. Kiểm tra terminal.';}
 setTimeout(update,350);
}update();
</script></html>"""


def tracking_code(raw):
    code = raw.strip().upper()
    return code if re.fullmatch(r'[A-Z0-9_-]{3,64}', code) else None


def report(raw):
    print(f"QR đọc được: {raw!r}", flush=True)
    code = tracking_code(raw)
    if code:
        print(f"Mã vận đơn đúng định dạng: {code} (chưa đối chiếu đơn trong database)", flush=True)
    else:
        print("Đọc QR thành công; nội dung không phải định dạng mã vận đơn LockerHub.", flush=True)


class PreviewState:
    def __init__(self, camera):
        self.lock = threading.Lock()
        self.image = None
        self.data = dict(camera=camera, frames=0, raw='', code=None, seen_at=None, error='')


def make_preview(state, port):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            route = self.path.split('?', 1)[0]
            with state.lock:
                if route == '/':
                    body, content_type, status = PAGE.encode(), 'text/html; charset=utf-8', 200
                elif route == '/state':
                    body, content_type, status = json.dumps(state.data, ensure_ascii=False).encode(), 'application/json; charset=utf-8', 200
                elif route == '/frame.jpg' and state.image is not None:
                    body, content_type, status = state.image, 'image/jpeg', 200
                elif route == '/favicon.ico':
                    body, content_type, status = b'', 'image/x-icon', 204
                else:
                    body, content_type, status = b'Not found', 'text/plain', 404
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('X-Frame-Options', 'DENY')
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass  # The preview tab may have closed between frames.

        def log_message(self, format, *args):
            pass

    return ThreadingHTTPServer(('127.0.0.1', port), Handler)


def main():
    parser = argparse.ArgumentParser(description='Test riêng webcam và đọc QR, không tác động tủ.')
    parser.add_argument('--camera', type=int, help='Camera index; mặc định CAMERA_INDEX trong .env hoặc 0.')
    parser.add_argument('--port', type=int, default=8765, help='Cổng preview localhost, mặc định 8765.')
    parser.add_argument('--no-preview', action='store_true', help='Chỉ in kết quả QR ra terminal.')
    parser.add_argument('--once', action='store_true', help='Thoát khi đọc được QR đầu tiên.')
    parser.add_argument('--timeout', type=float, default=0, help='Dừng sau N giây; 0 là chạy liên tục.')
    parser.add_argument('--image', type=Path, help='Đọc QR từ ảnh thay vì mở webcam.')
    args = parser.parse_args()
    if not math.isfinite(args.timeout) or args.timeout < 0:
        parser.error('--timeout phải là số hữu hạn không âm.')
    if not 0 <= args.port <= 65535:
        parser.error('--port phải nằm trong 0–65535.')

    try:
        import cv2
    except ImportError:
        print("Thiếu OpenCV. Chạy: .venv/bin/python -m pip install 'opencv-python-headless>=4.9,<5'", file=sys.stderr)
        return 1

    camera = server = thread = None
    try:
        detector = cv2.QRCodeDetector()
        if args.image is not None:
            image = cv2.imread(str(args.image.expanduser()))
            if image is None:
                raise RuntimeError(f'Không đọc được ảnh: {args.image}')
            raw, _, _ = detector.detectAndDecode(image)
            if raw:
                report(raw)
                return 0
            print('Chưa giải mã được QR trong ảnh.', file=sys.stderr)
            return 2

        from dotenv import load_dotenv
        load_dotenv(ROOT / '.env')
        index = args.camera if args.camera is not None else (os.getenv('CAMERA_DEVICE', '').strip() or int(os.getenv('CAMERA_INDEX', '0')))
        if isinstance(index, int) and index < 0:
            raise ValueError('Camera index phải không âm.')
        state = PreviewState(index)
        if not args.no_preview:
            try:
                server = make_preview(state, args.port)
            except OSError as exc:
                raise RuntimeError(f'Không mở được cổng preview {args.port}; thử --port 8766 hoặc --no-preview.') from exc
        camera = cv2.VideoCapture(index)
        if not camera.isOpened():
            raise RuntimeError(f'Không mở được webcam index {index}. Kiểm tra USB, /dev/video*, quyền camera hoặc thử --camera 2.')
        camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        if server is not None:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            print(f'Xem camera: http://127.0.0.1:{server.server_address[1]}', flush=True)
        print(f'Webcam {index} · OpenCV {cv2.__version__} · đưa mã QR vào camera; Ctrl+C để dừng.', flush=True)
        print('Bài test này chỉ đọc QR, không xác thực khuôn mặt, không gọi Firebase/GPIO.', flush=True)
        started, last_report = time.monotonic(), None
        frames = failures = 0
        while not args.timeout or time.monotonic() - started < args.timeout:
            ok, frame = camera.read()
            if not ok or frame is None:
                failures += 1
                if failures >= 20:
                    raise RuntimeError('Camera không trả được ảnh sau 20 lần đọc liên tiếp. Kiểm tra kết nối hoặc camera đang bị ứng dụng khác chiếm.')
                time.sleep(0.1)
                continue
            failures = 0
            frames += 1
            raw, points, _ = detector.detectAndDecode(frame)
            if raw and raw != last_report:
                report(raw)
                last_report = raw
            if points is not None:
                cv2.polylines(frame, [points.astype('int32').reshape(-1, 1, 2)], True, (65, 210, 110), 2)
            with state.lock:
                state.data['frames'] = frames
                if raw:
                    state.data.update(raw=raw, code=tracking_code(raw), seen_at=datetime.now(timezone.utc).isoformat())
                if server is not None:
                    encoded, jpeg = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
                    if encoded:
                        state.image = jpeg.tobytes()
            if raw and args.once:
                return 0
            time.sleep(0.03)
        print(f'Đã đọc {frames} khung hình. ' + ('Có giải mã QR.' if last_report else 'Chưa giải mã được QR trong thời gian test.'), flush=True)
        return 0 if last_report else 2
    except KeyboardInterrupt:
        print('\nĐã dừng test webcam.')
        return 0
    except Exception as exc:
        print(f'Lỗi test webcam/QR: {exc}', file=sys.stderr)
        return 1
    finally:
        if camera is not None:
            camera.release()
        if server is not None:
            if thread is not None:
                server.shutdown()
                thread.join(timeout=2)
            server.server_close()


if __name__ == '__main__':
    raise SystemExit(main())
