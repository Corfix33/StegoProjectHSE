import matplotlib
matplotlib.use("Agg")

import numpy as np
import pytest
from PIL import Image


@pytest.fixture
def clean_smooth_img(tmp_path):
    x = np.linspace(0, 4 * np.pi, 64)
    y = np.linspace(0, 4 * np.pi, 64)
    xx, yy = np.meshgrid(x, y)
    r = (128 + 100 * np.sin(xx) * np.cos(yy)).astype(np.uint8)
    g = (128 + 100 * np.cos(xx) * np.sin(yy)).astype(np.uint8)
    b = (128 + 80 * np.sin(xx + yy)).astype(np.uint8)
    arr = np.stack([r, g, b], axis=2)

    path = tmp_path / "smooth.png"
    Image.fromarray(arr, mode="RGB").save(path)
    return path


@pytest.fixture
def broken_img(tmp_path):
    path = tmp_path / "broken.png"
    path.write_text("это не картинка", encoding="utf-8")
    return path