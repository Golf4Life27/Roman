"""Hook-style against calm Shorts, measured per Short.

Every other Short of the Oct 31 test was read in the hook style and tagged
``hook-style`` (romanfeed/shorts.py). This pulls each Short posted since a
date from the ledger, reads its tags and live view count from the Data API
and its Analytics numbers (views, average view length, subscribers gained),
and sums them per style, so the call between the two comes from the numbers.

Sky-event Shorts (romanfeed/sky_events.py, tagged ``sky-event``) and
fly-into Shorts (romanfeed/fly_into.py, tagged ``fly-into``) are different
kinds of Short, so each gets its own section against calm-style Shorts and
stays out of every other line.

Analytics lags two to three days, so a Short posted in the last two days has
public views but little or no Analytics yet; the per-Short lines show both.
Google libraries are imported inside functions only, as in stats.py.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone

from romanfeed.explainer import EXPLAINER_TAG
from romanfeed.fly_into import FLY_TAG
from romanfeed.publish.stats import _query
from romanfeed.sky_events import SKY_TAG
from romanfeed.part2 import PART1_TAG, PART2_TAG, PART_TAG
from romanfeed.reach import REACH_TAG
from romanfeed.rhyme import RHYME_TAG
from romanfeed.roman_first import ROMAN_TAG
from romanfeed.scale import SCALE_TAG
from romanfeed.stories import STORY_TAG
from romanfeed.shorts import (FLY_REASON_TAG, EARLY_SUB_TAG, REASON_SUB_TAG, EMOJI_TITLE_TAG, ANTIC_TAG, END_CARD_TAG, HOOK_TAG, PLAIN_TITLE_TAG, PUNCH_TAG, SHORT_HOOK_TAG, BEST_LINK_TAG, HOOK_TITLE_TAG, HOOK_GENERAL_TAG,
                              asset_from_meta, is_earth)
from romanfeed import refresh as refresh_mod
from romanfeed.why import SUBJECTS, WHY_TAG, subject

STYLES = ("hook", "calm")


@dataclass
class ShortNumbers:
    video_id: str
    posted: str            # created_at from the ledger (UTC)
    title: str
    style: str             # "hook" or "calm"
    earth: bool
    public_views: int      # live, from the Data API
    views: int = 0         # Analytics, lagging
    avg_view_s: float = 0.0
    subs: int = 0
    why: bool = False      # opened on a why question (romanfeed/why.py)
    subject: str = "other"  # nebula, galaxy, cluster or other
    punch: bool = False    # opened with the punch-in zoom (Nov 13-19 test)
    antic: bool = False    # opened with the anticipation reveal (Nov 21-27 test)
    avg_view_pct: float = 0.0  # Analytics: average share of the Short watched
    explainer: bool = False  # one question answered in under a minute (Nov 21-23 test)
    plain_title: bool = False  # titled with the picture's name alone (Nov 16-22 test)
    sky: bool = False      # a sky event this week (Nov 18-25 test)
    fly: bool = False      # a flight into one picture (Nov 21-27 test)
    end_card: bool = False  # ends on the subscribe end card (Nov 21-27 test)
    short_hook: bool = False  # a ~12-15 s hook without the fact (test 29, Dec 8-14)
    best_link: bool = False   # links to the featured 8-hour video (test 26, Dec 9-15)
    hook_title: bool = False  # title opens on a distance or size hook (test 31, Dec 10-16)
    hook_general: bool = False  # ...or on a general hook, no number in the caption (test 32, Dec 11-16)
    early_sub: bool = False  # subscribe line right after the hook (test 34, Dec 13-19)
    reason_sub: bool = False  # subscribe line that gives a reason (test 41, Dec 20-26)
    fly_reason: bool = False  # fly-into plate that gives a reason (test 43, Dec 21-27)
    emoji_title: bool = False  # title ends on one emoji (test 42, Dec 20-26)
    imagined: bool = False  # imagined-world Short (test 44, Dec 22-Jan 4)
    news: bool = False      # a picture released in the last three weeks (test 44)
    scale: bool = False    # a "you are here" scale Short (test 21, from Nov 22)
    reach: bool = False    # a "how long would it take to reach it?" Short (test 22, from Nov 24)
    rhyme: bool = False    # a space rhyme Short for kids, made for kids (test 23, from Nov 26)
    roman: bool = False    # a Roman first-image Short (test 30, from Dec 8)
    part: int = 0          # 1 or 2: half of a "Part 2" pair (test 40, from Dec 19)
    story: bool = False    # a true space story (test 45, Dec 28-Jan 2)

    @property
    def own_kind(self) -> bool:
        """A kind of Short with its own section, kept out of every other test."""
        return (self.sky or self.fly or self.scale or self.reach or self.rhyme or self.roman or bool(self.part)
                or self.story)


def posted_since(ledger, channel: str, since: date) -> list[tuple[str, str, str]]:
    """(youtube_id, created_at, asset_id) for every uploaded Short since `since`, oldest first."""
    rows = ledger.conn.execute(
        "SELECT youtube_id, created_at, asset_id FROM shorts WHERE channel = ? AND youtube_id IS NOT NULL"
        " AND created_at >= ? ORDER BY created_at", (channel, since.isoformat())).fetchall()
    return [(r[0], r[1], r[2]) for r in rows]


def collect(yt, yta, ledger, channel: str, since: date, end: date) -> list[ShortNumbers]:
    posted = posted_since(ledger, channel, since)
    if not posted:
        return []
    # A scheduled Short counts from the time it went public, and one still
    # waiting for its slot has nothing to measure yet.
    times = ledger.publish_times(channel)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    posted = [(v, times[v].replace("Z", "+00:00") if v in times else at, a) for v, at, a in posted
              if times.get(v, "") <= now]
    if not posted:
        return []
    meta = ledger.asset_meta([a for _, _, a in posted])
    info: dict[str, dict] = {}
    ids = [v for v, _, _ in posted]
    for i in range(0, len(ids), 50):
        for item in yt.videos().list(part="snippet,statistics", id=",".join(ids[i:i + 50])).execute().get("items") or []:
            info[item["id"]] = item
    out: list[ShortNumbers] = []
    for vid, created, asset in posted:
        item = info.get(vid)
        if item is None:      # deleted or private: nothing to compare
            continue
        sn, stt = item.get("snippet") or {}, item.get("statistics") or {}
        tags = [t.lower() for t in sn.get("tags") or []]
        out.append(ShortNumbers(
            video_id=vid, posted=created, title=sn.get("title", vid),
            style="hook" if HOOK_TAG in tags else "calm",
            earth=asset in meta and is_earth(asset_from_meta(meta[asset])),
            public_views=int(stt.get("viewCount", 0) or 0),
            why=WHY_TAG in tags,
            punch=PUNCH_TAG in tags,
            antic=ANTIC_TAG in tags,
            explainer=EXPLAINER_TAG in tags,
            plain_title=PLAIN_TITLE_TAG in tags,
            sky=SKY_TAG in tags,
            fly=FLY_TAG in tags,
            end_card=END_CARD_TAG in tags,
            short_hook=SHORT_HOOK_TAG in tags,
            best_link=BEST_LINK_TAG in tags,
            hook_title=HOOK_TITLE_TAG in tags,
            hook_general=HOOK_GENERAL_TAG in tags,
            early_sub=EARLY_SUB_TAG in tags,
            reason_sub=REASON_SUB_TAG in tags,
            fly_reason=FLY_REASON_TAG in tags,
            emoji_title=EMOJI_TITLE_TAG in tags,
            imagined=refresh_mod.IMAGINED_TAG in tags,
            news=refresh_mod.NEWS_TAG in tags,
            scale=SCALE_TAG in tags,
            reach=REACH_TAG in tags,
            rhyme=RHYME_TAG in tags,
            roman=ROMAN_TAG in tags,
            part=(1 if PART1_TAG in tags else 2 if PART2_TAG in tags else 0) if PART_TAG in tags else 0,
            story=STORY_TAG in tags,
            subject=subject(asset_from_meta(meta[asset])) if asset in meta else "other"))
    by_id = {s.video_id: s for s in out}
    for i in range(0, len(out), 200):
        chunk = [s.video_id for s in out[i:i + 200]]
        rows = _query(yta, since, end, "views,averageViewDuration,subscribersGained,averageViewPercentage",
                      dimensions="video", filters="video==" + ",".join(chunk))
        for r in rows:
            s = by_id.get(r.get("video", ""))
            if s:
                s.views = int(r.get("views", 0) or 0)
                s.avg_view_s = float(r.get("averageViewDuration", 0) or 0)
                s.subs = int(r.get("subscribersGained", 0) or 0)
                s.avg_view_pct = float(r.get("averageViewPercentage", 0) or 0)
    return out


@dataclass
class StyleTotals:
    style: str
    shorts: int
    public_views: int
    views: int
    subs: int
    avg_view_s: float      # weighted by Analytics views

    @property
    def views_per_short(self) -> float:
        return self.public_views / self.shorts if self.shorts else 0.0

    @property
    def subs_per_1000(self) -> float:
        return 1000 * self.subs / self.views if self.views else 0.0


def totals(rows: list[ShortNumbers], style: str, *, earth: bool | None = None) -> StyleTotals:
    pick = [r for r in rows if r.style == style and (earth is None or r.earth == earth)]
    views = sum(r.views for r in pick)
    avg = sum(r.avg_view_s * r.views for r in pick) / views if views else 0.0
    return StyleTotals(style, len(pick), sum(r.public_views for r in pick), views, sum(r.subs for r in pick), avg)


def verdict(hook: StyleTotals, calm: StyleTotals, *, min_shorts: int = 8, min_subs: int = 10) -> str:
    """Which style the numbers favour, or that the gap is still inside noise.

    Subscribers decide (they are the goal's binding limit). With few
    subscribers in play, a lead of one or two is chance: the call waits for
    at least `min_subs` subscribers and `min_shorts` Shorts per style, then
    needs the leader ahead on subscribers per 1,000 views by a third or more."""
    if min(hook.shorts, calm.shorts) < min_shorts:
        return f"too early: {hook.shorts} hook and {calm.shorts} calm Shorts (need {min_shorts} each)"
    if hook.subs + calm.subs < min_subs:
        return f"inside noise: {hook.subs + calm.subs} subscribers between both styles (need {min_subs})"
    a, b = hook.subs_per_1000, calm.subs_per_1000
    if a >= b * 4 / 3 and a > 0:
        return f"hook wins: {a:.1f} vs {b:.1f} subscribers per 1,000 views"
    if b >= a * 4 / 3 and b > 0:
        return f"calm wins: {b:.1f} vs {a:.1f} subscribers per 1,000 views"
    return f"inside noise: {a:.1f} vs {b:.1f} subscribers per 1,000 views"


def group_line(label: str, pick: list[ShortNumbers]) -> str:
    """One group's Shorts, live views per Short and subscribers per Short."""
    n = len(pick)
    views = sum(r.public_views for r in pick)
    subs = sum(r.subs for r in pick)
    return (f"  {label}: {n} Shorts, {views / n if n else 0:,.0f} live views each, "
            f"{subs} subs ({subs / n if n else 0:.2f} per Short)")


def why_lines(rows: list[ShortNumbers]) -> list[str]:
    """The why test (Nov 6-13): why Shorts against the rest, split by style and subject."""
    if not any(r.why for r in rows):
        return []
    out = ["Why vs standard Shorts (views and subscribers per Short):"]
    for label, w in (("why", True), ("standard", False)):
        out.append(group_line(label, [r for r in rows if r.why == w]))
    for style in STYLES:
        for label, w in (("why", True), ("standard", False)):
            out.append(group_line(f"{style} {label}", [r for r in rows if r.why == w and r.style == style]))
    for subj in SUBJECTS:
        for label, w in (("why", True), ("standard", False)):
            pick = [r for r in rows if r.why == w and r.subject == subj]
            if pick:
                out.append(group_line(f"{subj} {label}", pick))
    return out


def opening_line(label: str, pick: list[ShortNumbers]) -> str:
    """One opening's Shorts: live views each, share watched and subscribers
    per 1,000 views, the last two weighted by Analytics views."""
    n = len(pick)
    views = sum(r.views for r in pick)
    live = sum(r.public_views for r in pick)
    pct = sum(r.avg_view_pct * r.views for r in pick) / views if views else 0.0
    subs = sum(r.subs for r in pick)
    return (f"  {label}: {n} Shorts, {live / n if n else 0:,.0f} live views each, {pct:.0f}% watched, "
            f"{subs} subs ({subs * 1000 / views if views else 0:.1f} per 1,000 views)")


def _opening_test(rows: list[ShortNumbers], flag: str, name: str) -> list[str]:
    """One opening test: its Shorts against the rest posted since its first
    one, overall and by style."""
    if not any(getattr(r, flag) for r in rows):
        return []
    start = min(r.posted for r in rows if getattr(r, flag))
    # Explainers run a minute and never take an opening test's slot, so
    # they stay out of the plain group too.
    during = [r for r in rows if r.posted >= start and not (r.explainer or r.own_kind)]
    out = [f"{name.capitalize()} vs plain opening (Shorts since the first {name}):"]
    for label, p in ((name, True), ("plain", False)):
        out.append(opening_line(label, [r for r in during if getattr(r, flag) == p]))
    for style in STYLES:
        for label, p in ((name, True), ("plain", False)):
            out.append(opening_line(f"{style} {label}",
                                    [r for r in during if getattr(r, flag) == p and r.style == style]))
    return out


def opening_lines(rows: list[ShortNumbers]) -> list[str]:
    """The opening tests: punch-in (Nov 13-19) and anticipation (Nov 21-27),
    each against the plain opening over the Shorts posted while it ran."""
    return _opening_test(rows, "punch", "punch-in") + _opening_test(rows, "antic", "anticipation")


def explainer_lines(rows: list[ShortNumbers]) -> list[str]:
    """The explainer test (Nov 21-23): explainers against the regular Shorts
    posted since the first one, on live views and subscribers per 1,000 views."""
    if not any(r.explainer for r in rows):
        return []
    start = min(r.posted for r in rows if r.explainer)
    during = [r for r in rows if r.posted >= start and not r.own_kind]
    return ["Explainer vs regular Shorts (Shorts since the first explainer):",
            opening_line("explainer", [r for r in during if r.explainer]),
            opening_line("regular", [r for r in during if not r.explainer])]


def title_lines(rows: list[ShortNumbers]) -> list[str]:
    """The plain-title test (Nov 16-22): Shorts titled with the picture's name
    alone against the usual "| Calm Space for Sleep" titles posted since the
    first one. Why and explainer Shorts open on a question, so they sit out."""
    if not any(r.plain_title for r in rows):
        return []
    start = min(r.posted for r in rows if r.plain_title)
    during = [r for r in rows if r.posted >= start and not (r.why or r.explainer or r.own_kind)]
    out = ["Plain vs usual title (Shorts since the first plain title):"]
    for label, p in (("plain title", True), ("usual title", False)):
        out.append(opening_line(label, [r for r in during if r.plain_title == p]))
    return out


def sky_lines(rows: list[ShortNumbers]) -> list[str]:
    """The sky-event test (Nov 18-25): sky-event Shorts against the calm-style
    Shorts posted since the first one (no why, explainer or hook), on live
    views per Short and subscribers per 1,000 views."""
    if not any(r.sky for r in rows):
        return []
    start = min(r.posted for r in rows if r.sky)
    during = [r for r in rows if r.posted >= start]
    calm = [r for r in during if not (r.own_kind or r.why or r.explainer) and r.style == "calm"]
    return ["Sky-event vs calm (Shorts since the first sky-event):",
            opening_line("sky-event", [r for r in during if r.sky]),
            opening_line("calm", calm)]


def fly_lines(rows: list[ShortNumbers]) -> list[str]:
    """The fly-into test (Nov 21-27): fly-into Shorts against the calm-style
    Shorts posted since the first one (no why, explainer, hook or sky
    event), on live views per Short and subscribers per 1,000 views."""
    if not any(r.fly for r in rows):
        return []
    start = min(r.posted for r in rows if r.fly)
    during = [r for r in rows if r.posted >= start]
    calm = [r for r in during if not (r.own_kind or r.why or r.explainer) and r.style == "calm"]
    return ["Fly-into vs calm (Shorts since the first fly-into):",
            opening_line("fly-into", [r for r in during if r.fly]),
            opening_line("calm", calm)]


def end_card_lines(rows: list[ShortNumbers]) -> list[str]:
    """The subscribe end-card test (Nov 21-27): regular Shorts that end on the
    big SUBSCRIBE card against those that don't, posted since the first one.
    Explainer, sky-event and fly-into Shorts never carry it, so they sit out.
    The number that decides it is subscribers per 1,000 views."""
    if not any(r.end_card for r in rows):
        return []
    start = min(r.posted for r in rows if r.end_card)
    during = [r for r in rows if r.posted >= start and not (r.explainer or r.own_kind)]
    return ["Subscribe end card vs none (Shorts since the first end card):",
            opening_line("end card", [r for r in during if r.end_card]),
            opening_line("no card", [r for r in during if not r.end_card])]


def short_hook_lines(rows: list[ShortNumbers]) -> list[str]:
    """Test 29 (Dec 8-14): short hooks (~12-15 s, no fact) against full hook
    Shorts posted since the first short one. Sky-event, fly-into and other
    kinds of their own sit out. Decided on live views per Short and
    subscribers per 1,000 views."""
    if not any(r.short_hook for r in rows):
        return []
    start = min(r.posted for r in rows if r.short_hook)
    during = [r for r in rows if r.posted >= start and r.style == "hook" and not (r.explainer or r.why or r.own_kind)]
    return ["Short hook vs full hook (hook Shorts since the first short one):",
            opening_line("short hook", [r for r in during if r.short_hook]),
            opening_line("full hook", [r for r in during if not r.short_hook])]


def best_link_lines(rows: list[ShortNumbers]) -> list[str]:
    """Test 26 (Dec 9-15): Shorts linking to the featured 8-hour video against
    hook Shorts linking to their own picture's 8-hour cut, since the first
    featured one. Kinds of their own sit out. Decided on subscribers per
    1,000 views, read with the long-video subscribers in the weekly report."""
    if not any(r.best_link for r in rows):
        return []
    start = min(r.posted for r in rows if r.best_link)
    during = [r for r in rows if r.posted >= start and r.style == "hook" and not (r.explainer or r.why or r.own_kind)]
    return ["Featured 8-hour link vs own 8-hour link (hook Shorts since the first featured one):",
            opening_line("featured link", [r for r in during if r.best_link]),
            opening_line("own link", [r for r in during if not r.best_link])]


def hook_title_lines(rows: list[ShortNumbers]) -> list[str]:
    """Test 31 (Dec 10-16): Shorts titled on a hook against hook Shorts with
    the plain title, since the first hook title. Kinds of their own sit out.
    Decided on live views per Short and subscribers per 1,000 views."""
    if not any(r.hook_title for r in rows):
        return []
    start = min(r.posted for r in rows if r.hook_title)
    during = [r for r in rows if r.posted >= start and r.style == "hook" and not (r.explainer or r.why or r.own_kind)]
    out = ["Hook title vs plain title (hook Shorts since the first hook title):",
           opening_line("hook title", [r for r in during if r.hook_title]),
           opening_line("plain title", [r for r in during if not r.hook_title])]
    if any(r.hook_general for r in during):
        # Test 32 (Dec 11-16): the hook titles split by where the hook came from.
        out += [opening_line("  number hook", [r for r in during if r.hook_title and not r.hook_general]),
                opening_line("  general hook", [r for r in during if r.hook_general])]
    return out


def _central_hour(posted: str) -> int:
    """The Central hour of a posted time written in UTC ("2026-12-10T05:01...")."""
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo
    t = datetime.fromisoformat(posted[:19]).replace(tzinfo=timezone.utc)
    return t.astimezone(ZoneInfo("America/Chicago")).hour


def posting_time_lines(rows: list[ShortNumbers]) -> list[str]:
    """Test 33 (Dec 12-18, quiet hours 11pm-6am Central): regular hook Shorts
    by the Central hour they went out. Decided on live views per Short and
    subscribers per 1,000 views, daytime against the night."""
    regular = [r for r in rows if r.style == "hook" and not (r.explainer or r.why or r.own_kind)]
    if not regular:
        return []
    bands = (("6am-5pm", lambda h: 6 <= h < 17), ("5pm-11pm", lambda h: 17 <= h < 23),
             ("11pm-6am", lambda h: h >= 23 or h < 6))
    return ["Posting time, Central (regular hook Shorts):"] + [
        opening_line(label, [r for r in regular if test(_central_hour(r.posted))]) for label, test in bands]


def fly_card_lines(rows: list[ShortNumbers]) -> list[str]:
    """Test 35 (Dec 14-19): fly-into Shorts that end on the subscribe end card
    against fly-into Shorts without it, since the first carded one. Decided on
    subscribers per 1,000 views, with live views per Short as the guard."""
    if not any(r.fly and r.end_card for r in rows):
        return []
    start = min(r.posted for r in rows if r.fly and r.end_card)
    during = [r for r in rows if r.posted >= start and r.fly]
    return ["Fly-into end card vs none (fly-into Shorts since the first carded one):",
            opening_line("fly-into, end card", [r for r in during if r.end_card]),
            opening_line("fly-into, no card", [r for r in during if not r.end_card])]


def early_sub_lines(rows: list[ShortNumbers]) -> list[str]:
    """Test 34 (Dec 13-19): hook Shorts that ask for the subscribe right after
    the hook against those that ask last, since the first early ask. Decided on
    subscribers per 1,000 views, with live views per Short as the guard."""
    if not any(r.early_sub for r in rows):
        return []
    start = min(r.posted for r in rows if r.early_sub)
    during = [r for r in rows if r.posted >= start and r.style == "hook" and not (r.explainer or r.why or r.own_kind)]
    return ["Subscribe ask early vs last (hook Shorts since the first early one):",
            opening_line("early ask", [r for r in during if r.early_sub]),
            opening_line("last ask", [r for r in during if not r.early_sub])]


def reason_sub_lines(rows: list[ShortNumbers]) -> list[str]:
    """Test 41 (Dec 20-26): hook Shorts whose subscribe line gives a reason
    against those with the usual line, since the first reason line. Deep-sky
    only, since Earth Shorts keep their own lines. Decided on subscribers per
    1,000 views, with live views per Short as the guard."""
    if not any(r.reason_sub for r in rows):
        return []
    start = min(r.posted for r in rows if r.reason_sub)
    during = [r for r in rows if r.posted >= start and r.style == "hook" and not r.earth
              and not (r.explainer or r.why or r.own_kind)]
    return ["Subscribe line with a reason vs the usual (deep-sky hook Shorts since the first reason line):",
            opening_line("reason line", [r for r in during if r.reason_sub]),
            opening_line("usual line", [r for r in during if not r.reason_sub])]


def fly_reason_lines(rows: list[ShortNumbers]) -> list[str]:
    """Test 43 (Dec 21-27): fly-into Shorts whose closing plate gives a reason
    to subscribe against those with the usual plate, since the first one.
    Decided on subscribers per 1,000 views."""
    if not any(r.fly_reason for r in rows):
        return []
    start = min(r.posted for r in rows if r.fly_reason)
    during = [r for r in rows if r.posted >= start and r.fly]
    return ["Fly-into plate with a reason vs the usual (fly-into Shorts since the first reason plate):",
            opening_line("reason plate", [r for r in during if r.fly_reason]),
            opening_line("usual plate", [r for r in during if not r.fly_reason])]


def emoji_title_lines(rows: list[ShortNumbers]) -> list[str]:
    """Test 42 (Dec 20-26): regular hook Shorts whose title ends on one emoji
    against those without, since the first emoji title. Decided on live views
    per Short, with subscribers per 1,000 views as the guard."""
    if not any(r.emoji_title for r in rows):
        return []
    start = min(r.posted for r in rows if r.emoji_title)
    during = [r for r in rows if r.posted >= start and r.style == "hook"
              and not (r.explainer or r.why or r.own_kind)]
    return ["Emoji title vs plain title (hook Shorts since the first emoji title):",
            opening_line("emoji title", [r for r in during if r.emoji_title]),
            opening_line("plain title", [r for r in during if not r.emoji_title])]


def refresh_lines(rows: list[ShortNumbers]) -> list[str]:
    """Test 44 (Dec 22-Jan 4): imagined-world Shorts against the plain-realism
    hook Shorts, and new-release Shorts against older pictures, since the
    first of each. Decided on subscribers per 1,000 views."""
    out: list[str] = []
    hooks = [r for r in rows if r.style == "hook" and not (r.explainer or r.why or r.own_kind)]
    if any(r.imagined for r in hooks):
        start = min(r.posted for r in hooks if r.imagined)
        during = [r for r in hooks if r.posted >= start]
        out += ["Imagined worlds vs realism (hook Shorts since the first imagined one):",
                opening_line("imagined", [r for r in during if r.imagined]),
                opening_line("realism", [r for r in during if not r.imagined])]
    if any(r.news for r in hooks):
        start = min(r.posted for r in hooks if r.news)
        during = [r for r in hooks if r.posted >= start]
        out += ["New releases vs older pictures (hook Shorts since the first new release):",
                opening_line("new release", [r for r in during if r.news]),
                opening_line("older", [r for r in during if not r.news])]
    return out


def scale_lines(rows: list[ShortNumbers]) -> list[str]:
    """The "you are here" test (test 21): the scale Shorts against the usual
    Shorts posted over the same days (every Short since the first scale one
    that is not a sky-event, fly-into or scale Short), on subscribers per
    1,000 views and live views per Short. It keeps the format only if it
    beats the usual Shorts on both."""
    if not any(r.scale for r in rows):
        return []
    start = min(r.posted for r in rows if r.scale)
    during = [r for r in rows if r.posted >= start]
    usual = [r for r in during if not r.own_kind]
    return ["You are here vs the usual Shorts (same days, since the first one):",
            opening_line("you are here", [r for r in during if r.scale]),
            opening_line("usual", usual)]


def reach_lines(rows: list[ShortNumbers]) -> list[str]:
    """The "how long would it take" test (test 22): those Shorts against the
    usual Shorts posted over the same days (every Short since the first one
    that is not its own kind), on subscribers per 1,000 views and live views
    per Short. Kept if ahead on subscribers per 1,000 with 10+ subscribers
    between the two sides, or 2x the views per Short and not behind on
    subscribers per 1,000."""
    if not any(r.reach for r in rows):
        return []
    start = min(r.posted for r in rows if r.reach)
    during = [r for r in rows if r.posted >= start]
    usual = [r for r in during if not r.own_kind]
    return ["How long would it take vs the usual Shorts (same days, since the first one):",
            opening_line("how long", [r for r in during if r.reach]),
            opening_line("usual", usual)]


STORY_MIN_VIEWS = 1000   # per side: below this, 10 subscribers can't be told from chance


def story_lines(rows: list[ShortNumbers]) -> list[str]:
    """Test 45 (Dec 28-Jan 2): true space stories against the other Shorts
    posted over the same days, on subscribers per 1,000 views and live views
    per Short. Win at 2x the usual 2.1 per 1,000 with 10+ subscribers; "not
    readable" while the stories' views stay under STORY_MIN_VIEWS. The last
    line is what to take off test 44's subscriber total on Jan 4."""
    if not any(r.story for r in rows):
        return []
    start = min(r.posted for r in rows if r.story)
    during = [r for r in rows if r.posted >= start]
    stories = [r for r in during if r.story]
    other = [r for r in during if not r.story]
    views = sum(r.views for r in stories)
    subs = sum(r.subs for r in stories)
    per = subs * 1000 / views if views else 0.0
    if views < STORY_MIN_VIEWS:
        verdict = f"not readable yet ({views:,} views on the stories, needs {STORY_MIN_VIEWS:,})"
    elif per >= 4.2 and subs >= 10:
        verdict = f"WIN so far ({per:.1f} per 1,000 with {subs} subscribers)"
    elif len(stories) >= 6 and per < 2.1:
        verdict = f"below 2.1 per 1,000 after all six ({per:.1f}): end"
    else:
        verdict = f"running ({per:.1f} per 1,000, {subs} subscribers)"
    return ["True space stories vs the other Shorts (same days, since the first story):",
            opening_line("true story", stories), opening_line("other", other),
            f"  Reading: {verdict}",
            f"  Subscribers credited to the stories (take off test 44's total): {subs}"]


def part_lines(rows: list[ShortNumbers]) -> list[str]:
    """Test 40 (Dec 19-26): "Part 2" pairs against the usual Shorts posted
    over the same days, on subscribers per 1,000 views with both parts
    counted together, and Part 2's live views as a share of Part 1's. Win at
    2x the usual Shorts' subs per 1,000 with 10+ subs; kill under 1.5x after 6
    pairs, or Part 2 under 20% of Part 1's views."""
    if not any(r.part for r in rows):
        return []
    start = min(r.posted for r in rows if r.part)
    during = [r for r in rows if r.posted >= start]
    one = [r for r in during if r.part == 1]
    two = [r for r in during if r.part == 2]
    v1, v2 = sum(r.public_views for r in one), sum(r.public_views for r in two)
    share = f"{v2 / v1:.0%}" if v1 else "n/a"
    return ["Part 2 pairs vs the usual Shorts (same days, since the first one):",
            opening_line("both parts", one + two),
            opening_line("part 1", one),
            opening_line("part 2", two),
            opening_line("usual", [r for r in during if not r.own_kind]),
            f"  Part 2 live views as a share of Part 1: {share} ({len(two)} of {len(one)} pairs finished)"]


def roman_lines(rows: list[ShortNumbers]) -> list[str]:
    """Roman's first images (test 30): those Shorts against the usual Shorts
    posted over the same days, on subscribers per 1,000 views and live views
    per Short."""
    if not any(r.roman for r in rows):
        return []
    start = min(r.posted for r in rows if r.roman)
    during = [r for r in rows if r.posted >= start]
    usual = [r for r in during if not r.own_kind]
    return ["Roman first images vs the usual Shorts (same days, since the first one):",
            opening_line("roman", [r for r in during if r.roman]),
            opening_line("usual", usual)]


def rhyme_lines(rows: list[ShortNumbers]) -> list[str]:
    """The space rhyme test (test 23): the made-for-kids rhyme Shorts against
    the usual Shorts posted over the same days (every Short since the first
    rhyme that is not its own kind), on subscribers per 1,000 views and live
    views per Short. Kept if ahead on subscribers per 1,000; ended if under
    half the usual rate."""
    if not any(r.rhyme for r in rows):
        return []
    start = min(r.posted for r in rows if r.rhyme)
    during = [r for r in rows if r.posted >= start]
    usual = [r for r in during if not r.own_kind]
    return ["Space rhymes (made for kids) vs the usual Shorts (same days, since the first one):",
            opening_line("rhyme", [r for r in during if r.rhyme]),
            opening_line("usual", usual)]


def status_lines(yt, ids: list[str]) -> list[str]:
    """Upload, privacy and made-for-kids state of the given videos, read live:
    what to look at when a Short shows no views."""
    ids = [i.strip() for i in ids if i.strip()]
    if not ids:
        return []
    out = ["Video status (live):"]
    found: dict[str, dict] = {}
    for i in range(0, len(ids), 50):
        for item in yt.videos().list(part="snippet,status,statistics,contentDetails",
                                     id=",".join(ids[i:i + 50])).execute().get("items") or []:
            found[item["id"]] = item
    for vid in ids:
        item = found.get(vid)
        if item is None:
            out.append(f"  {vid}: not returned (deleted, private to another account, or wrong id)")
            continue
        st, sn, stt = item.get("status") or {}, item.get("snippet") or {}, item.get("statistics") or {}
        reason = st.get("rejectionReason") or st.get("failureReason") or "-"
        out.append(f"  {vid}: upload {st.get('uploadStatus', '?')}, privacy {st.get('privacyStatus', '?')}, "
                   f"made for kids {st.get('madeForKids', '?')} (self {st.get('selfDeclaredMadeForKids', '?')}), "
                   f"embeddable {st.get('embeddable', '?')}, reason {reason}, views {stt.get('viewCount', '?')}, "
                   f"length {(item.get('contentDetails') or {}).get('duration', '?')}, "
                   f"published {sn.get('publishedAt', '?')}, {sn.get('title', '')[:60]}")
        out.append(f"    full title: {sn.get('title', '')}")
        out.append(f"    search words: {search_words(sn)}")
    return out


SEARCH_WORDS = ("roman", "nancy grace roman space telescope", "roman first images", "nasa")


def search_words(snippet: dict) -> str:
    """Which search words a live video carries in its title, description and
    tags ("-" where YouTube returned no tags)."""
    title = (snippet.get("title") or "").lower()
    desc = (snippet.get("description") or "").lower()
    tags = [t.lower() for t in snippet.get("tags") or []]
    parts = []
    for w in SEARCH_WORDS:
        where = [n for n, hit in (("title", w in title), ("description", w in desc),
                                  ("tags", any(w in t for t in tags))) if hit]
        parts.append(f"{w!r} in {'+'.join(where) or 'none'}")
    return "; ".join(parts) + ("" if tags else " (no tags returned)")


def _mmss(s: float) -> str:
    return f"{int(s) // 60}:{int(s) % 60:02d}"


def report_lines(rows: list[ShortNumbers], since: date, end: date) -> list[str]:
    if not rows:
        return [f"No Shorts posted since {since.isoformat()}."]
    lines = [f"Shorts posted since {since.isoformat()}: {len(rows)}. Analytics through {end.isoformat()} "
             "(lags 2-3 days); live views are from today."]
    sky_rows = rows
    rows = [r for r in rows if not r.own_kind]   # sky-event and fly-into Shorts have their own sections
    lines.append(f"  {'':6} {'Shorts':>6} {'live views':>10} {'per Short':>9} {'avg view':>8} {'subs':>5} {'per 1,000':>9}")
    for style in STYLES:
        t = totals(rows, style)
        lines.append(f"  {style:6} {t.shorts:>6} {t.public_views:>10,} {t.views_per_short:>9,.0f} "
                     f"{_mmss(t.avg_view_s):>8} {t.subs:>5} {t.subs_per_1000:>9.1f}")
    for label, earth in (("deep sky", False), ("Earth", True)):
        parts = []
        for style in STYLES:
            t = totals(rows, style, earth=earth)
            parts.append(f"{style} {t.shorts} Shorts, {t.views_per_short:,.0f} views each, {t.subs} subs")
        lines.append(f"  {label}: " + "; ".join(parts))
    lines.append("  Reading: " + verdict(totals(rows, "hook"), totals(rows, "calm")))
    lines += why_lines(rows)
    lines += opening_lines(rows)
    lines += explainer_lines(rows)
    lines += title_lines(rows)
    lines += end_card_lines(rows)
    lines += short_hook_lines(rows)
    lines += best_link_lines(rows)
    lines += hook_title_lines(rows)
    lines += posting_time_lines(rows)
    lines += early_sub_lines(rows)
    lines += reason_sub_lines(rows)
    lines += fly_reason_lines(rows)
    lines += emoji_title_lines(rows)
    lines += refresh_lines(rows)
    lines += fly_card_lines(rows)
    lines += sky_lines(sky_rows)
    lines += fly_lines(sky_rows)
    lines += scale_lines(sky_rows)
    lines += reach_lines(sky_rows)
    lines += rhyme_lines(sky_rows)
    lines += roman_lines(sky_rows)
    lines += part_lines(sky_rows)
    lines += story_lines(sky_rows)
    lines.append("  Each Short (posted UTC, style, live views, Analytics views, avg view, subs):")
    for r in sky_rows:
        lines.append(f"    {r.posted[:16]} {'sky' if r.sky else 'fly' if r.fly else 'here' if r.scale else 'far' if r.reach else 'kids' if r.rhyme else f'pt{r.part}' if r.part else r.style:4} {r.public_views:>6,} {r.views:>6,} {_mmss(r.avg_view_s):>5} "
                     f"{r.subs:>3}  {r.title[:70]}")
    return lines
