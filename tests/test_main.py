import argparse

import pytest

import main


def make_image(folder, name="a.png"):
    path = folder / name
    path.write_bytes(b"x")
    return path


def fake_loader(functions):
    return lambda module_name, func_name: functions[func_name]


def test_load_function_ok():
    format_size = main.load_function("gui_helpers", "format_size")
    assert format_size(1024) == "1.0 КБ"


def test_load_function_missing():
    with pytest.raises(main.CliError):
        main.load_function("crypto", "no_such_function")


def test_get_password_from_args():
    args = argparse.Namespace(password="12345678")
    assert main.get_password(args) == "12345678"


def test_get_password_too_short():
    args = argparse.Namespace(password="123")
    with pytest.raises(ValueError):
        main.get_password(args)


def test_parser_requires_command():
    with pytest.raises(SystemExit):
        main.build_parser().parse_args([])


def test_parser_reads_analyze_args():
    args = main.build_parser().parse_args(["analyze", "a.png", "-r", "r.html"])
    assert args.image == "a.png"
    assert args.report == "r.html"


def test_main_missing_file_returns_error(capsys):
    assert main.main(["analyze", "no_such_file.png"]) == 1
    assert "Ошибка" in capsys.readouterr().err


def test_main_analyze_ok(tmp_path, monkeypatch, capsys):
    img = make_image(tmp_path)
    monkeypatch.setattr(main, "load_function", lambda m, f: lambda p: 0.25)
    assert main.main(["analyze", str(img)]) == 0
    assert "25.0%" in capsys.readouterr().out


def test_main_analyze_not_implemented(tmp_path, monkeypatch, capsys):
    img = make_image(tmp_path)

    def fake_load(module_name, func_name):
        raise main.CliError("пока не реализована")

    monkeypatch.setattr(main, "load_function", fake_load)
    assert main.main(["analyze", str(img)]) == 1
    assert "пока не реализована" in capsys.readouterr().err


def test_main_batch_ok(tmp_path, monkeypatch, capsys):
    make_image(tmp_path, "a.png")
    make_image(tmp_path, "b.png")
    monkeypatch.setattr(main, "load_function", lambda m, f: lambda p: 0.5)
    assert main.main(["batch", str(tmp_path)]) == 0
    assert "Подозрительных: 2" in capsys.readouterr().out


def test_main_batch_empty_folder(tmp_path, capsys):
    assert main.main(["batch", str(tmp_path)]) == 1
    assert "Ошибка" in capsys.readouterr().err


def test_main_hide_ok(tmp_path, monkeypatch, capsys):
    cover = make_image(tmp_path)
    secret = tmp_path / "s.txt"
    secret.write_text("data")
    monkeypatch.setattr(main, "load_function", fake_loader({
        "encrypt_data": lambda data, password: data,
        "hide": lambda cover_path, blob, out: None,
    }))
    code = main.main(["hide", str(cover), str(secret),
                      "-o", "out.png", "-p", "12345678"])
    assert code == 0
    assert "Готово" in capsys.readouterr().out


def test_main_hide_missing_secret(tmp_path, capsys):
    cover = make_image(tmp_path)
    code = main.main(["hide", str(cover), str(tmp_path / "no.txt"),
                      "-o", "out.png", "-p", "12345678"])
    assert code == 1
    assert "Ошибка" in capsys.readouterr().err


def test_main_extract_ok(tmp_path, monkeypatch, capsys):
    stego = make_image(tmp_path)
    out = tmp_path / "result.txt"
    monkeypatch.setattr(main, "load_function", fake_loader({
        "extract": lambda path: b"abc",
        "decrypt_data": lambda blob, password: blob,
    }))
    code = main.main(["extract", str(stego), "-o", str(out),
                      "-p", "12345678"])
    assert code == 0
    assert out.read_bytes() == b"abc"


def test_main_extract_short_password(tmp_path, capsys):
    stego = make_image(tmp_path)
    code = main.main(["extract", str(stego), "-o", "out.txt", "-p", "123"])
    assert code == 1
    assert "Ошибка" in capsys.readouterr().err
