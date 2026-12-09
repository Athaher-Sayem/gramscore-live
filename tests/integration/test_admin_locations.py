from app.extensions import db
from app.models import AuditLog, Location
from app.services.locations import create_location
from sqlalchemy import select


def _post_location(client, name, location_type, parent_id=None, **overrides):
    data = {
        "name": name,
        "name_bn": "",
        "location_type": location_type,
        "parent_id": str(parent_id) if parent_id else "",
        "code": "",
        "is_active": "y",
    }
    data.update(overrides)
    return client.post("/admin/locations/new", data=data, follow_redirects=False)


def test_admin_can_create_division(admin_client, app):
    response = _post_location(admin_client, "Khulna", "division")

    assert response.status_code == 302
    with app.app_context():
        location = db.session.scalar(select(Location).where(Location.name == "Khulna"))
        assert location is not None
        assert location.location_type == "division"
        assert location.parent_id is None
        assert db.session.scalar(select(AuditLog).where(AuditLog.action == "location_created"))


def test_division_rejects_a_parent(admin_client, division_id):
    response = _post_location(admin_client, "Another Division", "division", division_id)

    assert response.status_code == 200
    assert "A division cannot have a parent." in response.get_data(as_text=True)


def test_district_requires_a_division(admin_client):
    response = _post_location(admin_client, "Test District", "district")

    assert response.status_code == 200
    assert "Select a division as the parent." in response.get_data(as_text=True)


def test_duplicate_location_is_rejected(admin_client, app):
    _post_location(admin_client, "Khulna", "division")

    response = _post_location(admin_client, "Khulna", "division")

    assert response.status_code == 200
    assert "already exists" in response.get_data(as_text=True)


def test_admin_can_edit_a_location(admin_client, app, division_id):
    response = admin_client.post(
        f"/admin/locations/{division_id}/edit",
        data={
            "name": "Khulna Division",
            "name_bn": "খুলনা বিভাগ",
            "location_type": "division",
            "parent_id": "",
            "code": "KH",
            "is_active": "y",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    with app.app_context():
        location = db.session.get(Location, division_id)
        assert location.name == "Khulna Division"
        assert location.code == "KH"
        assert db.session.scalar(select(AuditLog).where(AuditLog.action == "location_updated"))


def test_active_children_block_parent_archive(admin_client, app, division_id):
    with app.app_context():
        create_location(
            name="Test District",
            name_bn=None,
            location_type="district",
            parent_id=division_id,
        )
        db.session.commit()

    response = admin_client.post(
        f"/admin/locations/{division_id}/toggle-active",
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert "Deactivate child locations first." in response.get_data(as_text=True)
    with app.app_context():
        assert db.session.get(Location, division_id).is_active is True


def test_location_hierarchy_full_name(app):
    with app.app_context():
        division = create_location(
            name="Khulna", name_bn=None, location_type="division", parent_id=None
        )
        district = create_location(
            name="Kushtia",
            name_bn=None,
            location_type="district",
            parent_id=division.id,
        )
        upazila = create_location(
            name="Kumarkhali",
            name_bn=None,
            location_type="upazila",
            parent_id=district.id,
        )
        union = create_location(
            name="Union One",
            name_bn=None,
            location_type="union",
            parent_id=upazila.id,
        )
        village = create_location(
            name="South Para",
            name_bn=None,
            location_type="village",
            parent_id=union.id,
        )
        db.session.commit()

        assert village.full_name == "Khulna → Kushtia → Kumarkhali → Union One → South Para"


def test_location_list_filters_by_type(admin_client, app, division_id):
    with app.app_context():
        create_location(
            name="Filter District",
            name_bn=None,
            location_type="district",
            parent_id=division_id,
        )
        db.session.commit()

    response = admin_client.get("/admin/locations/?type=division&lang=en")

    body = response.get_data(as_text=True)
    assert "Test Division" in body
    assert "Filter District" not in body
