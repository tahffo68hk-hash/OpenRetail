"""Behavioral locks for rules previously stated only in documentation."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import visitor
from openretail.config import Settings
from openretail.main import create_app
from scripts.check_tree import problems

KEYS = dict(admin_key='A' * 40, integration_key='I' * 40, app_secret='S' * 40)


def _staging(path):
    return Settings(db_path=str(path), app_mode='staging', mock_payments=False,
                    payment_provider='disabled', admin_password_hash='not-a-real-login-hash',
                    trusted_proxy_tls=True, public_base_url='https://shop.example.invalid',
                    live_door_enabled=False, **KEYS)


def test_tree_contract():
    assert problems() == []


def test_no_refund_surface():
    root = Path(__file__).resolve().parents[1] / 'openretail'
    source = '\n'.join(path.read_text(encoding='utf-8') for path in root.glob('*.py'))
    assert 'def refund' not in source
    assert '/refund' not in source


def test_legacy_admin_key_disabled_outside_demo(tmp_path):
    with TestClient(create_app(_staging(tmp_path / 'stage.sqlite3'))) as client:
        assert client.get('/api/admin/orders', headers={'X-Admin-Key': 'A' * 40}).status_code == 401
        health = client.get('/api/health').json()
        assert health['real_door'] is False
        assert health['unattended_ready'] is False
        store = client.get('/api/public/store').json()
        assert store['door'] == 'SIMULATED_ONLY'
        assert store['unattended_approved'] is False


def test_payment_and_person_event_do_not_open_a_door(client, admin_header, integration_header):
    auth = visitor(client)
    product = client.get('/api/products').json()[0]
    order = client.post('/api/orders', headers=auth, json={
        'request_id': 'door-not-for-sale',
        'lines': [{'product_id': product['id'], 'quantity': 1}],
    }).json()
    paid = client.post('/api/payments/mock-confirm', headers=auth, json={'order_id': order['id']})
    assert paid.status_code == 200 and paid.json()['status'] == 'PAID'
    assert client.put('/api/admin/mode', headers=admin_header, json={'mode': 'UNATTENDED'}).status_code == 200
    before = client.get('/api/admin/overview', headers=admin_header).json()['door_events']
    event = {'type': 'new', 'after': {'id': 'person-after-pay', 'label': 'person', 'camera': 'exit'}}
    posted = client.post('/api/integrations/frigate-event', headers=integration_header, json=event)
    assert posted.status_code == 200 and posted.json()['theft_detected'] is False
    door = client.post('/api/door/open', headers=auth)
    assert door.status_code == 200
    body = door.json()
    assert body['physical_door_opened'] is False
    assert body['result'] == 'SIMULATED'
    after = client.get('/api/admin/overview', headers=admin_header).json()['door_events']
    assert after == before + 1
    rows = client.get('/api/admin/events', headers=admin_header).json()['door']
    assert rows and all(row['result'] == 'SIMULATED' for row in rows)


def test_live_door_still_fails_closed(tmp_path):
    with pytest.raises(RuntimeError, match='LIVE_DOOR_ENABLED'):
        create_app(Settings(db_path=str(tmp_path / 'door.sqlite3'), app_mode='demo',
                            mock_payments=True, live_door_enabled=True, **KEYS))
