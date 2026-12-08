"""A minimal service: shared sign-in, account-scoped data and protected forms."""
from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3

from dodo.web import (WebApplication, current_user, redirect, render_template,
                      request, require_login, url_for, verify_form_token)

app = WebApplication(__name__)
app.config['MAX_CONTENT_LENGTH'] = 256 * 1024
DATABASE = Path(app.instance_path) / 'notes.sqlite3'


@contextmanager
def database():
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DATABASE)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute('CREATE TABLE IF NOT EXISTS notes (account_id INTEGER PRIMARY KEY, body TEXT NOT NULL)')
        yield db


@app.get('/')
@require_login
def index():
    with database() as db:
        row = db.execute('SELECT body FROM notes WHERE account_id=?', (current_user.id,)).fetchone()
    return render_template('index.html', note=row['body'] if row else '', error='')


@app.post('/')
@require_login
def save():
    verify_form_token()
    note = request.form.get('note', '')
    if len(note) > 10_000:
        return render_template('index.html', note=note, error='Use at most 10,000 characters.'), 400
    with database() as db:
        db.execute('INSERT INTO notes(account_id,body) VALUES (?,?) '
                   'ON CONFLICT(account_id) DO UPDATE SET body=excluded.body', (current_user.id, note))
    return redirect(url_for('index'), 303)
