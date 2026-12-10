"""Event CRUD, ownership (authorisation) and registration tests."""
import threading
from datetime import datetime, timedelta, timezone

from werkzeug.exceptions import HTTPException

from app.db import query_one
from app.events import service
from app.models import User

from .conftest import login


def eid(title):
    return query_one("SELECT id FROM events WHERE title = %s", (title,))["id"]


def club(name):
    return query_one("SELECT id FROM clubs WHERE name = %s", (name,))["id"]


def ts(days, hour=14):
    return (datetime.now() + timedelta(days=days)).replace(hour=hour, minute=0).strftime("%Y-%m-%dT%H:%M")


def event_body(**overrides):
    body = {
        "title": "Docker Workshop", "description": "Containers 101",
        "club_id": club("Coding Club"), "category_id": 1, "venue_id": None,
        "starts_at": ts(10, 14), "ends_at": ts(10, 16), "capacity": 30, "status": "published",
    }
    body.update(overrides)
    return body


def seats_left(title):
    return query_one(
        """SELECT e.capacity - count(r.id) FILTER (WHERE r.status='registered') AS n
           FROM events e LEFT JOIN registrations r ON r.event_id = e.id WHERE e.title = %s GROUP BY e.id""",
        (title,),
    )["n"]


# ---------- read -------------------------------------------------------------

def test_api_lists_only_public_upcoming_events(client):
    titles = {e["title"] for e in client.get("/api/events").get_json()["events"]}
    assert "Hackathon 2026" in titles
    assert not titles & {"Python Study Group", "Five-a-side Friday", "Welcome Week Meetup"}


def test_api_search_and_filter(client):
    events = client.get("/api/events?q=flask").get_json()["events"]
    assert [e["title"] for e in events] == ["Intro to Flask Workshop"]
    assert events[0]["seats_left"] == 35


def test_search_with_sql_characters_is_harmless(client):
    res = client.get("/api/events?q=' OR 1=1; DROP TABLE events; --")
    assert res.status_code == 200 and res.get_json()["events"] == []
    assert query_one("SELECT count(*) AS n FROM events")["n"] == 12


def test_draft_hidden_from_public_but_visible_to_its_organiser(client):
    draft = eid("Python Study Group")
    assert client.get(f"/events/{draft}").status_code == 404
    login(client, "madina@example.com")                  # organiser of other clubs
    assert client.get(f"/api/events/{draft}").status_code == 404
    login(client, "dilnoza@example.com")                 # Coding Club organiser
    assert client.get(f"/events/{draft}").status_code == 200


def test_detail_page_shows_register_button(as_attendee):
    html = as_attendee.get(f"/events/{eid('Hackathon 2026')}").get_data(as_text=True)
    assert "You're registered." in html                  # aziz is registered in the seed
    html = as_attendee.get(f"/events/{eid('Night Photo Walk')}").get_data(as_text=True)
    assert 'data-action="register"' in html


# ---------- create -----------------------------------------------------------

def test_organiser_creates_event_via_api(client):
    login(client, "dilnoza@example.com")
    res = client.post("/api/events", json=event_body())
    assert res.status_code == 201
    assert res.headers["Location"].startswith("/api/events/")
    assert res.get_json()["event"]["seats_left"] == 30


def test_create_requires_organiser_role(client):
    assert client.post("/api/events", json=event_body()).status_code == 401
    login(client, "aziz@example.com")
    assert client.post("/api/events", json=event_body()).status_code == 403


def test_organiser_cannot_create_for_another_club(client):
    login(client, "madina@example.com")                  # not a Coding Club organiser
    res = client.post("/api/events", json=event_body())
    assert res.status_code == 400
    assert "club_id" in res.get_json()["error"]["fields"]


