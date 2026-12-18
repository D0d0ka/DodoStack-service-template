# Developing a DodoStack service: instructions for agents

Use this guide when building a new service from this template or extending an
existing service. Deliver a working DodoStack integration with isolated user
data, local assets, declared persistent storage, and a verified upgrade path.

## 1. Read the host project before making changes

When working inside DodoStack, read its root `AGENTS.md` and any instructions
inside the service directory. Preserve unrelated changes, including local edits
in the `DodoStack-service-template/` Git submodule. Do not commit or publish unless
the user requests it.

For a standalone service repository, consult the target DodoStack checkout or
[DodoStack source](https://github.com/D0d0ka/DodoStack) for the current host APIs.
The host provides `dodo`; do not copy it into the service or invent replacement
authentication. Start with these files in that checkout:

- `dodo/services.py`: manifest validation, discovery, and entrypoint loading.
- `dodo/web.py`: routed applications, templates, shared identity, CSRF, and admin tabs.
- `dodo/auth.py`: shared accounts and service-specific permissions.
- `dodo/servicestore.py`: installation, source selection, and update constraints.
- `dodo/cleanup.py`: the standalone cleanup interface.
- `dodo/storage.py` and `dodo/pagination.py`: transactional SQLite storage and
  bounded pagination for account-scoped lists.
- This template's `app.py`, `templates/index.html`, and `cleanup.py`: a working example.

## 2. Choose the service layout and identity

For a new repository, copy the template's service files into the repository root.
For a manual installation, place them in `services/<package>/` in DodoStack.
Copy source only: exclude `.git`, `.env`, databases, uploads, caches, and local
runtime files. Keep the original template intact unless changing it is the task.

```text
service.json
app.py
cleanup.py
requirements.txt          # optional additional dependencies
templates/
    index.html
static/
    logo.png
    style.css
instance/                 # generated locally; never commit
```

Only immediate subdirectories of `services/` containing `service.json` are
discovered. `builtin/` contains installable bundled source; the template itself
is not activated. No central service list needs editing. Restart after a manual
installation or manifest change.

Use relative imports for service modules, such as `from .models import Note`.
The loader imports the service as `services.<package>`. Do not hard-code that
package name: Git installations derive it from the manifest ID, replacing
hyphens with underscores and prefixing a leading digit with `service_`.

## 3. Define the manifest

Adapt the supplied `service.json` rather than adding fields the host does not
recognize. For example:

```json
{
  "id": "example",
  "name": "Example Notes",
  "description": "A private notebook for your DodoStack account.",
  "entrypoint": "app:app",
  "logo": "static/logo.png",
  "search_aliases": ["notes", "notebook"],
  "order": 100,
  "backup": {
    "description": "Private notes and local configuration.",
    "paths": [
      {"path": "/instance", "kind": "directory"},
      {"path": "/.env", "kind": "file"}
    ]
  }
}
```

- Choose a unique, stable lowercase DNS-label `id` of at most 63 characters.
  `stack`, `accounts`, `updates`, and `servicestore` are reserved. Keep the ID
  unchanged in future releases: it identifies the service across installations
  and backups.
- `entrypoint` uses `module:attribute` relative to the service, with the module
  present in the package. The template exports `app` from `app.py`.
- `logo` must reference an existing PNG inside the service. Put a supplied logo
  there and use its relative path.
- Set names, description, aliases, and order here so workspace cards and search
  use the same metadata.
- For administration, add a nonempty `admin_label`. Optional CLI `commands` map
  unique command names to objects containing `handler` (`module:attribute`) and
  `help`; consult the validator before adding them.

## 4. Build routes around shared authentication

Use `WebApplication(__name__)` from `dodo.web`, as the template does. Export the
application without creating databases, starting threads, or contacting external
services at import time. Do not run a separate web server from `app.py`.

Protect private views with `@require_login`. For every read, update, delete,
download, and background-job lookup, constrain access using `current_user.id`,
the shared account ID. Never accept an account ID from the browser as proof of
ownership. A service-local profile ID must first be mapped to that shared ID.
Keep list queries, counts, exports, and attachment routes within the same boundary.

Use parameterized SQL. For a record selected by URL ID, include both its ID and
the current account ID in the query. A hidden form field or an unguessable URL
does not establish ownership. Validate input lengths, types, and file limits on
the server even when the form has matching browser validation.

For state-changing browser requests, use POST (or an appropriate API mutation
method) and call `verify_form_token()` before changing data. Native forms include:

```html
<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
```

JavaScript requests can supply the token through `X-CSRFToken`. Keep GET and HEAD
free of application mutations. After successful native form submissions, use a
303 redirect to a GET route, following the template's save handler.

Leave shared login, callback, session, terms acceptance, and logout handling to
DodoStack. Do not add a separate password database or expose credentials or shared
session claims. Keep sensitive data and raw exception messages out of logs and
browser errors; use safe messages and request references for diagnostics.

## 5. Integrate navigation and administration

In templates, link home through `{{ workspace_url }}/`, render the shared
`{{ account_menu() }}`, and load `/static/account-menu.css` on the same origin.
Use `url_for()` for service routes and local assets. Preserve the service menu's
`/_auth/logout` action and service-session CSRF handling.

Keep scripts and styles in the service. Preserve template autoescaping and avoid
marking user content safe. Serve JavaScript as `text/javascript` because the host
sets `X-Content-Type-Options: nosniff`. Keep a referrer policy such as
`strict-origin` for native forms; `no-referrer` can produce `Origin: null`, which
the shared origin check rejects.

If the service needs an admin tab, declare `admin_label`, register it with
`app.admin_tab(...)`, and include all relevant endpoints or prefixes. Protect
admin handlers with `admin_only` from `dodo.web`. Where explicit checks are
needed, use `can_admin(user, service_id)` from `dodo.auth` with the shared user.
Do not grant service privileges based on the global `is_admin` flag. Apply the
same permission checks to privileged actions available on normal service pages,
and require CSRF for admin mutations.

## 6. Keep storage safe to initialize, back up, and update

Use paths derived from the service location or `app.instance_path`, not the
process's working directory. Initialize a fresh database from the current schema
and migrate existing installations without deleting user data. Add indexes to
existing databases explicitly when needed. The template uses `SQLiteStore` to
close connections, enable foreign keys, and commit or roll back transactions:

```python
from dodo.storage import SQLiteStore

store = SQLiteStore(DATABASE, migrations=(
    ('CREATE TABLE IF NOT EXISTS notes '
     '(account_id INTEGER PRIMARY KEY, body TEXT NOT NULL)',),
))

with store.transaction() as db:
    note = db.execute('SELECT body FROM notes WHERE account_id=?',
                      (current_user.id,)).fetchone()
```

Constructing the store performs no filesystem or database I/O. The first
transaction applies pending migrations under a SQLite write lock, then opens the
caller's transaction. Each inner tuple contains individual SQL statements for one
schema version; append new tuples for upgrades. Migration failures roll back both
schema changes and `PRAGMA user_version`. A newer schema raises
`SchemaVersionError` instead of allowing an older service to write to it.

The helper owns `user_version`; before adopting an existing database, match its
schema and version history. The template's first migration deliberately accepts
its old, unversioned notes table. Do not edit applied migrations or call
`commit()`, `rollback()`, `executescript()`, transaction control, or schema pragmas
inside a migration or `store.transaction()`. Use `db.execute()` for individual
statements, and consume results before the context closes the connection.
Keep ownership predicates explicit; the storage helper does not add them.

For list views, use `paginate()` with a count filtered to the current account:

```python
from dodo.pagination import paginate

with store.transaction() as db:
    total = db.execute('SELECT count(*) FROM notes WHERE account_id=?',
                       (current_user.id,)).fetchone()[0]
    paging = paginate(total, page=request.args.get('page'),
                       per_page=request.args.get('per_page'))
    notes = db.execute(
        'SELECT body FROM notes WHERE account_id=? '
        'ORDER BY account_id LIMIT ? OFFSET ?',
        (current_user.id, paging.per_page, paging.offset),
    ).fetchall()
```

`paginate()` defaults invalid query values to page 1 and 20 rows, caps page size
at `max_per_page` (100 by default), and clamps requests past the last page.
Empty results have page 1 and zero pages. `Pagination` exposes `total`, `page`,
`per_page`, `pages`, `offset`, `has_previous`, and `has_next`. Use a stable order
with a unique tie breaker for your actual list schema; filter both the count and
the rows by ownership. Fetch one page through SQL rather than loading all rows.

Keep `.env`, signing keys, databases, uploads, and caches out of Git. Declare every
persistent data/configuration root in `backup.paths`. Kinds are `file`, `directory`,
or `sqlite`, with an optional `env` mapping for configured locations. A single
leading `/` still means the service root, never the operating-system root.
Do not use `..` or overlapping declarations for a directory and its children.

These declarations also protect data during source installation and updates.
Keep runtime data separate from source. Automatic updates require a backup
declaration and preserve existing path/kind/env mappings; do not silently change
those mappings between releases. Schema migrations must account for existing
data and the fact that source rollback does not undo a database migration.

Maintain a standalone `cleanup.py` using `dodo.cleanup`, without importing the
application. Default and `--dry-run` execution must be read-only. Compaction must
not expire user records. If adding orphan-file cleanup, require complete reference
information, skip symlinks, protect active jobs, and collect only unreferenced
regular files older than 48 hours. Applying cleanup requires stopping the workspace
and standalone services first.

Use only DodoStack's `data.py create_backup` and `data.py restore_backup` for offline
backup/restore. Both require stopping all services. Exercise restore in a temporary
installation; never test it against personal data. Backups contain secrets and
are not encrypted.

## 7. Run and distribute the service

Run commands from the DodoStack repository root using its virtual environment:

```sh
.venv/bin/python -m pip install -r requirements.txt
# Only if the service declares additional dependencies:
.venv/bin/python -m pip install -r services/your_package/requirements.txt
.venv/bin/python server.py
```

Use the normal workspace card and configured service hostname to exercise the
service. With the default local configuration, the template uses
`example.localhost` on the workspace listener's port. Check host configuration
if localhost access has been disabled or a proxy is in use.

For Service Store distribution, publish an HTTPS Git repository with `service.json`
at its root and relative service imports. Optional `requirements.txt` dependencies
install into the host environment, so keep them compatible with the host.
Document required configuration and external executables. Installation and updates
are owner actions; the store handles maintenance, dependency installation, and
restart. Do not require `.git` at runtime: the store removes it after staging.
Disabling and re-enabling a service must preserve its source and personal data.

## 8. Verify before handing over

Use isolated temporary databases and files. Test through normal workspace and
service HTTP routes rather than only calling handlers directly. Verify:

- Signed-out requests cannot access private views, APIs, or files.
- Two accounts cannot read or change each other's records, attachments, or jobs.
- Missing/invalid CSRF tokens reject mutations without changing data.
- User text is escaped, invalid input is rejected, and successful forms redirect.
- Fresh startup, repeated startup, and migration from the previous schema work.
- Local assets, workspace navigation, and any admin permission boundary work.
- Disable/enable, an update from the previous release, and offline backup/restore
  preserve temporary user data where those workflows are affected.

The host repository provides isolated template and manifest regressions:

```sh
.venv/bin/python -m unittest checks.test_service_template -v
.venv/bin/python -m unittest checks.test_service_helpers -v
.venv/bin/python -m unittest discover -s checks -p test_service_discovery.py -v
```

These test the supplied template and host discovery. Add targeted isolated checks
for the new service's behavior; the template tests alone do not validate a renamed
or independently developed service. Run relevant store/backup regressions when
changing those integration contracts. Never initialize personal stores for tests.

In the handoff, state what the service does, which files changed, how to run it,
which checks passed, and any remaining limitations. Update the service README with
its configuration and operating instructions. Record newly discovered host
development constraints in the host `AGENTS.md` when working in that repository.
