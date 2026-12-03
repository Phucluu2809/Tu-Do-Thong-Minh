"""Optional Chromium CDP / Firefox BiDi check against a running DEMO gateway.

Start Chromium with --headless --remote-debugging-port=9222, then run:
  python tests/browser_smoke.py
Never runs against production. Screenshots go to ignored artifacts/.
Use a fresh demo gateway/browser session after an interrupted run.
"""
import base64
import argparse
import json
import time
import urllib.request
from pathlib import Path

from websockets.sync.client import connect

URL = 'http://127.0.0.1:8000'
OUT = Path(__file__).resolve().parents[1] / 'artifacts'


class Browser:
    def __init__(self, socket):
        self.socket, self.seq, self.errors = socket, 0, []

    def call(self, method, params=None):
        self.seq += 1
        sequence = self.seq
        self.socket.send(json.dumps({'id': sequence, 'method': method, 'params': params or {}}))
        while True:
            result = json.loads(self.socket.recv(timeout=20))
            if result.get('method') == 'Runtime.exceptionThrown':
                self.errors.append(result['params'])
            if result.get('id') == sequence:
                if 'error' in result:
                    raise RuntimeError(result['error'])
                return result.get('result', {})

    def js(self, expression):
        result = self.call('Runtime.evaluate', {'expression': expression, 'returnByValue': True, 'awaitPromise': True})
        if result.get('exceptionDetails'):
            raise RuntimeError(result['exceptionDetails'])
        return result.get('result', {}).get('value')

    def wait(self, expression, timeout=12):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.js(expression):
                return
            time.sleep(0.15)
        raise AssertionError(f'Timed out: {expression}; body={self.js("document.body.innerText")[-1800:]}')

    def click(self, selector):
        self.js(f'document.querySelector({json.dumps(selector)}).click()')

    def fill(self, selector, value):
        self.js(f'''(() => {{const i=document.querySelector({json.dumps(selector)});i.value={json.dumps(value)};i.dispatchEvent(new Event('input',{{bubbles:true}}));}})()''')

    def size(self, width, height=1000):
        self.call('Emulation.setDeviceMetricsOverride', {'width': width, 'height': height, 'deviceScaleFactor': 1, 'mobile': width < 700})
        time.sleep(0.2)
        assert self.js('document.documentElement.scrollWidth <= innerWidth'), f'Horizontal overflow at {width}px'

    def screenshot(self, name):
        shot = self.call('Page.captureScreenshot', {'format':'png', 'captureBeyondViewport': True})
        (OUT / name).write_bytes(base64.b64decode(shot['data']))


