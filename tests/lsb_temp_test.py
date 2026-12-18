import numpy as np
import pytest
from PIL import Image, UnidentifiedImageError

from src.analyzer import lsb, tempc


def test_lsb_positive(tmp_path):
    src = tmp_path / "lsb_src.png"
    out = tmp_path / "lsb_out.png"

    arr = np.array(
        [
            [[0, 1, 2], [3, 254, 255]],
            [[10, 11, 12], [13, 100, 101]],
        ],
        dtype=np.uint8,
    )
    Image.fromarray(arr, mode="RGB").save(src)

    res = lsb(src, output_path=out)
    expected = (arr & 1) * 255

    np.testing.assert_array_equal(np.array(res), expected)
    assert out.exists()


def test_lsb_negative_invalid_file(tmp_path, broken_img):
    with pytest.raises(FileNotFoundError):
        lsb(tmp_path / "missing.png")

    with pytest.raises(UnidentifiedImageError):
        lsb(broken_img)


def test_tempc_positive_identical_and_different(tmp_path):
    p1 = tmp_path / "orig.png"
    p2 = tmp_path / "stego.png"
    out = tmp_path / "heatmap.png"

    arr1 = np.full((10, 10, 3), 100, dtype=np.uint8)
    Image.fromarray(arr1).save(p1)
    Image.fromarray(arr1).save(p2)

    same_res = np.array(tempc(p1, p2))
    assert np.all(same_res == same_res[0, 0])

    arr2 = arr1.copy()
    arr2[5, 5] = [200, 200, 200]
    Image.fromarray(arr2).save(p2)

    diff_res = tempc(p1, p2, output_path=out)
    diff_arr = np.array(diff_res)
    assert out.exists()
    assert not np.array_equal(diff_arr[5, 5], diff_arr[0, 0])


def test_tempc_negative_different_sizes_and_missing(tmp_path):
    p1 = tmp_path / "small.png"
    p2 = tmp_path / "large.png"
    Image.new("RGB", (10, 10)).save(p1)
    Image.new("RGB", (20, 20)).save(p2)

    with pytest.raises(ValueError, match="Размеры разные"):
        tempc(p1, p2)

    with pytest.raises(FileNotFoundError):
        tempc(p1, tmp_path / "missing.png")