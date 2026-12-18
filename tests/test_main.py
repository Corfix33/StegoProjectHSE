import argparse

import pytest

import main
from src import gui_helpers as h


def make_image(folder, name="a.png"):
    path = folder / name
    path.write_bytes(b"x")
    return str(path)


def test_get_password_from_args():
    assert main.get_password(argparse.Namespace(password="12345678")) \
        == "12345678"


def test_get_password_asks_user(monkeypatch):
    monkeypatch.setattr(main.getpass, "getpass", lambda prompt: "secret")
    assert main.get_password(argparse.Namespace(password=None)) == "secret"


def test_parser_reads_analyze_args():
    args = main.build_parser().parse_args(["analyze", "a.png", "-r", "r.html"])
    assert (args.image, args.report) == ("a.png", "r.html")


def test_parser_requires_command():
    with pytest.raises(SystemExit):
        main.build_parser().parse_args([])


def test_main_analyze_ok(tmp_path, monkeypatch, capsys):
    img = make_image(tmp_path)
    monkeypatch.setattr(h, "load_function",
                        lambda m, f: lambda p: {"avg": 25.0})
    assert main.main(["analyze", img]) == 0
    assert "25.0%" in capsys.readouterr().out


def test_main_missing_file_returns_error(capsys):
    assert main.main(["analyze", "no_such_file.png"]) == 1
    assert "Ошибка" in capsys.readouterr().err


def test_main_not_implemented_returns_error(tmp_path, monkeypatch, capsys):
    def missing(module_name, func_name):
        raise h.CliError("не реализована")

    monkeypatch.setattr(h, "load_function", missing)
    assert main.main(["analyze", make_image(tmp_path)]) == 1
    assert "не реализована" in capsys.readouterr().err


def test_main_batch_ok(tmp_path, monkeypatch, capsys):
    make_image(tmp_path, "a.png")
    make_image(tmp_path, "b.png")
    monkeypatch.setattr(h, "load_function",
                        lambda m, f: lambda p: {"avg": 50.0})
    assert main.main(["batch", str(tmp_path)]) == 0
    assert "Подозрительных: 2" in capsys.readouterr().out


def test_main_hide_and_extract(tmp_path, monkeypatch, capsys):
    cover = make_image(tmp_path)
    secret = tmp_path / "s.txt"
    secret.write_text("data")
    out = tmp_path / "result.txt"
    funcs = {"encrypt": lambda data, password: data,
             "hide": lambda cover_path, blob, out_path: None,
             "extract": lambda path: b"abc",
             "decrypt": lambda blob, password: blob}
    monkeypatch.setattr(h, "load_function", lambda m, f: funcs[f])
    assert main.main(["hide", cover, str(secret), "-o", "o.png",
                      "-p", "12345678"]) == 0
    assert main.main(["extract", cover, "-o", str(out),
                      "-p", "12345678"]) == 0
    assert out.read_bytes() == b"abc"


def test_main_short_password_returns_error(tmp_path, capsys):
    code = main.main(["extract", make_image(tmp_path), "-o", "o.txt",
                      "-p", "123"])
    assert code == 1
    assert "Пароль" in capsys.readouterr().err
