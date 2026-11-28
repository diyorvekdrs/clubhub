# ClubHub

Event registration and check-in platform for university student clubs.
Students browse and register for club events; organisers manage their own
club's events and check attendees in with a QR ticket; admins manage users,
clubs and categories.

UDE5007CM Web Development coursework · Python, Flask, Jinja2, PostgreSQL, Bootstrap.

## Status

| Part | State |
|---|---|
| Project structure, config, security headers, rate limiting, error handling | Done |
| Database schema (7 tables) and seed data | Done |
| Registration, login, logout (hashed passwords, sessions, CSRF) | Done |
| Home page listing upcoming events | Done |
| Event CRUD (pages + REST API), registrations, organiser ownership checks | Next |
| Event detail page with live seat counter (fetch) | Next |
| Organiser dashboard with attendance chart, admin pages | Planned |
| QR tickets and check-in | Stretch goal |

## Run it locally

Needs Python 3.11+ and PostgreSQL 14+.

```bash
python -m venv venv
venv\Scripts\activate            # Mac/Linux: source venv/bin/activate
pip install -r requirements.txt

# create two databases in psql or pgAdmin: clubhub and clubhub_test
copy .env.example .env           # Mac/Linux: cp .env.example .env  -> then edit it

flask --app wsgi init-db         # creates the tables (asks before wiping)
flask --app wsgi seed-db         # adds sample data
flask --app wsgi run --debug     # http://127.0.0.1:5000
```

Demo accounts (password for all: `Password123`):

| Role | Email |
|---|---|
| Admin | admin@example.com |
| Organiser (Coding Club, Football Club) | javlon@example.com |
| Organiser (Coding Club) | dilnoza@example.com |
| Organiser (Debate, Photography) | madina@example.com |
| Attendee | aziz@example.com |

## Tests

```bash
pytest -v
```

Uses `TEST_DATABASE_URL` and rebuilds that database before every test.
26 tests cover functional behaviour, input validation, security (generic login
errors, SQL injection, CSRF, rate limiting, open redirects, headers) and
database constraints.

## Deploy (Render + Neon)

Render's free PostgreSQL is deleted 30 days after creation, which is before
the viva, so the database is hosted on Neon instead.

1. **Neon**: create a project, copy the connection string (it ends in
   `?sslmode=require`). Run the schema and seed against it once from your
   laptop:
   ```bash
   set DATABASE_URL=<neon url>          # Mac/Linux: export DATABASE_URL=<neon url>
   flask --app wsgi init-db
   flask --app wsgi seed-db
   ```
2. **Render**: New > Blueprint > select this repo. `render.yaml` sets the
   build and start commands. Paste the Neon URL when asked for `DATABASE_URL`.
3. Open `https://<your-app>.onrender.com/api/health`. It should return
   `{"database": true, "status": "ok"}`.

The free web service sleeps after 15 minutes without traffic and takes about
a minute to wake. Open the site a few minutes before the demo.

## API (so far)

| Method | URI | Auth | Success | Errors |
|---|---|---|---|---|
| GET | `/api/health` | none | 200 | 503 if the database is down |
| GET | `/api/me` | logged in | 200 | 401 |

Page routes: `GET /`, `GET|POST /auth/register`, `GET|POST /auth/login`, `POST /auth/logout`.

## Project structure

```
app/
  __init__.py      app factory: config, extensions, CSP, blueprints, CLI commands
  db.py            psycopg connection pool and query helpers (parameterised SQL)
  models.py        User model for Flask-Login
  middleware.py    before_request / after_request hooks (request id, logging, cache headers)
  errors.py        JSON errors for /api, HTML error pages elsewhere
  extensions.py    LoginManager, CSRFProtect, Limiter, Talisman
  main.py          public pages
  auth/            register, login, logout, @role_required
  api/             JSON REST API
  templates/       Jinja2 templates (base.html is the shared layout)
  static/          CSS and JavaScript
db/
  schema.sql       tables, keys, constraints, indexes, trigger
  seed.py          sample data
tests/             pytest suite
docs/              design notes and development log
config.py          settings per environment, read from environment variables
wsgi.py            entry point for Gunicorn
render.yaml        Render deployment settings
```
