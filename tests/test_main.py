import pytest

import main


def make_image(folder, name="a.png"):
    path = folder / name
    path.write_bytes(b"x")
    return path


def test_load_function_missing():
    with pytest.raises(main.CliError):
        main.load_function("crypto", "no_such_function")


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