"""Admin CRUD authorization and inventory consistency, no GPIO or real Firebase."""
import copy
from types import SimpleNamespace
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from gateway.server import create_app
from gateway.settings import Settings
from gateway.store import MemoryStore, FirestoreStore
from gateway.hardware import SimulatedHardware
from gateway.faces import DemoFaces
from gateway.privacy import DataProtection

@pytest.fixture
def client():
    with TestClient(create_app(Settings(mode='demo')),base_url='http://127.0.0.1:8000',client=('127.0.0.1',1234)) as c:
        yield c

def login(c,role):
    return {'Authorization':'Bearer '+c.post('/api/demo/login',json={'role':role}).json()['token']}

def version(c,headers,code):
    return c.get('/api/admin/orders/'+code,headers=headers).json()['order']['updatedAt']

def test_admin_create_read_edit_delete_and_audit(client):
    h=login(client,'admin')
    payload={'code':' admin_001 ', 'recipient':'demo-resident','note':'Deliver after 6'}
    result=client.post('/api/admin/orders',headers=h,json=payload)
    assert result.status_code==201
    order=result.json();assert order['code']=='ADMIN_001' and order['status']=='waiting'
    assert order['uid']=='demo-resident' and order['apt']=='A-0601'
    assert client.get('/api/admin/orders',headers=h).json()['orders']
    detail=client.get('/api/admin/orders/ADMIN_001',headers=h).json()
    assert detail['slot'] is None and 'ticketHash' not in str(detail)
    edited=client.patch('/api/admin/orders/ADMIN_001',headers=h,json={'recipient':'demo-other','note':'new','version':order['updatedAt']})
    assert edited.status_code==200 and edited.json()['apt']=='B-1202'
    deleted=client.request('DELETE','/api/admin/orders/ADMIN_001',headers=h,json={'version':edited.json()['updatedAt']})
    assert deleted.status_code==200
    assert client.get('/api/admin/orders/ADMIN_001',headers=h).status_code==404
    events=client.app.state.service.store.events()[:3]
    assert all(e['actorUid']=='demo-admin' for e in events)
    assert any('xóa' in e['text'] for e in events)

@pytest.mark.parametrize('role',[None,'resident'])
def test_non_admin_cannot_crud_orders(client,role):
    h=login(client,role) if role else {}
    expected=403 if role else 401
    assert client.get('/api/admin/orders',headers=h).status_code==expected
    assert client.get('/api/admin/orders/VN1001',headers=h).status_code==expected
    assert client.post('/api/admin/orders',headers=h,json={'code':'NO001','recipient':'demo-resident'}).status_code==expected
    assert client.patch('/api/admin/orders/VN1001',headers=h,json={'recipient':'demo-other','version':'x'}).status_code==expected
    assert client.request('DELETE','/api/admin/orders/VN1001',headers=h,json={'version':'x'}).status_code==expected
    assert client.post('/api/admin/orders/VN1001/reconcile',headers=h,json={
        'outcome':'waiting','version':'x','reason':'Đã kiểm tra ngăn','physically_checked':True
    }).status_code==expected


def test_invalid_recipient_duplicate_and_stale_changes_do_not_write(client):
    h=login(client,'admin')
    assert client.post('/api/admin/orders',headers=h,json={'code':'NEW001','recipient':'unknown'}).status_code==422
    assert client.post('/api/admin/orders',headers=h,json={'code':'VN1001','recipient':'demo-resident'}).status_code==409
    v=version(client,h,'VN1001')
    assert client.patch('/api/admin/orders/VN1001',headers=h,json={'recipient':'demo-other','version':v}).status_code==200
    assert client.patch('/api/admin/orders/VN1001',headers=h,json={'recipient':'demo-resident','version':v}).status_code==409
    assert client.request('DELETE','/api/admin/orders/VN1001',headers=h,json={'version':v}).status_code==409
    assert client.app.state.service.store.order('VN1001')['uid']=='demo-other'


def test_active_stored_and_inconsistent_slot_link_prevent_changes(client):
    h=login(client,'admin');store=client.app.state.service.store
    for code in ('GHN240810','SPX882194'):
        v=version(client,h,code)
        assert client.patch('/api/admin/orders/'+code,headers=h,json={'recipient':'demo-resident','version':v}).status_code==409
        assert client.request('DELETE','/api/admin/orders/'+code,headers=h,json={'version':v}).status_code==409
    store.reserve('VN1001',1,'deposit','ticket-digest')
    v=version(client,h,'VN1001')
    assert client.request('DELETE','/api/admin/orders/VN1001',headers=h,json={'version':v}).status_code==409
    # Even an inconsistent "waiting" order must not lose its pending slot link.
    store._orders['VN1001']['status']='waiting'
    assert client.patch('/api/admin/orders/VN1001',headers=h,json={'recipient':'demo-other','version':v}).status_code==409


