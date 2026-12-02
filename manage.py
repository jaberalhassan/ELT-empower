"""Administration commands for a real pilot instance (no demo accounts).
  ELT_DEMO=0 ELT_DB=/path/pilot.db ELT_SECRET=... python manage.py init
  python manage.py create-user admin you@example.org "Your Name" [--role admin|trainer]
  python manage.py invites 15
Passwords are read from the terminal (never from arguments)."""
import os, sys, getpass, secrets
os.environ.setdefault('ELT_DEMO', '0')
from werkzeug.security import generate_password_hash
from app import create_app
from core import db


def main(argv):
    if len(argv) < 2 or argv[1] not in ('init', 'create-user', 'invites'):
        print(__doc__); return 2
    app = create_app(demo=os.environ.get('ELT_DEMO') == '1')
    conn = db.connect(app.config['DB_PATH'])
    if argv[1] == 'init':
        n = conn.execute('SELECT COUNT(*) FROM chunks').fetchone()[0]
        print(f'Database ready at {app.config["DB_PATH"]}: {n} content passages. Content stays in "draft" until a trainer approves it in Review.')
    elif argv[1] == 'create-user':
        role, email, name = argv[2], argv[3].lower(), argv[4]
        if role not in ('admin', 'trainer'): print('role must be admin or trainer'); return 2
        pw = getpass.getpass('Password (10+ chars): ')
        if len(pw) < 10: print('Too short'); return 2
        org = conn.execute("SELECT id FROM organizations WHERE kind='institute' AND is_demo=0").fetchone()
        oid = org['id'] if org else conn.execute("INSERT INTO organizations(name,kind,is_demo) VALUES('Pilot administration','institute',0)").lastrowid
        conn.execute('INSERT INTO users(email,name,pw_hash,role,org_id,is_demo,created_at) VALUES(?,?,?,?,?,0,?)', (email, name, generate_password_hash(pw), role, oid, db.now())); conn.commit(); print('Created', role, email)
    else:
        n = int(argv[2]) if len(argv) > 2 else 15
        for _ in range(n):
            code = secrets.token_hex(3).upper(); conn.execute('INSERT INTO ep_invites(code,created_at) VALUES(?,?)', (code, db.now())); print(code)
        conn.commit()
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
