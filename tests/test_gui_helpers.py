import pytest

from src import gui_helpers as h


def make_files(folder, *names):
    for name in names:
        (folder / name).write_bytes(b"x")


def fake_loader(functions):
    return lambda module_name, func_name: functions[func_name]


def not_implemented(module_name, func_name):
    raise h.CliError("не реализована")


def test_load_function_ok():
    assert h.load_function("gui_helpers", "format_percent")(0.5) == "50.0%"


def test_load_function_missing():
    with pytest.raises(h.CliError):
        h.load_function("crypto", "no_such_function")


def test_validate_file_ok(tmp_path):
    make_files(tmp_path, "a.png")
    path = tmp_path / "a.png"
    assert h.validate_file(str(path), h.IMAGE_EXTENSIONS) == path


def test_validate_file_missing(tmp_path):
    with pytest.raises(FileNotFoundError):
        h.validate_file(str(tmp_path / "no.png"))


def test_validate_file_bad_extension(tmp_path):
    make_files(tmp_path, "a.txt")
    with pytest.raises(ValueError):
        h.validate_file(str(tmp_path / "a.txt"), h.IMAGE_EXTENSIONS)


def test_validate_password():
    assert h.validate_password("12345678") == "12345678"
    with pytest.raises(ValueError):
        h.validate_password("123")


def test_validate_output():
    assert h.validate_output(" out.png ") == "out.png"
    with pytest.raises(ValueError):
        h.validate_output("  ")


def test_format_percent():
    assert h.format_percent(0.125) == "12.5%"
    with pytest.raises(ValueError):
        h.format_percent(1.5)


def test_parse_threshold_ok():
    assert h.parse_threshold("") == h.DEFAULT_THRESHOLD
    assert h.parse_threshold("0,5") == 0.5


@pytest.mark.parametrize("text", ["abc", "2", "-0.1"])
def test_parse_threshold_bad(text):
    with pytest.raises(ValueError):
        h.parse_threshold(text)


def test_collect_images_ok(tmp_path):
    make_files(tmp_path, "b.png", "a.jpg", "note.txt")
    names = [p.name for p in h.collect_images(str(tmp_path))]
    assert names == ["a.jpg", "b.png"]


def test_collect_images_not_a_folder(tmp_path):
    with pytest.raises(NotADirectoryError):
        h.collect_images(str(tmp_path / "nope"))


def test_aggregate_batch_results_ok():
    data = [{"name": "a.png", "fill": 0.0}, {"name": "b.png", "fill": 0.5}]
    res = h.aggregate_batch_results(data)
    assert res["total"] == 2
    assert res["suspicious_names"] == ["b.png"]
    assert res["average_fill"] == 0.25


def test_aggregate_batch_results_empty():
    with pytest.raises(ValueError):
        h.aggregate_batch_results([])


def test_format_summary():
    summary = {"total": 2, "suspicious": 1, "average_fill": 0.275,
               "suspicious_names": ["b.png"]}
    text = h.format_summary(summary)
    assert "Проверено: 2" in text
    assert "  - b.png" in text


def test_format_summary_bad_average():
    summary = {"total": 1, "suspicious": 0, "average_fill": 2,
               "suspicious_names": []}
    with pytest.raises(ValueError):
        h.format_summary(summary)


def test_hide_file_ok(tmp_path, monkeypatch):
    make_files(tmp_path, "c.png", "s.txt")
    monkeypatch.setattr(h, "load_function", fake_loader({
        "encrypt": lambda data, password: data,
        "hide": lambda cover, blob, out: None}))
    args = (str(tmp_path / "c.png"), str(tmp_path / "s.txt"), "o.png")
    assert h.hide_file(*args, "12345678") == "Готово: o.png"


def test_hide_file_errors(tmp_path):
    make_files(tmp_path, "c.png")
    cover = str(tmp_path / "c.png")
    with pytest.raises(FileNotFoundError):
        h.hide_file(cover, str(tmp_path / "no.txt"), "o.png", "12345678")
    make_files(tmp_path, "s.txt")
    with pytest.raises(ValueError):
        h.hide_file(cover, str(tmp_path / "s.txt"), "o.png", "123")


def test_extract_file_ok(tmp_path, monkeypatch):
    make_files(tmp_path, "s.png")
    out = tmp_path / "result.txt"
    monkeypatch.setattr(h, "load_function", fake_loader({
        "extract": lambda path: b"abc",
        "decrypt": lambda blob, password: blob}))
    result = h.extract_file(str(tmp_path / "s.png"), str(out), "12345678")
    assert out.read_bytes() == b"abc"
    assert "3 байт" in result


def test_extract_file_errors(tmp_path, monkeypatch):
    make_files(tmp_path, "s.png")
    stego = str(tmp_path / "s.png")
    with pytest.raises(ValueError):
        h.extract_file(stego, "out.txt", "123")
    monkeypatch.setattr(h, "load_function", not_implemented)
    with pytest.raises(h.CliError):
        h.extract_file(stego, "out.txt", "12345678")


def test_analyze_image_ok(tmp_path, monkeypatch):
    make_files(tmp_path, "a.png")
    monkeypatch.setattr(h, "load_function", fake_loader({
        "rs_analys": lambda path: {"avg": 25.0},
        "all_analyz": lambda path, orig=None: {"rs": {"avg": 25.0}},
        "export_html": lambda result, report: None}))
    img = str(tmp_path / "a.png")
    assert h.analyze_image(img) == "a.png: заполнено 25.0%"
    assert "Отчёт сохранён: r.html" in h.analyze_image(img, "r.html")


def test_analyze_image_missing(tmp_path):
    with pytest.raises(FileNotFoundError):
        h.analyze_image(str(tmp_path / "no.png"))


def test_batch_check_ok(tmp_path, monkeypatch):
    make_files(tmp_path, "a.png", "b.png")
    monkeypatch.setattr(h, "load_function", fake_loader({
        "rs_analys": lambda path: {
            "avg": 50.0 if path.endswith("b.png") else 5.0}}))
    results, summary = h.batch_check(str(tmp_path))
    assert len(results) == 2
    assert summary["suspicious_names"] == ["b.png"]
    assert summary["threshold"] == h.DEFAULT_THRESHOLD


def test_batch_check_empty_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(h, "load_function", fake_loader({
        "rs_analys": lambda path: {"avg": 50.0}}))
    with pytest.raises(ValueError):
        h.batch_check(str(tmp_path))
