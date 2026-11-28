"""Sample data for development and the demo.

Run with:  flask --app wsgi seed-db   (after init-db)

All seeded accounts use the password  Password123
Event dates are relative to "now", so there are always upcoming events.
"""
from datetime import datetime, timedelta, timezone

from werkzeug.security import generate_password_hash

from app.db import transaction

PASSWORD = "Password123"

USERS = [
    # name, email, role
    ("Admin User",        "admin@example.com",    "admin"),
    ("Dilnoza Karimova",  "dilnoza@example.com",  "organiser"),
    ("Javlon Rashidov",   "javlon@example.com",   "organiser"),
    ("Madina Yusupova",   "madina@example.com",   "organiser"),
    ("Aziz Tursunov",     "aziz@example.com",     "attendee"),
    ("Kamola Ergasheva",  "kamola@example.com",   "attendee"),
    ("Sardor Nazarov",    "sardor@example.com",   "attendee"),
    ("Nilufar Saidova",   "nilufar@example.com",  "attendee"),
    ("Bekzod Aliyev",     "bekzod@example.com",   "attendee"),
    ("Shahnoza Umarova",  "shahnoza@example.com", "attendee"),
    ("Timur Khodjaev",    "timur@example.com",    "attendee"),
    ("Gulnora Ismoilova", "gulnora@example.com",  "attendee"),
]

CLUBS = [
    ("Coding Club",        "Weekly coding sessions, hackathons and tech talks."),
    ("Debate Society",     "Competitive debating and public speaking practice."),
    ("Football Club",      "Five-a-side matches and the inter-faculty league."),
    ("Photography Club",   "Photo walks, editing workshops and exhibitions."),
]

# club name -> organiser emails
CLUB_ORGANISERS = {
    "Coding Club":      ["dilnoza@example.com", "javlon@example.com"],
    "Debate Society":   ["madina@example.com"],
    "Football Club":    ["javlon@example.com"],
    "Photography Club": ["madina@example.com"],
}

CATEGORIES = ["Tech", "Sport", "Arts", "Academic", "Social"]

VENUES = [
    ("Main Hall",       "Building A, ground floor", 300),
    ("Lab 204",         "Building B, second floor",  40),
    ("Sports Ground",   "Campus north field",       200),
    ("Seminar Room 12", "Building A, first floor",   30),
]

# title, club, category, venue (None = online), start offset (days), hours, capacity, status, image
EVENTS = [
    ("Intro to Flask Workshop",      "Coding Club",      "Tech",     "Lab 204",         5,  2,  40, "published",
     "https://images.unsplash.com/photo-1515879218367-8466d910aaa4?w=800"),
    ("Hackathon 2026",               "Coding Club",      "Tech",     "Main Hall",       12, 8, 120, "published",
     "https://images.unsplash.com/photo-1504384308090-c894fdcc538d?w=800"),
    ("Git for Beginners",            "Coding Club",      "Tech",     "Seminar Room 12", 3,  1,   5, "published", None),
    ("Python Study Group",           "Coding Club",      "Academic", None,              9,  1,  50, "draft",     None),
    ("Weekly Debate Night",          "Debate Society",   "Academic", "Seminar Room 12", 2,  2,  30, "published",
     "https://images.unsplash.com/photo-1475721027785-f74eccf877e2?w=800"),
    ("Public Speaking Masterclass",  "Debate Society",   "Academic", "Main Hall",       15, 3, 150, "published", None),
    ("Inter-Faculty Final",          "Football Club",    "Sport",    "Sports Ground",   7,  2, 200, "published",
     "https://images.unsplash.com/photo-1574629810360-7efbbe195018?w=800"),
    ("Five-a-side Friday",           "Football Club",    "Sport",    "Sports Ground",   4,  2,  20, "cancelled", None),
    ("Night Photo Walk",             "Photography Club", "Arts",     None,              6,  3,  25, "published",
     "https://images.unsplash.com/photo-1452587925148-ce544e77e70d?w=800"),
    ("Lightroom Editing Basics",     "Photography Club", "Arts",     "Lab 204",         20, 2,  30, "published", None),
    # past events, for history and attendance data
    ("Welcome Week Meetup",          "Coding Club",      "Social",   "Main Hall",      -14, 2, 100, "published", None),
    ("Autumn Photo Exhibition",      "Photography Club", "Arts",     "Main Hall",       -7, 4,  80, "published", None),
]

