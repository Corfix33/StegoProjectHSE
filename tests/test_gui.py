import pytest

from src import gui


def test_run_analysis_ok(tmp_path, monkeypatch):
    img = tmp_path / "a.png"
    img.write_bytes(b"x")
    import sys
    import types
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