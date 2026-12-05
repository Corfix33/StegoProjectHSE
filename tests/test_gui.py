import sys
import types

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
    fake = types.ModuleType("src.analyzer")
    fake.rs_analysis = lambda path: 0.25
    monkeypatch.setitem(sys.modules, "src.analyzer", fake)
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

