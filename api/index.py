"""Vercel entry point (Python runtime). Vercel serves the WSGI object named `app`."""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# Vercel's filesystem is read-only except /tmp and is not shared between instances.
# Without DATABASE_URL this runs as a DEMONSTRATION ONLY: data is rebuilt from the seed
# on each cold start and teacher records are NOT durable.
os.environ.setdefault('ELT_DB', os.path.join(tempfile.gettempdir(), 'elt.db'))
from app import create_app
app = create_app(demo=os.environ.get('ELT_DEMO', '1') == '1')
