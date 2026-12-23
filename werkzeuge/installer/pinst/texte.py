"""Sprache der Oberfläche: T(deutsch, englisch) liefert den Text der gewählten Sprache."""
import locale
import os

_SPRACHE = ["de"]


def system_sprache():
    for v in ("P_TEST_SPRACHE", "LC_ALL", "LANG"):
        w = os.environ.get(v, "")
        if w:
            return "de" if w.lower().startswith("de") else "en"
    try:
        import subprocess
        r = subprocess.run(["defaults", "read", "-g", "AppleLocale"], capture_output=True, text=True)
        if r.stdout:
            return "de" if r.stdout.lower().startswith("de") else "en"
    except Exception:
        pass
    try:
        w = locale.getlocale()[0] or ""
        return "de" if w.lower().startswith("de") else "en"
    except Exception:
        return "de"


def setzen(spr):
    _SPRACHE[0] = "en" if spr == "en" else "de"


def sprache():
    return _SPRACHE[0]


def T(de, en):
    return de if _SPRACHE[0] == "de" else en
