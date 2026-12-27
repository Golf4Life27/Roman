"""Read-only (Dec 27): numbers for the test 36 and 39 calls and the slot plan. Uploads nothing."""
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from romanfeed.publish import shorts_styles as ss
from romanfeed.publish.stats import FORMAT_LABELS, _query, analytics_client
from romanfeed.publish.youtube import client
from romanfeed.state import Ledger

CT = timezone(timedelta(hours=-6))
yt, yta = client(), analytics_client()
today = date.today()
print(f"read at {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC")
ch = yt.channels().list(part="statistics", mine=True).execute()["items"][0]["statistics"]
print("channel subscribers now:", ch.get("subscriberCount"), "videos:", ch.get("videoCount"))

print("\n== CHANNEL BY DAY (Analytics) ==")
for r in _query(yta, date(2026, 12, 17), today, "views,subscribersGained,subscribersLost", dimensions="day", sort="day"):
    print(r["day"], "views", r["views"], "+%s -%s" % (r["subscribersGained"], r["subscribersLost"]))
print("\n== SHORTS BY DAY (Analytics) ==")
for r in _query(yta, date(2026, 12, 17), today, "views,subscribersGained,subscribersLost", dimensions="day,creatorContentType", sort="day"):
    if FORMAT_LABELS.get(r["creatorContentType"], r["creatorContentType"]) == "Shorts":
        print(r["day"], "views", r["views"], "+%s -%s" % (r["subscribersGained"], r["subscribersLost"]))


def kind(s):
    return ("story" if s.story else f"part {s.part}" if s.part else "fly-into" if s.fly else "sky event" if s.sky
            else "how long to reach" if s.reach else "scale" if s.scale else "roman" if s.roman
            else "imagined world" if s.imagined else "regular hook" if s.style == "hook" else "calm")


def ctday(s):
    t = datetime.fromisoformat(s.posted.replace("Z", "+00:00"))
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return t.astimezone(CT).date()


with Ledger("data/state.db") as led:
    rows = ss.collect(yt, yta, led, "deep-space-ambient", date(2026, 12, 14), today)
print(f"\n== EVERY SHORT POSTED SINCE DEC 14 ({len(rows)}) == day CT | kind | live views | Analytics views | subs | title")
for s in sorted(rows, key=lambda s: s.posted):
    print(ctday(s), "|", kind(s), "|", s.public_views, "|", s.views, "|", s.subs, "|", s.title[:70])


def group(label, sel):
    n = len(sel); lv = sum(s.public_views for s in sel); v = sum(s.views for s in sel); g = sum(s.subs for s in sel)
    print(f"  {label}: {n} Shorts, live views {lv} ({lv / max(1, n):.0f} each), Analytics views {v}, subs {g}, per 1,000 {1000 * g / v if v else 0:.1f}")


print("\n== TEST 36: supermoon (sky event) Shorts Dec 19-23 CT vs regular hook Shorts same days ==")
win = [s for s in rows if date(2026, 12, 19) <= ctday(s) <= date(2026, 12, 23)]
group("sky event", [s for s in win if kind(s) == "sky event"])
group("regular hook", [s for s in win if kind(s) == "regular hook"])
group("imagined world", [s for s in win if kind(s) == "imagined world"])
group("all other Shorts", [s for s in win if kind(s) != "sky event"])

print("\n== TEST 39: reach Shorts Dec 17-26 CT vs usual Shorts same days ==")
win = [s for s in rows if date(2026, 12, 17) <= ctday(s) <= date(2026, 12, 26)]
group("how long to reach", [s for s in win if kind(s) == "how long to reach"])
group("usual (regular hook + calm + imagined)", [s for s in win if kind(s) in ("regular hook", "calm", "imagined world")])
group("regular hook only", [s for s in win if kind(s) == "regular hook"])
group("all other Shorts", [s for s in win if kind(s) != "how long to reach"])

print("\n== EVERY KIND, Shorts posted Dec 17-26 CT ==")
by = defaultdict(list)
for s in win:
    by[kind(s)].append(s)
for k in sorted(by, key=lambda k: -sum(x.subs for x in by[k])):
    group(k, by[k])
