"""Unit tests for the file-system tools."""

from __future__ import annotations

import platform

import pytest

from neonagent.mcp_servers.files import _validate_path


class TestPathValidation:
    """Tests for blocked-path enforcement."""

    @pytest.mark.skipif(platform.system() != "Windows", reason="Windows paths")
    def test_windows_blocked_paths(self) -> None:
        with pytest.raises(PermissionError, match="protected area"):
            _validate_path("C:\\Windows\\System32\\cmd.exe")

        with pytest.raises(PermissionError, match="protected area"):
            _validate_path("C:\\Program Files\\evil.exe")

    @pytest.mark.skipif(platform.system() == "Windows", reason="Unix paths")
    def test_unix_blocked_paths(self) -> None:
        with pytest.raises(PermissionError, match="protected area"):
            _validate_path("/usr/bin/python")

        with pytest.raises(PermissionError, match="protected area"):
            _validate_path("/etc/passwd")

    def test_user_path_allowed(self) -> None:
        # temp dir should not be in any blocked prefix
        import tempfile
        resolved = _validate_path(tempfile.gettempdir())
        assert resolved.exists()