def test_admin_reconciles_stuck_pickup_after_physical_check(client):
    h=login(client,'admin');store=client.app.state.service.store
    store.reserve('GHN240810',0,'pickup','pickup-ticket')
    v=version(client,h,'GHN240810')
    url='/api/admin/orders/GHN240810/reconcile'
    payload={'outcome':'empty','version':v,'reason':'Đã kiểm tra trực tiếp ngăn 01','physically_checked':False}
    assert client.post(url,headers=h,json=payload).status_code==422
    assert store.order('GHN240810')['status']=='pickup'
    payload.update(physically_checked=True,outcome='waiting')
    assert client.post(url,headers=h,json=payload).status_code==422
    payload['outcome']='empty'
    result=client.post(url,headers=h,json=payload)
    assert result.status_code==200 and result.json()['status']=='done'
    assert store.slots()[0]['code'] is None and store.slots()[0]['phase'] is None
    event=store.events()[0]
    assert 'ĐỐI SOÁT' in event['text'] and event['actorUid']=='demo-admin'
    # Once the slot link is safely removed, ordinary deletion is allowed.
    v=result.json()['updatedAt']
    assert client.request('DELETE','/api/admin/orders/GHN240810',headers=h,json={'version':v}).status_code==200


def test_admin_can_restore_stuck_pickup_without_freeing_locker(client):
    h=login(client,'admin');store=client.app.state.service.store
    store.reserve('GHN240810',0,'pickup','pickup-ticket')
    payload={'outcome':'stored','version':store.order('GHN240810')['updatedAt'],
             'reason':'Kiện vẫn còn trong ngăn 01','physically_checked':True}
    result=client.post('/api/admin/orders/GHN240810/reconcile',headers=h,json=payload)
    assert result.status_code==200 and result.json()['status']=='stored'
    slot=store.slots()[0]
    assert slot['code']=='GHN240810' and slot['phase'] is None and slot['pending'] is None
    assert client.request('DELETE','/api/admin/orders/GHN240810',headers=h,
                          json={'version':result.json()['updatedAt']}).status_code==409


def test_owner_change_updates_resident_scope_and_done_only_allows_notes(client):
    h=login(client,'admin');r=login(client,'resident')
    v=version(client,h,'VN1001')
    client.patch('/api/admin/orders/VN1001',headers=h,json={'recipient':'demo-other','version':v})
    assert 'VN1001' not in [o['code'] for o in client.get('/api/state',headers=r).json()['orders']]
    v=version(client,h,'JNT771209')
    assert client.patch('/api/admin/orders/JNT771209',headers=h,json={'recipient':'demo-other','note':'x','version':v}).status_code==409
    assert client.patch('/api/admin/orders/JNT771209',headers=h,json={'recipient':'demo-resident','note':'received','version':v}).status_code==200


def test_production_resident_resolved_from_auth_claims_not_request(monkeypatch):
    from firebase_admin import auth
    monkeypatch.setattr(auth,'verify_id_token',lambda *a,**k:dict(uid='admin-uid',role='admin',locker='LH-01'))
    user=SimpleNamespace(uid='real-resident',disabled=False,custom_claims=dict(role='resident',apt='C08',locker='LH-01'))
    monkeypatch.setattr(auth,'get_user_by_email',lambda value:user)
    settings=Settings(mode='production');store=MemoryStore()
    with TestClient(create_app(settings,store,SimulatedHardware(settings,store.slots()),DemoFaces())) as c:
        h={'Authorization':'Bearer fake'}
        result=c.post('/api/admin/orders',headers=h,json={'code':'REAL001','recipient':'a@example.com','apt':'spoof'})
        assert result.status_code==201 and result.json()['apt']=='C08'
        user.disabled=True
        assert c.post('/api/admin/orders',headers=h,json={'code':'REAL002','recipient':'a@example.com'}).status_code==422
        user.disabled=False;user.custom_claims['locker']='other'
        assert c.post('/api/admin/orders',headers=h,json={'code':'REAL003','recipient':'a@example.com'}).status_code==422


@pytest.mark.parametrize('protected', [False, True])
def test_firestore_deletion_and_audit_share_transaction(protected):
    """Exercise the actual FirestoreStore writer against an in-process SDK stand-in."""
    initial=MemoryStore();docs={'orders/VN1001':initial.order('VN1001')}
    docs.update({'slots/'+str(s['id']):s for s in initial.slots()})
    writes=[]
    class Ref:
        def __init__(self,path=''):self.path=path
        def collection(self,name):return Ref(self.path+name+'/')
        def document(self,name=None):return Ref(self.path+(name or 'new-event'))
        def get(self,**kwargs):return SimpleNamespace(exists=self.path in docs,to_dict=lambda:copy.deepcopy(docs.get(self.path)))
    class Transaction:
        def set(self,ref,data):writes.append(('set',ref.path,data))
        def delete(self,ref):writes.append(('delete',ref.path))
    tx=Transaction();store=FirestoreStore.__new__(FirestoreStore)
    store.protection=DataProtection(Fernet.generate_key()) if protected else None
    store.root=Ref();store.db=SimpleNamespace(transaction=lambda:tx)
    store.fs=SimpleNamespace(transactional=lambda fn:fn,SERVER_TIMESTAMP='SERVER_TIMESTAMP')
    store.admin_delete('VN1001',docs['orders/VN1001']['updatedAt'],'admin-real')
    assert ('delete','orders/VN1001') in writes
    event=next(w[2] for w in writes if w[0]=='set' and w[1].startswith('events/'))
    if protected:
        assert set(event) == {'sealed', 'at'}
        event = store.protection.unwrap(event)
    assert event['uid']=='demo-resident' and event['actorUid']=='admin-real'
    assert not any(w[1].startswith('slots/') for w in writes)
