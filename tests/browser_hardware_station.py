"""Browser QA against explicitly marked fake GPIO fixture ONLY; never real doors."""
import json
import urllib.request
from websockets.sync.client import connect
from browser_smoke import FirefoxBrowser, OUT

URL = 'http://127.0.0.1:8001'


def main():
    with urllib.request.urlopen(URL+'/api/health') as response:
        assert response.headers.get('X-LockerHub-QA-Hardware') == 'simulated'
        assert json.load(response)['mode'] == 'hardware'
    OUT.mkdir(exist_ok=True)
    with connect('ws://127.0.0.1:9223/session', max_size=30_000_000) as socket:
        b = FirefoxBrowser(socket)
        b.call('Runtime.enable'); b.call('Page.enable')
        b.call('Page.navigate', {'url':URL})
        b.wait('document.querySelectorAll(".diagnostic-slot").length === 4')
        b.wait('document.querySelector("#door1-clearance-status").innerText.includes("BCM23 / chân 16")')
        assert b.js('document.body.innerText.includes("TEST GPIO THẬT")')
        assert b.js('document.querySelectorAll(".diagnostic-slot")[1].innerText.includes("BCM18 / chân 12")')
        for width in (320,390,768,1440):
            b.size(width)
        b.size(1440,1080); b.screenshot('hardware-station-desktop.png')
        b.size(390,844); b.screenshot('hardware-station-mobile.png')
        b.wait('!document.querySelectorAll("[data-servo=open]")[1].disabled')
        b.click('[data-servo=open][data-slot="2"]')
        b.wait('document.querySelectorAll(".diagnostic-slot")[1].querySelector("dd:last-child").textContent === "0°"')
        b.click('[data-servo=close][data-slot="2"]')
        b.wait('document.querySelectorAll(".diagnostic-slot")[1].querySelector("dd:last-child").textContent === "140°"')
        b.js("window.localCameraCalls=0; if(navigator.mediaDevices)navigator.mediaDevices.getUserMedia=()=>{window.localCameraCalls++;throw Error('Must use Pi camera')}")
        b.click('[data-action=camera]')
        b.wait('document.querySelector("#camera").naturalWidth>0 && document.querySelector("#station-code").value === "VN1001"')
        b.js('document.querySelector("#station-form").requestSubmit()')
        b.wait('document.querySelector("#modal").open && document.querySelector("[data-action=complete]") !== null')
        b.wait('[...document.querySelectorAll("[data-servo]")].every(b=>b.disabled)')
        assert not b.js('document.querySelector("[data-action=demo-parcel]") !== null')
        assert b.js('document.querySelector("[data-action=complete]").disabled')
        b.js("fetch('/qa/parcel',{method:'POST'}).then(r=>r.json())")
        b.wait('document.querySelector("#modal").open',timeout=18)
        b.click('#clearance-confirmed')
        b.click('[data-action=complete]')
        b.wait('!document.querySelector("#modal").open')
        b.click('[data-phase=pickup]'); b.fill('#station-code','VN1001')
        b.js('document.querySelector("#station-form").requestSubmit()')
        b.wait('document.querySelector("#modal").open && document.querySelector("[data-action=complete]") !== null')
        b.js("fetch('/qa/empty',{method:'POST'}).then(r=>r.json())")
        b.click('#clearance-confirmed')
        b.click('[data-action=complete]')
        b.wait('!document.querySelector("#modal").open')
        assert b.js('window.localCameraCalls') == 0
        assert not b.errors, b.errors
        print('PASS: hardware station responsive 320/390/768/1440; four sensor cards; slot 2 open/close; Pi QR; no automatic close; confirmed manual deposit/pickup; no browser camera. All GPIO/camera were simulated.')


if __name__ == '__main__':
    main()
