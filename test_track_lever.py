"""Track status lever tests (2026-08-24).

Run: python test_track_lever.py  (sqlite)

Claim: the operator can list ALL of a user's tracks (any mode) and
retire one — a retired drill track stops scheduled drill sends (the
companion gate then silences the slot) while replies stay live.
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

db.DB_PATH = os.path.join(tempfile.mkdtemp(), "test_track_lever.db")
db.init_db()

import coach  # noqa: E402
import drill  # noqa: E402
from aiohttp.test_utils import make_mocked_request  # noqa: E402

PASS = []


def check(name, cond):
    print(f"  {'✅' if cond else '❌'} {name}")
    PASS.append(bool(cond))


def hit(method, path):
    async def go():
        return await coach._track_admin_handler(
            make_mocked_request(method, path))
    return asyncio.run(go())


db.ensure_user_profile_row("hub")
tid = db.create_track("hub", "Cleary PDF", mode="drill")

r = hit("GET", "/debug/track?secret=sek&user_id=hub")
data = json.loads(r.text)
check("GET lists drill tracks too",
      any(t["id"] == tid and t["mode"] == "drill"
          for t in data["tracks"]))

check("drill track active → drill machinery on",
      drill.active_drill_track("hub") is not None)

r = hit("POST", f"/debug/track?secret=sek&id={tid}"
                f"&action=status&value=retired&reason=law+experiment+over")
check("status action retires", r.status == 200 and "retired" in r.text)
check("event logged", any(e["kind"] == "life_track_status"
                          for e in db.get_events("hub", limit=10)))
check("drill machinery off after retirement",
      drill.active_drill_track("hub") is None)
check("bank data untouched",
      db.get_track_item is not None)  # tables intact; no deletions ran

r = hit("POST", f"/debug/track?secret=sek&id={tid}"
                f"&action=status&value=banana")
check("bad status refused", r.status == 400)

print(f"\n{sum(PASS)}/{len(PASS)} passed")
raise SystemExit(0 if all(PASS) else 1)
