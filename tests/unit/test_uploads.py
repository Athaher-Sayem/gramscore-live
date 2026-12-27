from io import BytesIO

import pytest
from app.services.uploads import ImageValidationError, save_image
from PIL import Image
from werkzeug.datastructures import FileStorage


def _png_file(filename="test.png"):
    buffer = BytesIO()
    Image.new("RGB", (20, 20), "green").save(buffer, format="PNG")
    buffer.seek(0)
    return FileStorage(stream=buffer, filename=filename, content_type="image/png")


def test_save_image_reencodes_to_jpeg(app, tmp_path, monkeypatch):
    monkeypatch.setitem(app.config, "UPLOAD_FOLDER", str(tmp_path))

    with app.app_context():
        path = save_image(_png_file(), "teams")

    assert path is not None
    assert path.startswith("teams/")
    assert path.endswith(".jpg")
    assert (tmp_path / path).exists()


def test_save_image_rejects_invalid_content(app, tmp_path, monkeypatch):
    monkeypatch.setitem(app.config, "UPLOAD_FOLDER", str(tmp_path))
    file = FileStorage(
        stream=BytesIO(b"not an image"),
        filename="bad.png",
        content_type="image/png",
    )

    with app.app_context(), pytest.raises(ImageValidationError):
        save_image(file, "teams")


def test_save_image_rejects_disallowed_extension(app, tmp_path, monkeypatch):
    monkeypatch.setitem(app.config, "UPLOAD_FOLDER", str(tmp_path))

    with app.app_context(), pytest.raises(ImageValidationError):
        save_image(_png_file("script.exe"), "teams")


def test_save_image_returns_none_without_a_file(app, tmp_path, monkeypatch):
    monkeypatch.setitem(app.config, "UPLOAD_FOLDER", str(tmp_path))

    with app.app_context():
        assert save_image(None, "teams") is None


def test_save_image_rejects_another_format_with_an_allowed_name(app, tmp_path, monkeypatch):
    monkeypatch.setitem(app.config, "UPLOAD_FOLDER", str(tmp_path))
    buffer = BytesIO()
    Image.new("RGB", (20, 20), "green").save(buffer, format="TIFF")
    buffer.seek(0)
    file = FileStorage(stream=buffer, filename="photo.png", content_type="image/png")

    with app.app_context(), pytest.raises(ImageValidationError):
        save_image(file, "teams")
