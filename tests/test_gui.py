import pytest

from src import gui


def fake_loader(functions):
    """Возвращает замену load_function со словарём готовых функций."""
    return lambda module_name, func_name: functions[func_name]


def make_files(folder):
    """Создаёт тестовое изображение и секретный файл."""
    cover = folder / "c.png"
    cover.write_bytes(b"x")
    secret = folder / "s.txt"
    secret.write_text("data")
    return cover, secret


def test_run_analysis_ok(tmp_path, monkeypatch):
    img = tmp_path / "a.png"
    img.write_bytes(b"x")
    monkeypatch.setattr(gui, "load_function", fake_loader({
        "rs_analysis": lambda path: 0.25,
    }))
    assert gui.run_analysis(str(img)) == "a.png: заполнено 25.0%"


def test_run_analysis_empty_path():
    with pytest.raises(ValueError):
        gui.run_analysis("")


def test_run_analysis_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        gui.run_analysis(str(tmp_path / "no.png"))


def test_run_hide_ok(tmp_path, monkeypatch):
    cover, secret = make_files(tmp_path)
    monkeypatch.setattr(gui, "load_function", fake_loader({
        "encrypt_data": lambda data, password: data,
        "hide": lambda cover_path, blob, out: None,
    }))
    result = gui.run_hide(str(cover), str(secret), "out.png", "12345678")
    assert result == "Готово: out.png"


def test_run_hide_short_password(tmp_path):
    cover, secret = make_files(tmp_path)
    with pytest.raises(ValueError):
        gui.run_hide(str(cover), str(secret), "out.png", "123")


def test_run_hide_missing_secret(tmp_path):
    cover, _ = make_files(tmp_path)
    missing = str(tmp_path / "no.txt")
    with pytest.raises(FileNotFoundError):
        gui.run_hide(str(cover), missing, "o.png", "12345678")


def test_run_extract_ok(tmp_path, monkeypatch):
    stego = tmp_path / "s.png"
    stego.write_bytes(b"x")
    out = tmp_path / "result.txt"
    monkeypatch.setattr(gui, "load_function", fake_loader({
        "extract": lambda path: b"abc",
        "decrypt_data": lambda blob, password: blob,
    }))
    result = gui.run_extract(str(stego), str(out), "12345678")
    assert out.read_bytes() == b"abc"
    assert "3.0 Б" in result


def test_run_extract_short_password(tmp_path):
    stego = tmp_path / "s.png"
    stego.write_bytes(b"x")
    with pytest.raises(ValueError):
        gui.run_extract(str(stego), "out.txt", "123")


def test_run_extract_not_implemented(tmp_path, monkeypatch):
    stego = tmp_path / "s.png"
    stego.write_bytes(b"x")

    def missing(module_name, func_name):
        raise gui.CliError("не реализована")

    monkeypatch.setattr(gui, "load_function", missing)
    with pytest.raises(gui.CliError):
        gui.run_extract(str(stego), "out.txt", "12345678")


def make_images(folder, names):
    """Создаёт в папке пустые файлы-изображения с заданными именами."""
    for name in names:
        (folder / name).write_bytes(b"x")


def test_parse_threshold_values():
    assert gui.parse_threshold("") == 0.1
    assert gui.parse_threshold("0,5") == 0.5
    with pytest.raises(ValueError):
        gui.parse_threshold("abc")
    with pytest.raises(ValueError):
        gui.parse_threshold("2")


def test_run_batch_ok(tmp_path, monkeypatch):
    make_images(tmp_path, ["a.png", "b.png"])
    monkeypatch.setattr(gui, "load_function", fake_loader({
        "rs_analysis": lambda path: 0.5 if path.endswith("b.png") else 0.05,
    }))
    results, summary, threshold = gui.run_batch(str(tmp_path), "")
    assert len(results) == 2
    assert summary["suspicious_names"] == ["b.png"]
    assert threshold == 0.1


def test_run_batch_empty_folder(tmp_path):
    with pytest.raises(ValueError):
        gui.run_batch(str(tmp_path))


def test_run_batch_missing_folder(tmp_path):
    with pytest.raises(NotADirectoryError):
        gui.run_batch(str(tmp_path / "nope"))


def test_run_batch_not_implemented(tmp_path, monkeypatch):
    make_images(tmp_path, ["a.png"])

    def missing(module_name, func_name):
        raise gui.CliError("не реализована")

    monkeypatch.setattr(gui, "load_function", missing)
    with pytest.raises(gui.CliError):
        gui.run_batch(str(tmp_path))


def test_format_batch_summary():
    summary = {"total": 2, "suspicious": 1, "average_fill": 0.275,
               "suspicious_names": ["b.png"]}
    text = gui.format_batch_summary(summary)
    assert "Проверено файлов: 2" in text
    assert "b.png" in text
