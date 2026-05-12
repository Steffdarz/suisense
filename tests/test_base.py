"""Tests for collectors/base.py — session factory and retry policy."""

from unittest.mock import patch

import pytest
import requests

from suisense.collectors.base import (
    USER_AGENT,
    _RETRY_POLICY,
    make_session,
)


class TestUserAgent:
    def test_contains_project_name(self):
        assert "SuiSense" in USER_AGENT

    def test_contains_github_url(self):
        assert "github.com/Steffdarz/suisense" in USER_AGENT


class TestRetryPolicy:
    def test_total_retries(self):
        assert _RETRY_POLICY.total == 3

    def test_connect_retries(self):
        assert _RETRY_POLICY.connect == 2

    def test_read_retries(self):
        assert _RETRY_POLICY.read == 2

    def test_backoff_factor(self):
        assert _RETRY_POLICY.backoff_factor == 0.5

    def test_status_forcelist(self):
        assert set(_RETRY_POLICY.status_forcelist) == {429, 500, 502, 503, 504}

    def test_allowed_methods(self):
        allowed = _RETRY_POLICY.allowed_methods
        assert "GET" in allowed


class TestMakeSession:
    def test_returns_session(self):
        s = make_session()
        assert isinstance(s, requests.Session)

    def test_user_agent_header(self):
        s = make_session()
        assert s.headers["User-Agent"] == USER_AGENT

    def test_https_adapter_mounted(self):
        s = make_session()
        adapter = s.get_adapter("https://example.com")
        assert adapter is not None

    def test_http_adapter_mounted(self):
        s = make_session()
        adapter = s.get_adapter("http://example.com")
        assert adapter is not None
