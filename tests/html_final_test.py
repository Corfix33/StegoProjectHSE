import base64
import io

import pytest
from PIL import Image

from src import analyzer
import src.analyzer
from src.analyzer import _chi2_in_html, _img_in_html, all_analyz, export_html


def test_all_analyz_positive(clean_smooth_img):
    res = all_analyz(clean_smooth_img)
    assert res["diff_img"] is None
    assert isinstance(res["lsb_img"], Image.Image)

    res_with_orig = all_analyz(clean_smooth_img, orig_path=clean_smooth_img)
    assert isinstance(res_with_orig["diff_img"], Image.Image)


@pytest.mark.parametrize(
    "rs_avg, chi_p, expected_verdict",
    [
        (15.0, [0.1], "Большой шанс на стеганографию"),
        (1.0, [0.95], "Большой шанс на стеганографию"),
        (5.0, [0.1], "Средний риск стеганографии"),
        (1.0, [0.5], "Средний риск стеганографии"),
        (2.0, [0.2], "Картинка без скрытых данных"),
    ],
)
def test_all_analyz_verdicts(
    clean_smooth_img, monkeypatch, rs_avg, chi_p, expected_verdict
):
    monkeypatch.setattr(
        src.analyzer,
        "rs_analys",
        lambda _: {"r": rs_avg, "g": rs_avg, "b": rs_avg, "avg": rs_avg},
    )
    monkeypatch.setattr(src.analyzer, "chi2", lambda _: ([100], chi_p))

    assert all_analyz(clean_smooth_img)["verdict"] == expected_verdict


def test_all_analyz_negative_missing_and_mismatched_orig(
    clean_smooth_img, tmp_path
):
    with pytest.raises(FileNotFoundError):
        all_analyz(tmp_path / "missing.png")

    other = tmp_path / "other_size.png"
    Image.new("RGB", (10, 10)).save(other)
    with pytest.raises(ValueError, match="Размеры разные"):
        all_analyz(clean_smooth_img, orig_path=other)


def test_img_in_html_positive():
    img = Image.new("RGB", (12, 8), (255, 0, 128))
    b64 = _img_in_html(img)

    decoded = Image.open(io.BytesIO(base64.b64decode(b64)))
    assert decoded.format == "PNG"
    assert decoded.size == (12, 8)


def test_img_in_html_negative_invalid_object():
    with pytest.raises(AttributeError):
        _img_in_html(None)


def test_chi2_in_html_positive():
    b64 = _chi2_in_html([25, 50, 75, 100], [0.05, 0.3, 0.7, 0.99])
    decoded = Image.open(io.BytesIO(base64.b64decode(b64)))
    assert decoded.format == "PNG"


def test_chi2_in_html_negative_mismatched_lengths():
    with pytest.raises(ValueError):
        _chi2_in_html([25, 50, 75], [0.1])


def test_export_html_positive_full_and_minimal(tmp_path):
    out_full = tmp_path / "report.html"
    dummy_img = Image.new("RGB", (8, 8), (10, 20, 30))

    result = {
        "image_path": "test_<img1>.png",
        "metadata": {"Author": "<script>alert(1)</script>"},
        "chi2_percents": [50, 100],
        "chi2_p_values": [0.2, 0.8],
        "chi2_max": 0.8,
        "rs": {"r": 1.1, "g": 2.2, "b": 3.3, "avg": 2.2},
        "lsb_img": dummy_img,
        "diff_img": dummy_img,
        "verdict": "Средний риск стеганографии",
    }

    export_html(result, out_full)
    content = out_full.read_text(encoding="utf-8")

    assert "Тепловая карта различий" in content
    assert "<script>alert(1)</script>" not in content
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in content

    out_min = tmp_path / "report_min.html"
    result["metadata"] = {}
    result["diff_img"] = None
    export_html(result, out_min)
    min_content = out_min.read_text(encoding="utf-8")

    assert "Метаданные не найдены." in min_content
    assert "Тепловая карта различий" not in min_content


def test_export_html_negative_missing_keys_and_bad_path(tmp_path):
    with pytest.raises(KeyError):
        export_html({}, tmp_path / "bad.html")

    dummy_img = Image.new("RGB", (8, 8))
    valid_result = {
        "image_path": "clean.png",
        "metadata": {},
        "chi2_percents": [100],
        "chi2_p_values": [0.1],
        "chi2_max": 0.1,
        "rs": {"r": 0.0, "g": 0.0, "b": 0.0, "avg": 0.0},
        "lsb_img": dummy_img,
        "diff_img": None,
        "verdict": "Картинка без скрытых данных",
    }
    with pytest.raises(FileNotFoundError):
        export_html(valid_result, tmp_path / "no_dir" / "report.html")