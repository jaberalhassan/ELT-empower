import os, sys, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import create_app


@pytest.fixture(scope='module')
def app(tmp_path_factory):
    d = tmp_path_factory.mktemp('db')
    a = create_app(db_path=str(d / 't.db')); a.config['TESTING'] = True
    return a


def login(app, email):
    c = app.test_client(); c.post('/login', data={'email': email, 'password': 'demo1234'}); return c


def csrf(c):
    with c.session_transaction() as s:
        return s['csrf']


def onboard(app, c):
    c.post('/consent', data={'_csrf': csrf(c), 'stage': 'ابتدائي', 'subject': 'اللغة الإنجليزية', 'grade': '3', 'experience': '3-7', 'priority': 'feedback', 'agree': '1'})
