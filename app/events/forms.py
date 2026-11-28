"""Event form. Used for the HTML form and for JSON API bodies: Flask-WTF reads
request.get_json() when the request is JSON, so both get the same validation."""
from datetime import datetime

from flask_wtf import FlaskForm
from wtforms import DateTimeLocalField, IntegerField, SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, Length, NumberRange, Optional, Regexp, ValidationError

from .service import app_tz, lookups

STATUSES = [("published", "Published"), ("draft", "Draft (hidden)"), ("cancelled", "Cancelled")]
DT_FORMATS = ["%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S"]


class EventForm(FlaskForm):
    title = StringField("Title", validators=[DataRequired(), Length(min=3, max=150)])
    description = TextAreaField("Description", validators=[Optional(), Length(max=5000)])
    club_id = SelectField("Club", coerce=int, validators=[DataRequired()])
    category_id = SelectField("Category", coerce=int, validators=[DataRequired()])
    venue_id = SelectField("Venue", coerce=int, validators=[Optional()])
    starts_at = DateTimeLocalField("Starts", format=DT_FORMATS, validators=[DataRequired()])
    ends_at = DateTimeLocalField("Ends", format=DT_FORMATS, validators=[DataRequired()])
    capacity = IntegerField("Capacity", validators=[DataRequired(), NumberRange(min=1, max=5000)])
    image_url = StringField(
        "Image URL (optional)",
        validators=[Optional(), Length(max=500),
                    Regexp(r"^https://\S+$", message="Use a full https:// link.")],
    )
    status = SelectField("Status", choices=STATUSES, default="published")

    def __init__(self, *args, club_ids=(), seats_taken=0, editing=False, **kwargs):
        super().__init__(*args, **kwargs)
        data = lookups()
        # Only clubs the user manages are valid choices, so an organiser cannot
        # create or move an event into someone else's club (fails as 400).
        self.club_id.choices = [(c["id"], c["name"]) for c in data["clubs"] if c["id"] in club_ids]
        self.category_id.choices = [(c["id"], c["name"]) for c in data["categories"]]
        self.venue_id.choices = [(0, "Online / to be announced")] + [
            (v["id"], f'{v["name"]} (holds {v["capacity"]})') for v in data["venues"]
        ]
        self._venue_caps = {v["id"]: v["capacity"] for v in data["venues"]}
        self._seats_taken = seats_taken
        self._editing = editing

    def validate_starts_at(self, field):
        if not self._editing and field.data and field.data.replace(tzinfo=app_tz()) < datetime.now(app_tz()):
            raise ValidationError("The start time must be in the future.")

    def validate_ends_at(self, field):
        if self.starts_at.data and field.data and field.data <= self.starts_at.data:
            raise ValidationError("The end time must be after the start time.")

    def validate_capacity(self, field):
        if field.data is None:
            return
        if field.data < self._seats_taken:
            raise ValidationError(f"{self._seats_taken} people are already registered.")
        venue_cap = self._venue_caps.get(self.venue_id.data)
        if venue_cap and field.data > venue_cap:
            raise ValidationError(f"The venue holds only {venue_cap} people.")
