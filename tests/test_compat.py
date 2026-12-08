import json

from tunebox import compat


def test_ee_blocklist_fix(tmp_path, monkeypatch):
    d = tmp_path / "ee"
    d.mkdir()
    (d / "A.json").write_text(json.dumps({"output": {"blocklist": ["Spotify"]}}))
    (d / "B.json").write_text(json.dumps({"output": {"blocklist": ["tunebox"]}}))
    monkeypatch.setattr(compat, "ee_preset_dirs", lambda: [d])
    assert [p.name for p in compat.ee_missing()] == ["A.json"]
    assert [p.name for p in compat.ee_fix()] == ["A.json"]
    assert json.loads((d / "A.json").read_text())["output"]["blocklist"] == ["Spotify", "tunebox"]
    assert (d / "A.json.bak-tunebox").exists()
    assert compat.ee_missing() == []
