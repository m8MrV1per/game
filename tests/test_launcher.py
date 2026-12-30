import errno
from unittest.mock import patch

from app import main


def test_duplicate_launch(capsys):
    with patch("app.socket.socket") as sock, patch("app.create_app") as create:
        sock.return_value.__enter__.return_value.bind.side_effect = OSError(errno.EADDRINUSE, "busy")
        assert main() == 1
        create.assert_not_called()
        assert "Ctrl+C" in capsys.readouterr().out