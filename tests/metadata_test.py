import pytest
from PIL import Image, PngImagePlugin, UnidentifiedImageError

from src.analyzer import del_md, read_md

# --- read_md ---

def test_read_md_positive(tmp_path):
    path = tmp_path / "with_meta.png"
    img = Image.new("RGB", (10, 10), color=(120, 130, 140))

    pnginfo = PngImagePlugin.PngInfo()
    pnginfo.add_text("Author", "Ivan  ")
    pnginfo.add_text("Comment", "Test\x00")

    exif = Image.Exif()
    exif[271] = "TestCamera"

    img.save(path, pnginfo=pnginfo, exif=exif, dpi=(96, 96))

    meta = read_md(path)
    assert meta["Author"] == "Ivan"
    assert meta["Comment"] == "Test"
    assert meta["Make"] == "TestCamera"
    assert "dpi" not in meta
    assert "exif" not in meta


def test_read_md_negative_missing_and_broken_file(tmp_path, broken_img):
    with pytest.raises(FileNotFoundError):
        read_md(tmp_path / "no_such_file.png")

    with pytest.raises(UnidentifiedImageError):
        read_md(broken_img)

# --- del_md ---

def test_del_md_positive_rgb_and_palette(tmp_path):
    src = tmp_path / "src.png"
    dst = tmp_path / "clean.png"

    pnginfo = PngImagePlugin.PngInfo()
    pnginfo.add_text("Author", "SecretUser")
    Image.new("RGB", (10, 10), (10, 20, 30)).save(src, pnginfo=pnginfo)

    del_md(src, dst)
    assert dst.exists()
    assert read_md(dst) == {}

    src_p = tmp_path / "palette.png"
    dst_p = tmp_path / "palette_clean.png"
    Image.new("RGB", (10, 10), (200, 100, 50)).convert("P").save(
        src_p, pnginfo=pnginfo
    )

    del_md(src_p, dst_p)
    with Image.open(dst_p) as cleaned:
        assert cleaned.mode == "RGB"
    assert read_md(dst_p) == {}


def test_del_md_negative_missing_and_broken_file(tmp_path, broken_img):
    out = tmp_path / "out.png"

    with pytest.raises(FileNotFoundError):
        del_md(tmp_path / "missing.png", out)

    with pytest.raises(UnidentifiedImageError):
        del_md(broken_img, out)