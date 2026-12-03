"""Browser check for a gateway deliberately started with a synthetic camera.

The fixture header is mandatory to avoid opening a real webcam by accident.
Run with a fresh Firefox BiDi session at localhost:9223.
"""
import argparse
import json
import urllib.request

from websockets.sync.client import connect
from browser_smoke import Browser, FirefoxBrowser, OUT


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--url', default='http://127.0.0.1:8001')
    args = parser.parse_args()
    url = args.url.rstrip('/')
    with urllib.request.urlopen(url+'/api/health') as response:
        assert response.headers.get('X-LockerHub-QA-Video') == 'synthetic', 'Requires a synthetic camera fixture server'
        assert json.load(response)['mode'] == 'demo'
    OUT.mkdir(exist_ok=True)
    with connect('ws://127.0.0.1:9223/session',max_size=30_000_000) as socket:
        b = FirefoxBrowser(socket)
        b.call('Runtime.enable'); b.call('Page.enable')
        b.call('Page.navigate',{'url':url})
        b.wait('document.querySelector("#station-form") !== null')
        b.js("window.localCameraCalls=0; if(navigator.mediaDevices) navigator.mediaDevices.getUserMedia=()=>{window.localCameraCalls++; throw new Error('Browser camera must not be opened')};")
        b.size(1440,1000)
        b.click('[data-action="camera"]')
        b.wait('document.querySelector("#camera")?.naturalWidth > 0 && document.querySelector("#station-code").value === "VN1001"')
        assert b.js('window.localCameraCalls') == 0
        assert b.js('document.querySelector("#camera").tagName') == 'IMG'
        assert b.js('document.querySelector(".panel-header").innerText.includes("Raspberry Pi")')
        b.screenshot('pi-camera-desktop.png')
        b.size(390,844); b.screenshot('pi-camera-mobile.png')
        b.click('[data-action="camera"]')
        b.wait('!document.querySelector(".camera-placeholder").hidden && document.querySelector("#camera").hidden && !document.querySelector("[data-action=camera]").disabled')
        b.click('[data-action="camera"]')
        b.wait('document.querySelector("#camera").naturalWidth > 0 && !document.querySelector("#camera").hidden')
        # Fixture hardware.open() asserts that the camera lease was released first.
        b.js('document.querySelector("#station-form").requestSubmit()')
        b.wait('document.querySelector("#modal").open && document.querySelector("[data-action=complete]") !== null')
        b.click('[data-action="complete"]')
        b.wait('!document.querySelector("#modal").open')
        assert b.js('window.localCameraCalls') == 0
        assert not b.errors, b.errors
        print('Pi camera browser passed: gateway frames visible, QR auto-filled without getUserMedia, restart camera, release before deposit, desktop/mobile.')


if __name__ == '__main__':
    main()