def test_create_validation(client):
    login(client, "dilnoza@example.com")
    cases = {
        "ends_at": event_body(ends_at=ts(10, 13)),                       # ends before start
        "starts_at": event_body(starts_at=ts(-2, 14), ends_at=ts(-2, 16)),  # in the past
        "capacity": event_body(capacity=100),                         # venue set below: Lab 204 holds 40
        "title": event_body(title="x"),
        "image_url": event_body(image_url="javascript:alert(1)"),
    }
    venue_lab = query_one("SELECT id FROM venues WHERE name = 'Lab 204'")["id"]
    cases["capacity"]["venue_id"] = venue_lab
    for field, body in cases.items():
        res = client.post("/api/events", json=body)
        assert res.status_code == 400, field
        assert field in res.get_json()["error"]["fields"], field


def test_create_rejects_non_json(client):
    login(client, "dilnoza@example.com")
    assert client.post("/api/events", data="not json", content_type="text/plain").status_code == 400


def test_create_via_html_form(client):
    login(client, "dilnoza@example.com")
    body = event_body(venue_id=0)
    res = client.post("/events/new", data=body)
    assert res.status_code == 302 and "/events/" in res.headers["Location"]
    assert query_one("SELECT count(*) AS n FROM events WHERE title = 'Docker Workshop'")["n"] == 1


def test_event_description_is_escaped(client):
    login(client, "dilnoza@example.com")
    new = client.post("/api/events", json=event_body(description="<script>alert(1)</script>")).get_json()
    html = client.get(f"/events/{new['event']['id']}").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html


# ---------- update / delete --------------------------------------------------

def test_organiser_updates_own_event(client):
    login(client, "javlon@example.com")                  # Coding Club organiser
    res = client.put(f"/api/events/{eid('Hackathon 2026')}", json=event_body(title="Hackathon 2027", capacity=150))
    assert res.status_code == 200
    assert res.get_json()["event"]["title"] == "Hackathon 2027"


def test_organiser_cannot_edit_other_clubs_event(client):
    login(client, "madina@example.com")
    target = eid("Hackathon 2026")
    assert client.put(f"/api/events/{target}", json=event_body()).status_code == 403
    assert client.delete(f"/api/events/{target}").status_code == 403
    assert client.get(f"/events/{target}/edit").status_code == 403
    assert client.post(f"/events/{target}/delete").status_code == 403


def test_admin_can_edit_any_event(as_admin):
    res = as_admin.put(f"/api/events/{eid('Weekly Debate Night')}",
                       json=event_body(club_id=club("Debate Society"), title="Debate Night"))
    assert res.status_code == 200


def test_capacity_cannot_drop_below_registrations(client):
    login(client, "dilnoza@example.com")
    res = client.put(f"/api/events/{eid('Git for Beginners')}", json=event_body(capacity=2))
    assert res.status_code == 400
    assert "already registered" in res.get_json()["error"]["fields"]["capacity"][0]


def test_delete_event(client):
    login(client, "dilnoza@example.com")
    target = eid("Intro to Flask Workshop")
    assert client.delete(f"/api/events/{target}").status_code == 204
    assert client.get(f"/api/events/{target}").status_code == 404


def test_edit_form_prefills_local_time(client):
    login(client, "dilnoza@example.com")
    html = client.get(f"/events/{eid('Git for Beginners')}/edit").get_data(as_text=True)
    # Seed dates count days from UTC "now" (14:00 UTC = 19:00 Tashkent, same day), so do the same
    # here; local time would be a day ahead between 00:00 and 05:00 Tashkent time.
    day = (datetime.now(timezone.utc) + timedelta(days=3)).strftime("%Y-%m-%d")
    assert 'value="' + day in html                        # date shown in the app's timezone


# ---------- registrations ----------------------------------------------------

def test_register_and_cancel(as_attendee):
    url = f"/api/events/{eid('Night Photo Walk')}/registration"
    res = as_attendee.post(url)
    assert res.status_code == 201 and res.get_json()["seats_left"] == 22
    assert as_attendee.post(url).status_code == 409                    # already registered
    assert as_attendee.delete(url).get_json() == {"registered": False, "seats_left": 23}
    assert as_attendee.delete(url).status_code == 404                  # nothing to cancel
    assert as_attendee.post(url).status_code == 201                    # can re-register