class FirefoxBrowser(Browser):
    """BiDi adapter for Raspberry Pi installations with Firefox ESR."""
    def __init__(self, socket):
        super().__init__(socket)
        self.raw('session.new', {'capabilities': {}})
        self.context = self.raw('browsingContext.getTree')['contexts'][0]['context']

    def raw(self, method, params=None):
        self.seq += 1
        sequence = self.seq
        self.socket.send(json.dumps({'id':sequence, 'method':method, 'params':params or {}}))
        while True:
            result = json.loads(self.socket.recv(timeout=30))
            if result.get('method') == 'log.entryAdded' and result['params'].get('level') == 'error':
                self.errors.append(result['params'])
            if result.get('id') == sequence:
                if result.get('type') == 'error':
                    raise RuntimeError(result)
                return result.get('result', {})

    def call(self, method, params=None):
        params = params or {}
        if method == 'Runtime.enable':
            return self.raw('session.subscribe', {'events':['log.entryAdded']})
        if method == 'Page.enable':
            return {}
        if method == 'Page.navigate':
            return self.raw('browsingContext.navigate', {'context':self.context, 'url':params['url'], 'wait':'complete'})
        if method == 'Page.reload':
            return self.raw('browsingContext.reload', {'context':self.context, 'wait':'complete'})
        if method == 'Emulation.setDeviceMetricsOverride':
            return self.raw('browsingContext.setViewport', {'context':self.context, 'viewport':{'width':params['width'], 'height':params['height']}, 'devicePixelRatio':1})
        if method == 'Page.captureScreenshot':
            return self.raw('browsingContext.captureScreenshot', {'context':self.context, 'origin':'document', 'format':{'type':'image/png'}})
        raise ValueError(method)

    def js(self, expression):
        result = self.raw('script.evaluate', {'expression':expression, 'target':{'context':self.context}, 'awaitPromise':True})
        if result.get('type') == 'exception':
            raise RuntimeError(result)
        return result.get('result', {}).get('value')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--browser', choices=['chromium','firefox'], default='chromium')
    parser.add_argument('--url', default=URL, help='Demo gateway URL; default localhost:8000.')
    args = parser.parse_args()
    url = args.url.rstrip('/')
    health = json.load(urllib.request.urlopen(url + '/api/health'))
    assert health['mode'] == 'demo', 'Browser test is only allowed against demo mode.'
    OUT.mkdir(exist_ok=True)
    if args.browser == 'firefox':
        socket_url = 'ws://127.0.0.1:9223/session'
    else:
        pages = json.load(urllib.request.urlopen('http://127.0.0.1:9222/json'))
        socket_url = next(p for p in pages if p['type'] == 'page')['webSocketDebuggerUrl']
    with connect(socket_url, max_size=30_000_000) as socket:
        b = FirefoxBrowser(socket) if args.browser == 'firefox' else Browser(socket)
        b.call('Runtime.enable')
        b.call('Page.enable')
        b.call('Page.navigate', {'url':url})
        b.wait('document.querySelector("#station-form") !== null')
        assert b.js('parseFloat(getComputedStyle(document.body).fontSize) >= 16')
        assert b.js('parseFloat(getComputedStyle(document.querySelector(".nav-link")).fontSize) >= 14')
        b.size(1440,1080)
        b.screenshot('station-desktop.png')
        for width in [320,390,768]:
            b.size(width)
        b.size(390,844)
        assert b.js('getComputedStyle(document.querySelector("#navigation")).display === "none"')
        b.click('#mobile-menu')
        assert b.js('getComputedStyle(document.querySelector("#navigation")).display === "flex"')
        b.click('#mobile-menu')
        assert b.js('!document.querySelector(".station-camera, .camera-box")')
        assert b.js('Math.abs(document.querySelector(".station-form").clientWidth - document.querySelector(".station-tabs").clientWidth) <= 2')
        assert b.js('!document.querySelector("#station-diagnostics").open')
        b.click('[data-phase="pickup"]')
        assert b.js('document.querySelector("[data-phase=pickup]").getAttribute("aria-pressed") === "true"')
        b.click('[data-phase="deposit"]')
        b.screenshot('station-mobile.png')
        b.click('[data-action="login"]')
        b.click('[data-demo-role="admin"]')
        b.wait('document.querySelector(".slot-grid") !== null && !document.querySelector("#modal").open')
        b.wait('document.querySelectorAll("[data-admin-servo]").length === 8 && !document.querySelector("[data-admin-servo]").disabled')
        assert b.js('parseFloat(getComputedStyle(document.querySelector("[data-admin-servo]")).height) >= 42')
        b.click('[data-admin-servo="open"][data-slot="2"]')
        b.wait('document.querySelector("[data-admin-door=\\"2\\"]").textContent.includes("mở")')
        for route in ['lockers','orders','activity','system','help','overview']:
            b.js(f'location.hash={json.dumps(route)}')
            b.wait(f'document.querySelector("#breadcrumb").textContent === {json.dumps({"lockers":"Quản lý ngăn tủ","orders":"Đơn hàng","activity":"Nhật ký hoạt động","system":"Thông tin hệ thống","help":"Hướng dẫn sử dụng","overview":"Tổng quan"}[route])}')
            b.size(320)
            b.size(390,844)
        b.screenshot('admin-mobile.png')
        b.size(1440,1080)
        b.screenshot('admin-desktop.png')
        b.fill('#order-search','NO-SUCH-CODE')
        b.wait('document.querySelector("#table-region").innerText.includes("Không có đơn")')
        b.fill('#order-search','')
        b.click('[data-action="logout"]')
        b.wait('document.querySelector("#station-form") !== null')
        b.click('[data-action="login"]')
        b.click('[data-demo-role="resident"]')
        b.wait('document.querySelector(".resident-layout") !== null')
        assert b.js('getComputedStyle(document.querySelector(".orders-table tbody tr")).display === "grid"')
        assert not b.js('document.querySelector("#table-region").innerText.includes("SPX882194")')
        b.size(390,844)
        b.screenshot('resident-mobile.png')
        b.click('[data-action="register"]')
        b.fill('#register-code', 'invalid code')
        assert not b.js('document.querySelector("#register-code").checkValidity()'), 'Invalid code must be rejected by the form'
        code = 'TEST_' + str(time.time_ns())[-10:] + '-A'
        b.fill('#register-code',code)
        b.js('document.querySelector("#register-form").requestSubmit()')
        b.wait(f'document.querySelector("#table-region").innerText.includes({json.dumps(code)}) && !document.querySelector("#modal").open')
        auto_code = code + '-AUTO'
        b.click('[data-action="register"]')
        b.fill('#register-code',auto_code)
        b.js('document.querySelector("#register-form").requestSubmit()')
        b.wait(f'document.querySelector("#table-region").innerText.includes({json.dumps(auto_code)}) && !document.querySelector("#modal").open')
        assert b.js('document.querySelector(".welcome-card").innerText.includes("đang chờ giao")')
        b.click('[data-action="logout"]')
        b.wait('document.querySelector("#station-form") !== null')
        b.fill('#station-code',code)
        b.js('document.querySelector("#station-form").requestSubmit()')
        b.wait('document.querySelector("#modal").open && document.querySelector("[data-action=complete]") !== null')
        b.call('Page.reload')
        b.wait('document.querySelector("#modal").open && document.querySelector("[data-action=complete]") !== null')
        b.click('[data-action="complete"]')
        b.wait('!document.querySelector("#modal").open')
        b.click('[data-phase="deposit"]')
        b.fill('#station-code',auto_code)
        b.js('document.querySelector("#station-form").requestSubmit()')
        b.wait('document.querySelector("#modal").open && document.querySelector("[data-action=demo-parcel]") !== null')
        assert b.js('document.querySelector(".transaction-number span").textContent === "Ngăn"')
        assert b.js('document.querySelector(".auto-close-box").innerText.includes("Đếm ngược")')
        b.click('[data-action="demo-parcel"]')
        b.wait('document.querySelector("[data-action=demo-clearance]")?.disabled === false')
        b.click('[data-action="demo-clearance"]')
        b.wait('document.querySelector("#operation-state")?.textContent.includes("Có vật cản")')
        b.click('[data-action="demo-clearance"]')
        b.wait('document.querySelector("#operation-state")?.textContent.includes("Vùng cửa thoáng")')
        b.screenshot('auto-close-countdown.png')
        b.wait('!document.querySelector("#modal").open', timeout=22)
        b.click('[data-action="login"]')
        b.click('[data-demo-role="resident"]')
        b.wait('document.querySelector(".resident-layout") !== null && document.querySelector("[data-action=resident-pickup]") !== null')
        b.click('[data-action="resident-pickup"]')
        b.wait('document.querySelector("#station-form") !== null && document.querySelector("[data-phase=pickup]").classList.contains("active")')
        b.fill('#station-code',code)
        b.js('document.querySelector("#station-form").requestSubmit()')
        b.wait('document.querySelector("#modal").open && document.querySelector("[data-action=complete]") !== null')
        b.click('[data-action="complete"]')
        b.wait('!document.querySelector("#modal").open')
        b.click('[data-action="login"]')
        b.click('[data-demo-role="admin"]')
        b.wait('document.querySelector(".slot-grid") !== null')
        b.call('Page.reload')
        b.wait('document.querySelector("#station-form") !== null')
        assert not b.js('document.querySelector(".slot-grid") !== null'), 'Auth must not survive reload'
        assert not b.errors, b.errors
        print('Browser checks passed: 320/390/768/1440px, admin pages, resident scope/register, search, manual deposit/pickup, automatic 8s deposit, operation reload, logout, auth reload.')
        print(f'Screenshots: {OUT}')


if __name__ == '__main__':
    main()
