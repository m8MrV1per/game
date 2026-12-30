from unittest.mock import patch

from app import main


def test_duplicate_launch(capsys,tmp_path,monkeypatch):
    monkeypatch.setattr("app.__file__",str(tmp_path/"app.py"))
    with patch("app.lock_world",side_effect=PermissionError), patch("app.create_app") as create:
        assert main() == 1
        create.assert_not_called()
        assert "уже запущен" in capsys.readouterr().out