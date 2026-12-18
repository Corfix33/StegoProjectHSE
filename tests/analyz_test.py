import numpy as np
import pytest
from PIL import Image, UnidentifiedImageError

from src.analyzer import _izmen, _ocenkakanala, _shumnost, chi2, rs_analys


def test_chi2_positive_stego_and_clean(tmp_path):
    stego_path = tmp_path / "stego_chi2.png"
    flat = np.tile([100, 101], 600).astype(np.uint8)
    Image.fromarray(flat.reshape(20, 20, 3), mode="RGB").save(stego_path)

    perc, vals = chi2(stego_path, step=20)
    assert perc == [20, 40, 60, 80, 100]
    assert vals[-1] == pytest.approx(1.0)

    clean_path = tmp_path / "even_only.png"
    arr = np.full((30, 30, 3), 100, dtype=np.uint8)
    Image.fromarray(arr).save(clean_path)

    _, clean_vals = chi2(clean_path, step=50)
    assert clean_vals[-1] < 0.01


def test_chi2_negative_invalid_step_and_missing_file(
    clean_smooth_img, tmp_path
):
    with pytest.raises(ValueError):
        chi2(clean_smooth_img, step=0)

    with pytest.raises(FileNotFoundError):
        chi2(tmp_path / "missing.png")


def test_shumnost_positive():
    groups = np.array(
        [[5, 5, 5, 5], [0, 10, 20, 30], [10, 0, 10, 0]],
        dtype=np.int16,
    )
    np.testing.assert_array_equal(_shumnost(groups), np.array([0, 30, 30]))


def test_shumnost_negative_wrong_dimensions():
    with pytest.raises((ValueError, IndexError)):
        _shumnost(np.array([1, 2, 3, 4], dtype=np.int16))


def test_izmen_positive():
    groups_pos = np.array(
        [[10, 10, 10, 10], [10, 11, 11, 10]],
        dtype=np.int16,
    )
    mshum, lshum = _izmen(groups_pos, mask_type=1)
    assert mshum == pytest.approx(0.5)
    assert lshum == pytest.approx(0.5)

    groups_neg = np.array(
        [[10, 10, 10, 10], [10, 9, 9, 10]],
        dtype=np.int16,
    )
    mshum2, lshum2 = _izmen(groups_neg, mask_type=-1)
    assert mshum2 == pytest.approx(0.5)
    assert lshum2 == pytest.approx(0.5)


def test_izmen_negative_wrong_shape():
    with pytest.raises((ValueError, IndexError)):
        _izmen(np.array([1, 2, 3, 4], dtype=np.int16), mask_type=1)


def test_ocenkakanala_positive():
    x = np.linspace(0, 6 * np.pi, 128)
    y = np.linspace(0, 6 * np.pi, 128)
    xx, yy = np.meshgrid(x, y)
    clean = (128 + 100 * np.sin(xx) * np.cos(yy)).astype(np.uint8)

    rng = np.random.default_rng(42)
    bits = rng.integers(0, 2, size=clean.shape, dtype=np.uint8)
    stego_ch = (clean & 0xFE) | bits

    assert _ocenkakanala(stego_ch) > _ocenkakanala(clean)


def test_ocenkakanala_negative_edge_cases_and_invalid_type():
    assert _ocenkakanala(np.array([10, 20, 30], dtype=np.uint8)) == 0.0
    assert _ocenkakanala(np.full((10, 10), 128, dtype=np.uint8)) == 0.0

    with pytest.raises(AttributeError):
        _ocenkakanala(None)


def test_rs_analys_positive(clean_smooth_img):
    res = rs_analys(clean_smooth_img)

    assert set(res.keys()) == {"r", "g", "b", "avg"}
    for key in ("r", "g", "b", "avg"):
        assert 0.0 <= res[key] <= 100.0


def test_rs_analys_negative_invalid_file(tmp_path, broken_img):
    with pytest.raises(FileNotFoundError):
        rs_analys(tmp_path / "missing.png")

    with pytest.raises(UnidentifiedImageError):
        rs_analys(broken_img)   