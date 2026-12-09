"""Autostart: a launchd template with placeholders (no personal paths) and make targets that render and load it."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TPL = ROOT / "deploy" / "com.hippophile.details.plist.in"
MAKE = (ROOT / "Makefile").read_text()


def test_template_has_placeholders_and_no_personal_path():
    t = TPL.read_text()
    assert "@REPO@" in t and "@HOME@" in t
    assert "/Users/" not in t, "the template must not carry a username"
    assert "HF_TOKEN" not in t and "DATABASE_URL" not in t, "no secrets in the file; the app reads .env itself"


def test_template_starts_at_login_and_restarts_when_it_stops():
    t = TPL.read_text()
    assert re.search(r"<key>RunAtLoad</key>\s*<true/>", t)
    assert re.search(r"<key>KeepAlive</key>\s*<dict>\s*<key>SuccessfulExit</key>\s*<false/>", t)
    assert "@REPO@/.venv/bin/python" in t and "<string>details</string>" in t
    assert "details.log" in t


def test_make_has_autostart_on_and_off():
    assert re.search(r"^autostart:", MAKE, re.M) and re.search(r"^autostart-off:", MAKE, re.M)
    assert "plutil -lint" in MAKE and "launchctl bootstrap" in MAKE and "launchctl bootout" in MAKE
