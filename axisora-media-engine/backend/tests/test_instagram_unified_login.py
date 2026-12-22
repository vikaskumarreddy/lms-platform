from urllib.parse import parse_qs, urlparse
from unittest.mock import patch

from app.services.publishing_engine import build_instagram_oauth_url


def test_instagram_unified_login_uses_config_id():
    def fake_cred(_db, key, default=""):
        vals = {
            "INSTAGRAM_APP_ID": "999888777",
            "INSTAGRAM_CONFIG_ID": "123456789012",
            "INSTAGRAM_REDIRECT_URI": "https://studio.axisoraforge.in/api/publishing/oauth/instagram/callback",
            "INSTAGRAM_GRAPH_VERSION": "v21.0",
        }
        return vals.get(key, default)

    with patch("app.services.publishing_engine.get_credential", side_effect=fake_cred):
        res = build_instagram_oauth_url("state-xyz", db=None)
    assert res["configured"] is True
    q = parse_qs(urlparse(res["auth_url"]).query)
    assert q["client_id"] == ["999888777"]
    assert q["config_id"] == ["123456789012"]
    assert q["override_default_response_type"] == ["true"]
    assert "scope" not in q


def test_instagram_oauth_message_guides_token_connect_when_unset():
    with patch("app.services.publishing_engine.get_credential", return_value=""):
        res = build_instagram_oauth_url("state-xyz", db=None)
    assert res["configured"] is False
    assert "INSTAGRAM_ACCESS_TOKEN" in res["message"]
