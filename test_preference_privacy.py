"""Preference privacy tests (2026-08-24).

Run: python test_preference_privacy.py  (sqlite)

Born from a live incident: a drill_scope preference on the founder's
account carried a fact about her HUSBAND ("남편: 50페이지 법조항..."),
fossilized weeks earlier, and Theo recited it back — citing 'Standing
preferences' by name and asking whether both of them use the service.

Claims under test: drill_* preference keys are blocked for
companion-lane users (loudly, with an event); legacy users keep them;
the preferences block rendered into BOTH prompts carries the
containment footer (this-user-only, never cite the list, never ask
about other users); the operator can list and delete a preference by
key, and a deleted key leaves the prompt.
"""

import asyncio
import json
import os
import tempfile

os.environ.pop("DATABASE_URL", None)
os.environ["TUTOR_USER_ID"] = "jm"
os.environ["TUTOR_USER_PHONE"] = "+15550001111"
os.environ.pop("TWILIO_ACCOUNT_SID", None)
os.environ["CRON_SECRET"] = "sek"

import db  # noqa: E402

db.DB_PATH = os.path.join(tempfile.mkdtemp(), "test_pref_priv.db")
db.init_db()

import analyze_turn  # noqa: E402
import coach  # noqa: E402
import sms  # noqa: E402
from aiohttp.test_utils import make_mocked_request  # noqa: E402

PASS = []


def check(name, cond):
    print(f"  {'✅' if cond else '❌'} {name}")
    PASS.append(bool(cond))


def hit(method, path):
    async def go():
        return await coach._preference_admin_handler(
            make_mocked_request(method, path))
    return asyncio.run(go())


print("drill_* keys blocked for companion-lane users")
db.ensure_user_profile_row("comp")
db.enable_tracks("comp")
db.save_sms_message("comp", "user",
                    "my husband practices those 50 pages daily", "in")
analyze_turn._apply("comp", {"preferences": [
    {"key": "drill_scope",
     "value": "husband: 50 pages of statutes on demand",
     "evidence_quote": "husband practices those 50 pages"},
    {"key": "opening", "value": "no greetings",
     "evidence_quote": "my husband practices"},
]}, "c1")
prefs = db.get_user_preferences("comp")
check("drill_scope blocked", "drill_scope" not in prefs)
check("blocked loudly", any(r["kind"] == "preference_key_blocked"
                            for r in db.get_events("comp", limit=20)))
check("non-drill key still applies", "opening" in prefs)

print("legacy users keep drill content keys")
db.ensure_user_profile_row("leg")
db.save_sms_message("leg", "user", "focus drills on Article I", "in")
analyze_turn._apply("leg", {"preferences": [
    {"key": "drill_scope", "value": "Article I focus",
     "evidence_quote": "focus drills on Article I"}]}, "c2")
check("legacy drill_scope applied",
      "drill_scope" in db.get_user_preferences("leg"))

print("containment footer rides the rendered prompt")
prompt, _ = sms._build_companion_prompt("comp")
check("this-user-only rule", "never treat them as facts about anyone "
      "else" in prompt)
check("never-cite + never-ask rules",
      "never cite this list" in prompt
      and "Never ask who else uses you" in prompt)

print("operator list + delete")
r = hit("GET", "/debug/preference?secret=sek&user_id=comp")
check("list shows the row with evidence",
      "opening" in json.loads(r.text)["preferences"])
r = hit("POST", "/debug/preference?secret=sek&user_id=comp"
              "&delete=opening")
check("delete removes rows", json.loads(r.text)["deleted_rows"] >= 1
      and "opening" not in db.get_user_preferences("comp"))
prompt, _ = sms._build_companion_prompt("comp")
check("deleted key gone from the prompt", "no greetings" not in prompt)
check("bad secret refused",
      hit("GET", "/debug/preference?secret=no&user_id=comp").status
      == 403)

print(f"\n{sum(PASS)}/{len(PASS)} passed")
raise SystemExit(0 if all(PASS) else 1)
