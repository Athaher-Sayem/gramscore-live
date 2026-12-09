from io import BytesIO
from pathlib import Path

from app.extensions import db
from app.models import AuditLog, Venue
from app.services.venues import create_venue
from PIL import Image
from sqlalchemy import select


def _post_venue(client, name, venue_type, location_id, sport_ids, **overrides):
    data = {
        "name": name,
        "venue_type": venue_type,
        "location_id": str(location_id),
        "address": "",
        "description": "",
        "football_fields": 0,
        "cricket_grounds": 0,
        "badminton_courts": 0,
        "sport_ids": [str(sport_id) for sport_id in sport_ids],
        "is_active": "y",
    }
    data.update(overrides)
    return client.post(
        "/admin/venues/new",
        data=data,
        content_type="multipart/form-data",
        follow_redirects=False,
    )


def test_admin_can_create_venue(admin_client, app, sports, division_id):
    response = _post_venue(
        admin_client,
        "Rahman Para Field",
        "field",
        division_id,
        [sports["football"], sports["cricket"]],
        football_fields=1,
        cricket_grounds=1,
    )

    assert response.status_code == 302
    with app.app_context():
        venue = db.session.scalar(select(Venue).where(Venue.name == "Rahman Para Field"))
        assert venue is not None
        assert {sport.code for sport in venue.sports} == {"football", "cricket"}
        assert venue.facilities["football_fields"] == 1
        assert db.session.scalar(select(AuditLog).where(AuditLog.action == "venue_created"))


def test_venue_requires_at_least_one_sport(admin_client, sports, division_id):
    response = _post_venue(admin_client, "No Sport Ground", "ground", division_id, [])

    assert response.status_code == 200
    assert "Select at least one sport" in response.get_data(as_text=True)


def test_venue_requires_a_location(admin_client, sports):
    response = admin_client.post(
        "/admin/venues/new",
        data={
            "name": "No Location Ground",
            "venue_type": "ground",
            "location_id": "",
            "sport_ids": [str(sports["football"])],
            "is_active": "y",
        },
        follow_redirects=False,
    )

    assert response.status_code == 200
    assert "required" in response.get_data(as_text=True).lower()


def test_admin_can_edit_venue(admin_client, app, sports, division_id):
    with app.app_context():
        venue = create_venue(
            name="Old Ground",
            venue_type="ground",
            location_id=division_id,
            sport_ids=[sports["football"]],
        )
        db.session.commit()
        venue_id = venue.id

    response = admin_client.post(
        f"/admin/venues/{venue_id}/edit",
        data={
            "name": "New Ground",
            "venue_type": "ground",
            "location_id": str(division_id),
            "address": "Main Road",
            "description": "Updated",
            "football_fields": 2,
            "cricket_grounds": 0,
            "badminton_courts": 0,
            "sport_ids": [str(sports["football"]), str(sports["cricket"])],
            "is_active": "y",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    with app.app_context():
        venue = db.session.get(Venue, venue_id)
        assert venue.name == "New Ground"
        assert venue.address == "Main Road"
        assert venue.facilities["football_fields"] == 2
        assert len(venue.sports) == 2


def test_admin_can_archive_venue(admin_client, app, sports, division_id):
    with app.app_context():
        venue = create_venue(
            name="Archive Ground",
            venue_type="ground",
            location_id=division_id,
            sport_ids=[sports["football"]],
        )
        db.session.commit()
        venue_id = venue.id

    response = admin_client.post(f"/admin/venues/{venue_id}/toggle-active", follow_redirects=False)

    assert response.status_code == 302
    with app.app_context():
        assert db.session.get(Venue, venue_id).is_active is False


def test_venue_photo_upload(admin_client, app, sports, division_id, tmp_path, monkeypatch):
    monkeypatch.setitem(app.config, "UPLOAD_FOLDER", str(tmp_path))
    buffer = BytesIO()
    Image.new("RGB", (24, 24), "green").save(buffer, format="PNG")
    buffer.seek(0)

    response = admin_client.post(
        "/admin/venues/new",
        data={
            "name": "Photo Ground",
            "venue_type": "ground",
            "location_id": str(division_id),
            "address": "",
            "description": "",
            "football_fields": 1,
            "cricket_grounds": 0,
            "badminton_courts": 0,
            "sport_ids": [str(sports["football"])],
            "photo": (buffer, "ground.png"),
            "is_active": "y",
        },
        content_type="multipart/form-data",
        follow_redirects=False,
    )

    assert response.status_code == 302
    with app.app_context():
        venue = db.session.scalar(select(Venue).where(Venue.name == "Photo Ground"))
        assert venue.photo_path is not None
        assert (Path(tmp_path) / venue.photo_path).exists()
