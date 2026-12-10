# ClubHub

Event registration and check-in platform for university student clubs.
Students browse and register for club events and get a QR ticket; organisers
manage their own club's events and check attendees in at the door by scanning
the ticket; admins can manage the events of every club.

UDE5007CM Web Development coursework | Python, Flask, Jinja2, PostgreSQL, Bootstrap.

**Live:** https://clubhub-nqwr.onrender.com | health check: https://clubhub-nqwr.onrender.com/api/health

## Status

| Part | State |
|---|---|
| Project structure, config, security headers, rate limiting, error handling | Done |
| Database schema (7 tables) and seed data | Done |
| Registration, login, logout (hashed passwords, sessions, CSRF) | Done |
| Home page with search and category filter | Done |
| Event CRUD (pages + REST API), organiser ownership checks | Done |
| Register / cancel with live seat counter (fetch), overbooking protection | Done |
| Deployment to Render (Frankfurt) + Neon Postgres 18 (Frankfurt) | Done |
| QR tickets on My events | Done |
| Door check-in for organisers (camera scan or typed code) | Done |
| Redesign: category covers, new layout, mobile check at 375px | Done |
| Form hints on login and sign-up, category suggestion on the event form | Done |
| Organiser dashboard with attendance chart, admin pages for users, clubs and categories | Planned |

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
56 tests cover functional behaviour, input validation, security (generic login
errors, SQL injection, CSRF, rate limiting, open redirects, headers, XSS,
ownership checks), database constraints, a concurrent last-seat race, the QR
ticket and door check-in. One test (Gunicorn worker fork) only runs on Linux,
so Windows shows 55 passed and 1 skipped.

## Deploy (Render + Neon)

Render's free PostgreSQL is deleted 30 days after creation, which is before
the viva, so the database is hosted on Neon instead.

1. **Neon**: create a project in `aws-eu-central-1` (Frankfurt) with a
   `clubhub` and a `clubhub_test` database (`neonctl projects create`,
   `neonctl databases create`). Copy the connection string (it ends in
   `?sslmode=require`). Run the schema and seed against it once from your
   laptop:
   ```bash
   set DATABASE_URL=<neon url>          # Mac/Linux: export DATABASE_URL=<neon url>
   flask --app wsgi init-db
   flask --app wsgi seed-db
   ```
2. **Render**: open `https://render.com/deploy?repo=<this repo's URL>`
   (or New > Blueprint). `render.yaml` sets the region, build and start
   commands, and generates `SECRET_KEY`. Paste the Neon URL when asked for
   `DATABASE_URL`. Every push to `main` redeploys automatically.
3. Open `https://<your-app>.onrender.com/api/health`. It should return
   `{"database": true, "status": "ok"}`.

The free web service sleeps after 15 minutes without traffic and takes about
a minute to wake. Open the site a few minutes before the demo.

## Adding clubs and categories

There is no admin page for this yet. Add rows with SQL (for example in the
Neon SQL editor):

```sql
INSERT INTO categories (name) VALUES ('Music');
INSERT INTO clubs (name, description) VALUES ('Chess Club', 'Weekly games.');
INSERT INTO club_organisers (club_id, user_id)
SELECT c.id, u.id FROM clubs c, users u
WHERE c.name = 'Chess Club' AND u.email = 'dilnoza@example.com';
```

A new category gets a grey cover until it has a colour in
`app/templates/_cover.html` and `app/static/css/app.css`.

## Door check-in

Organisers open **Check-in** on their event page. They either press
**Scan with camera** and point the phone at the student's QR ticket, or type
the code printed under it. A ticket can be used only once. The camera needs
HTTPS (the live site) or `localhost`.

## API

JSON in and out. Auth is the session cookie set by `/auth/login`.
Requests that change data need the `X-CSRFToken` header (the value is in the
page's `<meta name="csrf-token">`). Errors look like
`{"error": {"status": 409, "message": "Sorry, this event is full."}}`;
validation errors add `"fields": {"capacity": ["..."]}`.

| Method | URI | Who | Success | Errors |
|---|---|---|---|---|
| GET | `/api/health` | anyone | 200 | 503 database down |
| GET | `/api/me` | logged in | 200 | 401 |
| GET | `/api/events?q=&category=&club=` | anyone | 200 (published, upcoming) | — |
| GET | `/api/events/<id>` | anyone (drafts: club organisers) | 200 | 404 |
| POST | `/api/events` | organiser of the club, admin | 201 + `Location` | 400, 401, 403 |
| PUT | `/api/events/<id>` | organiser of the club, admin | 200 | 400, 401, 403, 404 |
| DELETE | `/api/events/<id>` | organiser of the club, admin | 204 | 401, 403, 404 |
| POST | `/api/events/<id>/registration` | logged in | 201 `{seats_left}` | 401, 404, 409 full / closed / already registered |
| DELETE | `/api/events/<id>/registration` | logged in | 200 `{seats_left}` | 401, 404 |
| GET | `/api/me/registrations` | logged in | 200 | 401 |

Event body (POST/PUT): `title`, `description`, `club_id`, `category_id`,
`venue_id` (or `null` for online), `starts_at` / `ends_at` as
`YYYY-MM-DDTHH:MM` in Tashkent time, `capacity`, `image_url` (https, optional),
`status` (`published` | `draft` | `cancelled`).

Pages: `/`, `/events/<id>`, `/events/new`, `/events/<id>/edit`,
`POST /events/<id>/delete`, `/events/<id>/checkin`, `/events/manage`, `/events/mine`,
`/auth/register`, `/auth/login`, `POST /auth/logout`.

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
  events/          event pages, form validation, service.py (shared logic incl. booking)
  api/             JSON REST API
  templates/       Jinja2 templates (base.html is the shared layout)
  static/          CSS and JavaScript
db/
  schema.sql       tables, keys, constraints, indexes, trigger
  seed.py          sample data
tests/             pytest suite
docs/              project overview, design notes and development log
config.py          settings per environment, read from environment variables
wsgi.py            entry point for Gunicorn
render.yaml        Render deployment settings
```