# event title -> attendee emails; past events get check-ins
REGISTRATIONS = {
    "Intro to Flask Workshop":     ["aziz", "kamola", "sardor", "nilufar", "bekzod"],
    "Hackathon 2026":              ["aziz", "sardor", "timur", "gulnora"],
    "Git for Beginners":           ["aziz", "kamola", "sardor", "nilufar"],   # 4 of 5 seats: nearly full
    "Weekly Debate Night":         ["shahnoza", "timur", "kamola"],
    "Inter-Faculty Final":         ["bekzod", "sardor", "timur", "aziz", "gulnora", "nilufar"],
    "Night Photo Walk":            ["gulnora", "shahnoza"],
    "Welcome Week Meetup":         ["aziz", "kamola", "sardor", "nilufar", "bekzod", "timur"],
    "Autumn Photo Exhibition":     ["gulnora", "shahnoza", "kamola", "aziz"],
}


def seed():
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    pw_hash = generate_password_hash(PASSWORD)
    counts = {}

    with transaction() as conn:
        user_ids = {}
        for name, email, role in USERS:
            row = conn.execute(
                "INSERT INTO users (name, email, password_hash, role) VALUES (%s, %s, %s, %s) RETURNING id",
                (name, email, pw_hash, role),
            ).fetchone()
            user_ids[email.split("@")[0]] = row["id"]
            user_ids[email] = row["id"]
        counts["users"] = len(USERS)

        club_ids = {}
        for name, desc in CLUBS:
            club_ids[name] = conn.execute(
                "INSERT INTO clubs (name, description) VALUES (%s, %s) RETURNING id", (name, desc)
            ).fetchone()["id"]
        counts["clubs"] = len(CLUBS)

        n = 0
        for club, emails in CLUB_ORGANISERS.items():
            for email in emails:
                conn.execute(
                    "INSERT INTO club_organisers (club_id, user_id) VALUES (%s, %s)",
                    (club_ids[club], user_ids[email]),
                )
                n += 1
        counts["club organisers"] = n

        cat_ids = {}
        for name in CATEGORIES:
            cat_ids[name] = conn.execute(
                "INSERT INTO categories (name) VALUES (%s) RETURNING id", (name,)
            ).fetchone()["id"]
        counts["categories"] = len(CATEGORIES)

        venue_ids = {}
        for name, address, cap in VENUES:
            venue_ids[name] = conn.execute(
                "INSERT INTO venues (name, address, capacity) VALUES (%s, %s, %s) RETURNING id",
                (name, address, cap),
            ).fetchone()["id"]
        counts["venues"] = len(VENUES)

        event_ids, event_past = {}, {}
        for title, club, cat, venue, days, hours, cap, status, image in EVENTS:
            starts = (now + timedelta(days=days)).replace(hour=14)
            creator = user_ids[CLUB_ORGANISERS[club][0]]
            event_ids[title] = conn.execute(
                """INSERT INTO events (club_id, category_id, venue_id, created_by, title, description,
                                       starts_at, ends_at, capacity, image_url, status)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                (club_ids[club], cat_ids[cat], venue_ids.get(venue), creator, title,
                 f"{title}, run by the {club}. Everyone is welcome.",
                 starts, starts + timedelta(hours=hours), cap, image, status),
            ).fetchone()["id"]
            event_past[title] = days < 0
        counts["events"] = len(EVENTS)

        n = 0
        for title, people in REGISTRATIONS.items():
            for i, person in enumerate(people):
                # Most attendees of past events checked in; one or two did not show up
                checked_in = event_past[title] and i % 4 != 3
                conn.execute(
                    """INSERT INTO registrations (user_id, event_id, checked_in_at)
                       VALUES (%s, %s, CASE WHEN %s THEN
                               (SELECT starts_at FROM events WHERE id = %s) + interval '5 minutes' END)""",
                    (user_ids[person], event_ids[title], checked_in, event_ids[title]),
                )
                n += 1
        counts["registrations"] = n

    return counts