def test_register_requires_login(client):
    assert client.post(f"/api/events/{eid('Night Photo Walk')}/registration").status_code == 401


def test_full_event_rejects_registration(client):
    url = f"/api/events/{eid('Git for Beginners')}/registration"         # 4 of 5 taken
    login(client, "bekzod@example.com")
    assert client.post(url).status_code == 201
    login(client, "timur@example.com")
    res = client.post(url)
    assert res.status_code == 409 and "full" in res.get_json()["error"]["message"]


def test_cannot_register_for_past_cancelled_or_draft(as_attendee):
    assert as_attendee.post(f"/api/events/{eid('Autumn Photo Exhibition')}/registration").status_code == 409
    assert as_attendee.post(f"/api/events/{eid('Five-a-side Friday')}/registration").status_code == 409
    assert as_attendee.post(f"/api/events/{eid('Python Study Group')}/registration").status_code == 404


def test_last_seat_race_has_one_winner(app):
    """Four people press Register for the last seat at the same moment."""
    event_id = eid("Git for Beginners")
    emails = ["bekzod", "shahnoza", "timur", "gulnora"]
    users = [User.get_by_email(f"{e}@example.com") for e in emails]
    results, barrier = [], threading.Barrier(len(users))

    def attempt(user):
        with app.app_context():
            barrier.wait()
            try:
                service.register(user, event_id)
                results.append("ok")
            except HTTPException as e:
                results.append(e.code)

    threads = [threading.Thread(target=attempt, args=(u,)) for u in users]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results, key=str) == [409, 409, 409, "ok"]
    assert seats_left("Git for Beginners") == 0


def test_my_registrations(as_attendee):
    regs = as_attendee.get("/api/me/registrations").get_json()["registrations"]
    titles = {r["title"] for r in regs}
    assert {"Hackathon 2026", "Welcome Week Meetup"} <= titles
    assert all(len(r["ticket_code"]) == 36 for r in regs)
    code = {r["title"]: r["ticket_code"] for r in regs}
    html = as_attendee.get("/events/mine").get_data(as_text=True)
    assert code["Hackathon 2026"] in html and "<svg" in html     # upcoming: QR ticket shown
    assert code["Welcome Week Meetup"] not in html               # past: no ticket


def test_manage_page_only_for_organisers(client):
    login(client, "aziz@example.com")
    assert client.get("/events/manage").status_code == 403
    login(client, "madina@example.com")
    html = client.get("/events/manage").get_data(as_text=True)
    assert "Weekly Debate Night" in html and "Hackathon 2026" not in html


def ticket(email, title):
    return str(query_one(
        """SELECT r.ticket_code FROM registrations r JOIN users u ON u.id = r.user_id
           JOIN events e ON e.id = r.event_id WHERE u.email = %s AND e.title = %s""",
        (email, title),
    )["ticket_code"])


def test_check_in_ticket_once(client):
    login(client, "dilnoza@example.com")                      # organiser of Coding Club
    url = f"/events/{eid('Hackathon 2026')}/checkin"
    code = ticket("aziz@example.com", "Hackathon 2026")

    first = client.post(url, data={"code": code}).get_data(as_text=True)
    assert "Checked in: Aziz" in first
    again = client.post(url, data={"code": code}).get_data(as_text=True)
    assert "Already checked in" in again                       # a ticket works only once

    other = ticket("aziz@example.com", "Welcome Week Meetup")
    assert "different event" in client.post(url, data={"code": other}).get_data(as_text=True)
    assert "not a valid ticket code" in client.post(url, data={"code": "abc"}).get_data(as_text=True)


def test_check_in_only_for_club_organisers(as_attendee):
    url = f"/events/{eid('Hackathon 2026')}/checkin"
    assert as_attendee.get(url).status_code == 403
    assert as_attendee.post(url, data={"code": ticket("aziz@example.com", "Hackathon 2026")}).status_code == 403
