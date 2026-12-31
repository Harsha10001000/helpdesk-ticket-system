import os, tempfile
os.environ['HELPDESK_DB'] = tempfile.mktemp(suffix='.db')
import app as helpdesk

client = helpdesk.app.test_client()

def login(u,p):
    return client.post('/login', data={'username':u,'password':p}, follow_redirects=True)

def test_login_and_ticket_flow():
    assert b'Login' in client.get('/login').data
    assert b'Dashboard' in login('user','user123').data
    r = client.post('/new', data={'title':'Printer not working','description':'Reception printer offline','category':'Printer','priority':'High','asset_tag':'PR-001'}, follow_redirects=True)
    assert b'Printer not working' in r.data
    assert b'High' in r.data

def test_staff_api_and_status():
    login('tech','tech123')
    data = client.get('/api/tickets').get_json()
    assert len(data) == 1
    tid = data[0]['id']
    client.post(f'/ticket/{tid}', data={'status':'Resolved','assignee':'tech','comment':'Restarted print spooler'})
    assert client.get('/api/stats').get_json()['open'] == 0

def test_requester_cannot_use_staff_api():
    login('user','user123')
    assert client.get('/api/tickets').status_code == 403
