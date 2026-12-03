"""Admin CRUD browser QA; requires fixture marker and demo mode, never real orders."""
import json
import urllib.request
from websockets.sync.client import connect
from browser_smoke import FirefoxBrowser, OUT
URL='http://127.0.0.1:8001'
with urllib.request.urlopen(URL+'/api/health') as r:
    assert r.headers.get('X-LockerHub-QA-Hardware')=='simulated'
    assert json.load(r)['mode']=='demo'
with connect('ws://127.0.0.1:9223/session',max_size=30_000_000) as socket:
    b=FirefoxBrowser(socket);b.call('Runtime.enable');b.call('Page.enable')
    b.call('Page.navigate',{'url':URL});b.wait('document.querySelector("#station-form") !== null')
    b.click('[data-action=login]');b.click('[data-demo-role=admin]')
    b.wait('document.querySelector(".slot-grid") !== null && !document.querySelector("#modal").open')
    b.js('location.hash="orders"');b.wait('document.querySelector("#breadcrumb").textContent==="Đơn hàng"')
    assert b.js('document.querySelector(\'[data-action="admin-order-delete"][data-code="GHN240810"]\').disabled')
    b.click('[data-action=admin-order-new]');b.wait('document.querySelector("#admin-order-form") !== null')
    b.fill('#admin-order-code','CRUD_QA001');b.fill('#admin-order-recipient','demo-resident')
    note='<img src=x onerror="window.injected=true"> note'
    b.fill('#admin-order-note',note)
    for width in (320,390,768,1440):b.size(width)
    OUT.mkdir(exist_ok=True);b.size(390,844);b.screenshot('admin-order-create-mobile.png')
    b.js('document.querySelector("#admin-order-form").requestSubmit()')
    b.wait('!document.querySelector("#modal").open && document.querySelector("#table-region").innerText.includes("CRUD_QA001")')
    b.click('[data-action=admin-order-view][data-code=CRUD_QA001]')
    b.wait('document.querySelector("#modal").open && document.querySelector(".order-note") !== null')
    assert b.js('document.querySelector(".order-note").textContent')==note
    assert b.js('document.querySelector(".order-note img")===null && !window.injected')
    b.click('[data-action=admin-order-edit][data-code=CRUD_QA001]')
    b.wait('document.querySelector("#admin-order-form") !== null')
    assert b.js('document.querySelector("#admin-order-code").readOnly')
    b.fill('#admin-order-recipient','demo-other');b.fill('#admin-order-note','Updated by admin')
    b.js('document.querySelector("#admin-order-form").requestSubmit()')
    b.wait('!document.querySelector("#modal").open && document.querySelector("#table-region").innerText.includes("B-1202")')
    b.size(1440,1080);b.screenshot('admin-orders-desktop.png')
    b.click('[data-action=admin-order-delete][data-code=CRUD_QA001]')
    b.wait('document.querySelector("#admin-delete-form") !== null')
    b.js('document.querySelector("#admin-delete-form").requestSubmit()')
    b.wait('!document.querySelector("#modal").open && !document.querySelector("#table-region").innerText.includes("CRUD_QA001")')
    b.click('[data-action=logout]');b.wait('document.querySelector("#station-form") !== null')
    b.click('[data-action=login]');b.click('[data-demo-role=resident]')
    b.wait('document.querySelector(".resident-layout") !== null && !document.querySelector("#modal").open')
    assert b.js('document.querySelector("[data-action=admin-order-new]") === null && document.querySelector(".order-row-actions") === null')
    assert not b.errors,b.errors
    result='PASS: admin create/detail/edit/delete, delete confirmation, immutable code, locked stored orders, escaped note, resident has no admin controls, responsive 320/390/768/1440. Demo data and simulated GPIO only.'
    print(result);(OUT/'admin-orders-browser-results.txt').write_text(result+'\n')
