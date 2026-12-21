"""Security tests verifying strict read-only guarantees and secret redaction."""

import pytest

from app.utils.security import (
    ALLOWED_AGENT_TOOLS,
    FORBIDDEN_ACTIONS,
    ReadOnlyViolationError,
    assert_tool_allowed,
    redact_secrets,
    sanitize_identifier,
)


def test_allowlisted_read_only_tools_pass():
    for tool in ALLOWED_AGENT_TOOLS:
        assert_tool_allowed(tool)


@pytest.mark.parametrize("bad_action", sorted(FORBIDDEN_ACTIONS))
def test_forbidden_mutating_actions_are_blocked(bad_action: str):
    with pytest.raises(ReadOnlyViolationError):
        assert_tool_allowed(bad_action)


def test_unknown_tool_is_blocked_by_default():
    with pytest.raises(ReadOnlyViolationError):
        assert_tool_allowed("arbitrary_shell_exec")


def test_secret_redaction_strips_keys():
    raw = "Error using api_key=AIzaSyA1234567890123456789012345 and password=supersecret"
    cleaned = redact_secrets(raw)
    assert "AIzaSyA1234567890123456789012345" not in cleaned
    assert "supersecret" not in cleaned
    assert "[REDACTED]" in cleaned


def test_sanitize_identifier_strips_injection_chars():
    assert sanitize_identifier("ano-1234; DROP TABLE") == "ano-1234DROPTABLE"
