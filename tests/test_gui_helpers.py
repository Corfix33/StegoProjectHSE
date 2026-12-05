import pytest

from src import gui_helpers as h


def test_validate_image_path_ok(tmp_path):
    img = tmp_path / "a.png"
    img.write_bytes(b"x")
    assert h.validate_image_path(str(img)) == img


def test_validate_image_path_missing(tmp_path):
    with pytest.raises(FileNotFoundError):
        h.validate_image_path(str(tmp_path / "no.png"))


def test_validate_image_path_bad_extension(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("x")
    with pytest.raises(ValueError):
        h.validate_image_path(str(f))


def test_validate_image_path_empty():
    with pytest.raises(ValueError):
        h.validate_image_path("   ")


def test_validate_password_ok():
    assert h.validate_password("12345678") == "12345678"


def test_validate_password_short():
    with pytest.raises(ValueError):
        h.validate_password("123")


def test_format_size_ok():
    assert h.format_size(512) == "512.0 Б"
    assert h.format_size(2048) == "2.0 КБ"


def test_format_size_negative():
    with pytest.raises(ValueError):
        h.format_size(-1)


def test_format_percent_ok():
    assert h.format_percent(0.125) == "12.5%"


def test_format_percent_out_of_range():
    with pytest.raises(ValueError):
        h.format_percent(1.5)


def test_collect_images_ok(tmp_path):
    (tmp_path / "b.png").write_bytes(b"x")
    (tmp_path / "a.jpg").write_bytes(b"x")
    (tmp_path / "note.txt").write_text("x")
    names = [p.name for p in h.collect_images(str(tmp_path))]
    assert names == ["a.jpg", "b.png"]


def test_collect_images_not_a_folder(tmp_path):
    with pytest.raises(NotADirectoryError):
        h.collect_images(str(tmp_path / "nope"))


def test_aggregate_batch_results_ok():
    data = [{"name": "a.png", "fill": 0.0}, {"name": "b.png", "fill": 0.5}]
    res = h.aggregate_batch_results(data)
    assert res["total"] == 2
    assert res["suspicious_names"] == ["b.png"]
    assert res["average_fill"] == 0.25


def test_aggregate_batch_results_empty():
    with pytest.raises(ValueError):
        h.aggregate_batch_results([])
