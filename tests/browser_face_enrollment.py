"""Only runs against explicitly marked fake biometric/camera/Firebase fixture."""
import base64
import io
import json
import urllib.request
from PIL import Image
from websockets.sync.client import connect
from browser_smoke import FirefoxBrowser, OUT

URL='http://127.0.0.1:8001'
with urllib.request.urlopen(URL+'/api/health') as r:
    assert r.headers.get('X-LockerHub-Face-QA') == 'fake'
stream=io.BytesIO();Image.new('RGB',(64,64)).save(stream,format='PNG')
photo=base64.b64encode(stream.getvalue()).decode()
with connect('ws://127.0.0.1:9223/session',max_size=30_000_000) as socket:
    b=FirefoxBrowser(socket);b.call('Runtime.enable');b.call('Page.enable')
    b.call('Page.navigate',{'url':URL});b.wait('document.querySelector("#station-form") !== null')
    b.click('[data-action=login]');b.fill('#email','resident@example.com');b.fill('#password','qa-only')
    b.js('document.querySelector("#login-form").requestSubmit()')
    b.wait('document.querySelector("#main[data-page=overview] .orders-panel") !== null && !document.querySelector("#modal").open')
    b.click('#navigation [href="#account"]')
    b.wait('document.querySelector("#main[data-page=account]") !== null')
    b.click('[data-action=face-profile]');b.wait('document.querySelector("#face-photo") !== null')
    assert b.js('document.querySelector("#modal").innerText.includes("Chưa có mẫu")')
    b.click('[data-action=face-upload]');assert b.js('document.querySelector("#face-error").innerText.includes("đồng ý")')
    b.js(f'''(()=>{{const bytes=Uint8Array.from(atob({json.dumps(photo)}),c=>c.charCodeAt(0));const dt=new DataTransfer();dt.items.add(new File([bytes],'portrait.png',{{type:'image/png'}}));const field=document.querySelector('#face-photo');field.files=dt.files;field.dispatchEvent(new Event('change',{{bubbles:true}}));}})()''')
    b.wait('!document.querySelector("#face-preview").hidden && document.querySelector("#face-preview").naturalWidth>0')
    for width in (320,390,768,1440):b.size(width)
    OUT.mkdir(exist_ok=True);b.size(390,844);b.screenshot('face-enrollment-mobile.png')
    b.click('#face-consent');b.click('[data-action=face-upload]');b.wait('!document.querySelector("#modal").open')
    b.click('[data-action=face-profile]');b.wait('document.querySelector("#modal").innerText.includes("Đã có mẫu")')
    b.click('#face-consent')
    b.js(f'''(()=>{{
      const image=Uint8Array.from(atob({json.dumps(photo)}),c=>c.charCodeAt(0));
      window.fakeFaceTrackStopped=false;
      const fakeStream={{getTracks:()=>[{{stop:()=>window.fakeFaceTrackStopped=true}}]}};
      Object.defineProperty(navigator,'mediaDevices',{{configurable:true,value:{{getUserMedia:async constraints=>{{window.faceCameraConstraints=constraints;return fakeStream;}}}}}});
      const video=document.querySelector('#face-device-video');
      Object.defineProperty(video,'srcObject',{{configurable:true,get(){{return this._fakeStream}},set(value){{this._fakeStream=value}}}});
      Object.defineProperty(video,'videoWidth',{{configurable:true,value:64}});
      Object.defineProperty(video,'videoHeight',{{configurable:true,value:64}});
      video.play=()=>Promise.resolve();
      HTMLCanvasElement.prototype.getContext=()=>({{drawImage(){{}}}});
      HTMLCanvasElement.prototype.toBlob=function(callback){{callback(new Blob([image],{{type:'image/png'}}));}};
    }})()''')
    b.click('[data-action=face-device-camera]')
    b.wait('!document.querySelector("#face-device-video").hidden && !document.querySelector("[data-action=face-device-capture]").hidden')
    assert b.js('window.faceCameraConstraints.video.facingMode.ideal') == 'user'
    b.click('[data-action=face-device-capture]')
    b.wait('!document.querySelector("#modal").open && window.fakeFaceTrackStopped')
    b.click('[data-action=face-profile]');b.wait('document.querySelector("#modal").innerText.includes("Đã có mẫu")')
    b.click('#face-consent');b.click('[data-action=face-capture]');b.wait('!document.querySelector("#modal").open')
    assert not b.errors,b.errors
    result='PASS: resident photo upload/consent, device camera permission/capture/track cleanup, direct Pi camera capture, responsive 320/390/768/1440. Camera, face detector and Firebase Auth simulated.'
    print(result);(OUT/'face-enrollment-browser-results.txt').write_text(result+'\n')
