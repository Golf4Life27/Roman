"""Channel configuration.

A channel is fully described by one YAML file under config/channels/. Every
knob that affects the daily output (pacing, sources, music genre, publish
behaviour) lives here so that spinning up a second channel (a different music
genre, a different pacing) is a config change, not a code change.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import yaml


@dataclass
class ChannelInfo:
    slug: str
    name: str
    tagline: str = ""
    handle: str = ""  # e.g. "@SpaceScreens"; used in on-screen prompts and links
    channel_id: str = ""  # UC...; the public upload feed is read from it
    # What the channel shows: "space" (telescope imagery; Earth days come from
    # the `earth:` block), "ocean" (sea photos) or "aviation" (calm flight
    # photos). Picks the curation rules, the music style and the description text.
    subject: str = "space"
    # Website line in descriptions; blank leaves it out.
    website: str = ""


@dataclass
class VideoSettings:
    width: int = 1920
    height: int = 1080
    fps: int = 24
    seconds_per_image: float = 45.0
    images_per_video: int = 80
    transition_seconds: float = 2.0
    captions: bool = True
    max_zoom: float = 1.18
    max_flat_black: float = 0.02
    # Extra cuts of the same asset set, in hours. Empty = just the base video.
    extra_lengths_hours: list[float] = field(default_factory=list)
    crf: int = 20
    preset: str = "veryfast"
    # Opening of every long video: an intro card naming the object and the
    # telescope for `intro_seconds`, then the channel's subscribe prompt between
    # subscribe_from and subscribe_until (seconds). 0 turns either off.
    intro_seconds: float = 12.0
    subscribe_from: float = 14.0
    subscribe_until: float = 40.0
    subscribe_line: str = "Space to fall asleep to, every week"
    # Sleep cuts (the extra lengths) fade to black after this many minutes and
    # the music plays on, so the screen does not keep a sleeper awake. 0 = off.
    sleep_dark_after_minutes: float = 0.0
    # Thumbnail: the small line under the length ("SPACE FOR SLEEP" when
    # blank) and the plate's colour behind them (dark navy when empty).
    thumbnail_line: str = ""
    thumbnail_plate: list[int] = field(default_factory=list)

    @property
    def duration_seconds(self) -> float:
        return self.seconds_per_image * self.images_per_video


@dataclass
class SourceSettings:
    type: str
    enabled: bool = True
    queries: list[str] = field(default_factory=list)
    min_width: int = 1600
    max_per_query: int = 100
    options: dict[str, Any] = field(default_factory=dict)


@dataclass
class AudioSettings:
    genre: str = "ambient"
    library: str = "assets/music/manifest.yaml"
    fade_seconds: float = 6.0
    crossfade_seconds: float = 0.0
    gain_db: float = -6.0
    allow_placeholder: bool = False
    # "library": tracks from the licensed manifest above. "composed": original
    # pieces written per run by romanfeed.audio.composer (licence "owned").
    source: str = "library"
    composed_pieces: int = 8
    composed_seconds: float = 450.0
    # Composer style: "space" (pads, bells, air), "ocean" (surf, warmer
    # harmony, soft piano notes) or "aviation" (cabin hum, open suspended
    # chords, long soft notes). Each channel sounds like itself.
    style: str = "space"


@dataclass
class PublishSettings:
    mode: str = "dry-run"  # dry-run | upload
    privacy: str = "private"  # private | unlisted | public
    category_id: str = "28"  # Science & Technology
    title_template: str = "{lead} | {subject} | {length} Relaxing Space Video for Sleep | Telescope Screensaver"
    # Title for the extra-length sleep cuts; blank = title_template.
    sleep_title_template: str = ""
    description_template: str = ""
    tags: list[str] = field(default_factory=list)
    made_for_kids: bool = False
    # Winner-format test (romanfeed/winner.py): from winner_from to winner_until
    # (UTC run dates, inclusive) each daily pair is one subject only, taking
    # winner_themes in turn by day, titled with winner_title_template, whose
    # tail is never dropped (the lead is shortened instead). No Earth days.
    winner_from: str = ""
    winner_until: str = ""
    winner_themes: list[str] = field(default_factory=list)
    winner_title_template: str = ""
    # One remake of a past winner on remake_date: same format, fresh photos of
    # remake_theme, the title led by remake_lead.
    remake_date: str = ""
    remake_lead: str = ""
    remake_theme: str = ""
    # Central time ("20:00") the daily long videos go public, whenever the
    # render ran (romanfeed/publish/schedule.py); each extra-length cut
    # follows publish_gap_minutes after the one before. Blank = at once.
    publish_at: str = ""
    publish_gap_minutes: int = 30


# Absolute ceiling on one night's stream. YouTube only auto-archives a live
# stream as a VOD when it runs under 12 hours; past that the recording is
# lost. 11.5 h leaves half an hour of slack for a slow start or a late stop,
# and every cap in romanfeed.live is derived from this one number.
LIVE_MAX_HOURS = 11.5


@dataclass
class LaneSettings:
    """One extra live stream beside the nightly one (romanfeed/live/lanes.py).

    Each session runs `hours` (under 12, so it is saved as a replay) from each
    time in `starts` (local to live.timezone), to its own Studio stream key,
    read from the environment variable `key_env` (the server's env file, and
    a GitHub secret of the same name for the broadcast job). A lane without
    its key does nothing. The server's timers (deploy/live/romanfeed-lane-*.timer)
    fire 10 minutes before each start: keep them in step with `starts`."""
    id: str
    key_env: str
    starts: list[str] = field(default_factory=list)
    hours: float = 11.5


@dataclass
class AlwaysSettings:
    """A stream that never ends (romanfeed/live/always.py): one cozy scene
    around the clock, on its own Studio stream key. Alex chose this on Oct 29
    ("Run it unbroken"), so unlike the night and the lanes it is not held
    under 12 hours and leaves no replay.

    `key_name` is the name the stream key was given in Studio; the GitHub
    job finds the stream by it, so no GitHub secret is needed. The key
    itself is read on the server from the environment variable `key_env`.
    `music_minutes` of composed music loop under the scene."""
    id: str
    key_name: str
    key_env: str
    music_minutes: int = 180


@dataclass
class WorkshopSettings:
    """The holiday Santa's Workshop stream (romanfeed/live/workshop.py): our own
    animated workshop rooms and original music, in sessions under 12 hours so
    each one is saved as a replay, from `first_day` to `last_day` (local
    dates of the sessions' starts, inclusive).

    It borrows the nightly stream's Studio key (`key_env`, also a GitHub
    secret) while the nightly stream is paused, and runs on the server inside
    the 24/7 process. `made_for_kids`: how each broadcast is declared to
    YouTube (Alex's ask on Nov 20 was a stream for kids)."""
    enabled: bool = False
    key_env: str = "YOUTUBE_STREAM_KEY"
    starts: list = field(default_factory=lambda: ["06:00", "18:00"])
    hours: float = 11.8
    first_day: str = ""
    last_day: str = ""
    release_tag: str = "workshop-scenes"
    made_for_kids: bool = True
    scene_repeats: int = 10
    # Kids Shorts (romanfeed/workshop/shorts.py): this many a day go up from
    # first_day to shorts_until, and the regular Shorts give up as many slots,
    # so the channel's day stays at shorts.test_per_day.
    shorts_per_day: int = 0
    shorts_until: str = ""
    # With enabled false: set every workshop broadcast and kids Short to
    # unlisted, never deleted (live/workshop.py
    # wind_down, run by each live-broadcast run).
    unlist_when_off: bool = False


@dataclass
class FarewellSettings:
    """One extra live stream on one night (romanfeed/live/farewell.py): the
    elves pack up and go home with Santa. It starts at `start` on `night`
    (local date), on the nightly key while the nightly stream is paused, runs
    `hours` and is over for good; its recording goes unlisted. The server can
    only join at live.start_local, so until `handoff` a GitHub job sends the
    video (farewell-early.yml) and from then on the server does."""
    enabled: bool = False
    night: str = ""
    start: str = "19:00"
    handoff: str = "21:03"
    hours: float = 12.0
    key_env: str = "YOUTUBE_STREAM_KEY"
    release_tag: str = "farewell-scenes"
    music_tag: str = "workshop-scenes"
    music_file: str = "workshop-music.m4a"
    thumbnail: str = "assets/farewell/thumbnail.jpg"
    made_for_kids: bool = True


@dataclass
class LiveSettings:
    """The nightly live stream (romanfeed.live). Off unless the owner turns it on.

    Switched on only once the channel has an audience to stream to (100
    subscribers or 15 watch hours/day); until then a live stream nobody joins
    is just a second, worse copy of the uploads. The channel YAML has no
    `live:` block, so these defaults -- enabled false -- are what runs; adding
    `live: {enabled: true}` there is the owner's switch.
    """
    enabled: bool = False
    hours: float = 10.0
    # Documentation of the schedule, and the night the broadcast is dated by.
    # The systemd timer (deploy/live/romanfeed-live.timer) is what actually
    # fires at this time; keep the two in step.
    start_local: str = "21:00"
    timezone: str = "America/Chicago"
    library_dir: str = "data/live"
    keep_files: int = 12
    # Stop pulling new renders when the disk would drop below this much free.
    min_free_gb: float = 5.0
    # Where the daily workflow's render-<run_id> artifacts live.
    artifact_repo: str = "Golf4Life27/Roman"
    # Cozy scene nights (romanfeed/live/scene.py): "off", "alternate" (every
    # other night, plus every theme's peak night) or "always".
    scenes: str = "off"
    # Length of the composed piece a scene night loops under the scene.
    music_minutes: int = 120
    # The live network: extra streams beside the nightly one (LaneSettings).
    lanes: list = field(default_factory=list)
    # Streams that never end (AlwaysSettings).
    always: list = field(default_factory=list)
    # A pause of the nightly stream only (dates inclusive, local nights,
    # "YYYY-MM-DD"): no broadcast is made and the server's nightly start
    # exits quietly. The 24/7 stream and the lanes are untouched.
    night_off_from: str = ""
    night_off_until: str = ""
    # The holiday workshop stream (WorkshopSettings), when there is one.
    workshop: Any = None
    # The one-night farewell stream (FarewellSettings), when there is one.
    farewell: Any = None

    def night_paused(self, night: date) -> bool:
        if not (self.night_off_from and self.night_off_until):
            return False
        return date.fromisoformat(self.night_off_from) <= night <= date.fromisoformat(self.night_off_until)


@dataclass
class ShortsSettings:
    """Vertical Shorts cut from images the long videos already showed.

    `enabled` is the publish switch: off, the shorts command renders and
    writes metadata but uploads nothing. It is the owner's call to turn on."""

    enabled: bool = False
    per_day: int = 3
    seconds: float = 35.0
    width: int = 1080
    height: int = 1920
    fps: int = 30
    privacy: str = "public"
    # Central times Shorts go public ("18:40"), one Short each, whenever
    # GitHub ran the upload (romanfeed/publish/schedule.py). Blank = at once.
    publish_slots: list[str] = field(default_factory=list)
    # The publish_slots kept for fly-into Shorts (test 51).
    fly_into_publish_slots: list[str] = field(default_factory=list)
    # The publish_slots whose Short also goes to TikTok and Instagram: that
    # queue holds four a day (crosspost.slots).
    social_publish_slots: list[str] = field(default_factory=list)
    title_template: str = "{lead_by} | Calm Space for Sleep"
    # How many of a parent video's images get scored before the best is cut.
    candidates: int = 6
    # Spoken "what you're looking at" from the image's own archive caption
    # (romanfeed/narration.py). Needs GOOGLE_TTS_API_KEY; without it, music only.
    narration: bool = True
    voice: str = "en-US-Chirp3-HD-Charon"
    # A Shorts test: `test_per_day` a day through `test_until` (a date, Central
    # time), then back to `per_day`. The extra Shorts come from the extra
    # slots in shorts.yml, which post nothing outside the test.
    test_per_day: int = 0
    test_until: str = ""
    # At most this many Earth-from-orbit Shorts in any 24 hours (0 = no cap).
    earth_per_day: int = 0          # 0 = no cap, -1 = no Earth Shorts at all
    # Every Nth Short uses the hook style (narration.hook_script, a livelier
    # voice read faster, a quicker pan, the music a little louder); 0 = never.
    hook_every: int = 0
    hook_voice: str = "en-US-Chirp3-HD-Puck"
    hook_rate: float = 1.12
    # Format refresh (romanfeed/refresh.py, test 44).
    refresh_from: str = ""
    refresh_until: str = ""
    refresh_voices: list[str] = field(default_factory=list)
    refresh_rate: float = 1.18
    # True space stories (romanfeed/stories.py, test 45): one a day in the
    # window, in the first regular slot at or after story_hour Central.
    story_from: str = ""
    story_until: str = ""
    story_hour: int = 17
    # When set, overrides hook_every: the positions (0-7) in every run of 8
    # Shorts read in the hook style. Nov 16 call: calm won, so hook keeps 2 of
    # 8, one in each pair group of the opening tests ([1, 3]).
    hook_slots: list[int] = field(default_factory=list)
    # Extra ranking score by subject (nebula, galaxy, cluster, other) when a
    # Short picks its image. Nov 16 call: galaxies won the subject test.
    subject_weights: dict[str, float] = field(default_factory=dict)
    # "Why" Shorts (romanfeed/why.py): every why_every-th pair of Shorts opens on
    # a why question its source caption answers, through why_until (Central).
    why_every: int = 0
    why_until: str = ""
    # Punch-in opening test (Nov 13-19): every other pair of Shorts opens
    # zoomed in and pulls back to the full frame in its first ~1.6 seconds,
    # instead of starting on the slow pan. Through punch_in_until (Central);
    # blank = off.
    punch_in_until: str = ""
    # Anticipation opening test (Nov 21-27): every other pair of Shorts opens
    # close on the dark beside the picture's brightest thing, then sweeps it in
    # and pulls back to the full frame by ~2.4 s. Between the two dates
    # (Central); blank until = off. Never together with the punch-in.
    anticipation_from: str = ""
    anticipation_until: str = ""
    # Explainer test (romanfeed/explainer.py): on each of these dates
    # (Central) one Short answers one question in under a minute, with
    # YouTube's synthetic-content disclosure on. Never an anticipation or
    # punch-in Short. Empty = off.
    explainer_dates: list[str] = field(default_factory=list)
    # Plain-title test (Nov 16-22): every other run of four Shorts goes out
    # titled with the picture's name alone ("Horsehead Nebula by Webb"),
    # without the " | Calm Space for Sleep" every other Short carries. Between
    # the two dates (Central); blank until = off. Why and explainer Shorts keep
    # their question titles.
    plain_title_from: str = ""
    plain_title_until: str = ""
    # The plain title won (test 11, called Nov 23): from this day (Central) every
    # Short goes out titled with the picture's name alone. Blank = off.
    plain_title_all_from: str = ""
    # Subscribe end card test (Nov 21-27): half of the regular Shorts end on
    # a dimmed frame with a big SUBSCRIBE button for their last
    # end_card_seconds. Shorts n with n % 4 in {1, 2}, so hook and
    # calm, and both openings, split evenly. Between the two dates (Central);
    # blank until = off.
    end_card_from: str = ""
    end_card_until: str = ""
    end_card_seconds: float = 3.0
    # Short hook test (test 29, Dec 8-14): half of the hook Shorts drop the
    # caption fact and run ~12-15 s (hook line, pointer, subscribe) instead
    # of the 30 s floor. Shorts n with (n // 2) % 2 == 1, so test 26's
    # alternate-Short split (n % 2) stays even inside each side. Between the
    # two dates (Central); blank until = off.
    short_hook_from: str = ""
    short_hook_until: str = ""
    short_hook_floor: float = 12.0
    # Featured-link test (test 26, Dec 9-15): Shorts n with n % 2 == 1 point
    # their description link at best_link_id (the channel's featured 8-hour
    # video) instead of their own picture's 8-hour cut. n % 2 splits evenly
    # inside test 29's (n // 2) % 2 halves. Between the two dates (Central);
    # blank until or id = off.
    best_link_from: str = ""
    best_link_until: str = ""
    best_link_id: str = ""
    # Hook-title test (test 31, Dec 10-16): Shorts n with (n // 4) % 2 == 1
    # open their title on the caption's own distance or size ("This Light
    # Took 22,000 Years to Reach You: Messier 13") instead of the name alone,
    # the way the Roman Shorts are titled. (n // 4) splits evenly inside test
    # 26's n % 2 and test 29's (n // 2) % 2. Between the two dates (Central).
    hook_title_from: str = ""
    hook_title_until: str = ""
    # General hook titles (test 32, Dec 11-16): inside test 31's hook-title
    # half, a Short whose caption gives no distance or size opens its title on
    # a hook that is true of every real space photo ("Everything You See Is
    # Real: Messier 82") instead of keeping the plain title. Between the two
    # dates (Central).
    hook_general_from: str = ""
    hook_general_until: str = ""
    # Daytime posting (test 33, Dec 12-18): GitHub runs the evening slots
    # hours late, so Shorts landed between midnight and 5am Central and used
    # up the rolling 24-hour allowance before the daytime slots ran. Between
    # these dates (Central), a scheduled run inside quiet hours posts nothing;
    # the allowance carries to the daytime and backup slots instead.
    daytime_from: str = ""
    daytime_until: str = ""
    quiet_start_hour: int = 23   # Central, inclusive
    quiet_end_hour: int = 6      # Central, exclusive
    # Early subscribe ask (test 34, Dec 13-19): most viewers swipe away before
    # a Short's last line, where the subscribe ask sits. Between these dates
    # (Central), hook Shorts with (n // 8) % 2 == 1 say it right after the hook.
    early_sub_from: str = ""
    early_sub_until: str = ""
    reason_sub_from: str = ""
    reason_sub_until: str = ""
    # Fly-into end card (test 35, Dec 14-19): fly-into Shorts draw about 4x the
    # views of hook Shorts but turn few into subscribers. Between these dates
    # (Central), every other fly-into Short (odd lifetime count) ends on the
    # subscribe end card from test 20 for its last end_card_seconds.
    fly_card_from: str = ""
    fly_reason_from: str = ""
    fly_reason_until: str = ""
    fly_card_until: str = ""
    # Roman Space Telescope first images (romanfeed/roman_first.py): one Short
    # per image ahead of every slot but the sky-event ones until all are up.
    roman_first: bool = False
    # Never the same object twice in this many days (0 = no check). The upload
    # feed only shows the last 15 uploads (about two days at 8 a day), so the
    # Horsehead Nebula went up on Nov 6, 9 and 11.
    repeat_days: int = 0
    # Sky-event Shorts (romanfeed/sky_events.py), Nov 18-25 test: up to
    # sky_event_per_day Shorts in any 24 hours point at a sky event in the
    # next 7 days (data/sky_events.yaml, every date read at an official
    # source). They take the positions in sky_event_slots of every run of 16
    # Shorts; [0, 6, 11, 13] takes one of each hook/calm x opening pair and
    # one of each opening x title pair, so the other tests stay balanced.
    # Between the two dates (Central); blank until = off.
    sky_event_from: str = ""
    sky_event_until: str = ""
    sky_event_per_day: int = 0
    sky_event_slots: list[int] = field(default_factory=lambda: [0, 6, 11, 13])
    # Fly-into Shorts (romanfeed/fly_into.py), test 16: a 20-30 s vertical
    # flight into one real galaxy or nebula picture, made by the journey code.
    # They take the positions in fly_into_slots of every run of 16 Shorts.
    # [2, 4, 9, 15] are the four hook/opening/title combinations the sky-event
    # slots leave once each (one of each odd-parity triple of n % 2, n // 2 % 2,
    # n // 4 % 2), so with both tests on the other 8 are each combination
    # exactly once, and with fly-into alone every pair of tests stays even.
    # Between the two dates (Central); blank until = off. At most
    # fly_into_per_day in any 24 hours.
    fly_into_from: str = ""
    fly_into_until: str = ""
    fly_into_per_day: int = 2
    fly_into_slots: list[int] = field(default_factory=lambda: [2, 4, 9, 15])
    # Test 37: more fly-into Shorts. Between fly_more_from and fly_more_until
    # (Central) the fly-into slots are fly_into_slots plus fly_more_slots and the
    # cap is fly_more_per_day. [3, 5, 8, 14] are the four even-parity
    # combinations the sky-event slots leave, one of each, so every pair of
    # the other tests still loses the same number from both sides.
    fly_more_from: str = ""
    fly_more_until: str = ""
    fly_more_per_day: int = 0
    fly_more_slots: list[int] = field(default_factory=lambda: [3, 5, 8, 14])
    # "You are here" scale Shorts (romanfeed/scale.py), test 21: a field of
    # dots that narrows to one highlighted "you are here" dot, with numbers
    # read at NASA or ESA. scale_total of them, in the positions in
    # scale_slots of every run of 16 Shorts (8 and 12: calm, no end card,
    # not a sky-event or fly-into slot), from scale_from (Central) until
    # scale_total have posted or scale_until has passed. Blank from = off.
    scale_from: str = ""
    scale_until: str = ""
    scale_total: int = 3
    scale_slots: list[int] = field(default_factory=lambda: [8, 12])
    # "How long would it take to reach it?" Shorts (romanfeed/reach.py), test
    # 22: the question on screen from the first frame, a probe flying Earth
    # to the target and the answer at Voyager 1's speed, every distance read
    # at NASA. One per target in romanfeed/reach.TARGETS, in the same slots
    # as the "you are here" Shorts once those are done (they check first),
    # from reach_from (Central) until all have posted or reach_until passes.
    reach_from: str = ""
    reach_until: str = ""
    reach_slots: list[int] = field(default_factory=lambda: [8, 12])
    # Test 39: which set of targets (1 = the Nov 23 nine, 2 = seven more read
    # Dec 16) and whether a subscribe line shows in the first seconds.
    reach_round: int = 1
    reach_ask: bool = False
    # Space rhyme Shorts for kids (romanfeed/rhyme.py), test 23: a four-line
    # rhyme of our own over a NASA or ESA picture, 12 to 15 s, uploaded made
    # for kids. rhyme_total of them, in the positions in rhyme_slots of every
    # run of 16 Shorts (0 and 4: calm, no end card), checked after the
    # fly-into and sky-event slots, from rhyme_from (Central) until all have
    # posted or rhyme_until passes. Blank from = off.
    rhyme_from: str = ""
    rhyme_until: str = ""
    rhyme_total: int = 3
    rhyme_slots: list[int] = field(default_factory=lambda: [0, 4])
    # "Part 2" pairs (romanfeed/part2.py), test 40: Part 1 stops the trip
    # before arrival and says Part 2 is coming; Part 2 goes up at the first
    # run part2_gap_hours later and finishes it. Part 1 takes the positions in
    # part2_slots of every run of 16 Shorts (1 and 7: no running test holds
    # them), only before part2_last_hour (Central) so Part 2 follows the same
    # day; Part 2 is left out of the slot count. Blank from = off.
    part2_from: str = ""
    part2_until: str = ""
    part2_slots: list[int] = field(default_factory=lambda: [1, 7])
    part2_gap_hours: float = 3.0
    part2_last_hour: int = 17
    part2_first_hour: int = 0
    emoji_title_from: str = ""
    emoji_title_until: str = ""


WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


@dataclass
class EarthSettings:
    """Earth-from-orbit videos inside the channel (photos taken from the
    International Space Station). On `weekdays` the daily render uses only the
    Earth source's photos (a nasa_images source with options.subject: earth)
    and these titles; every other day stays deep space. Empty = never."""
    weekdays: list[str] = field(default_factory=list)
    title_template: str = "{lead} | Earth from Space | {length} Relaxing Space Video for Sleep | Space Station Screensaver"
    # Blank = title_template for the extra-length sleep cuts too.
    sleep_title_template: str = ""
    tags: list[str] = field(default_factory=lambda: [
        "earth from space", "earth at night", "international space station", "iss", "planet earth",
        "earth from orbit", "aurora"])


@dataclass
class HistorySettings:
    """The history channel (romanfeed/history): narrated vertical videos about
    the date's events. Posting follows crosspost.mode like everything else;
    `slots` are the Central times the day's videos go out, one each."""
    per_day: int = 3
    voice: str = "en-US-Chirp3-HD-Iapetus"
    music_gain: float = 0.16
    hashtags: list[str] = field(default_factory=lambda: ["#history", "#onthisday", "#todayinhistory", "#historyfacts"])


@dataclass
class CozySettings:
    """Cozy animated scenes (romanfeed/cozy): the library, the monthly
    generator's budget, and the weekly cozy upload.

    `enabled` is the weekly upload's publish switch, the owner's call: off,
    the job renders the video and its metadata as an artifact and uploads
    nothing. `monthly_credits` caps Runway API spend (1 credit = $0.01);
    0 leaves the generator off."""
    repo: str = "Golf4Life27/Roman"
    release_tag: str = "cozy-scenes"
    enabled: bool = False
    privacy: str = "public"
    hours: float = 3.0
    monthly_credits: int = 0
    # Scenes to keep per theme for the weeks ahead; the generator tops up
    # the soonest themes below this first.
    per_theme: int = 2
    lookahead_days: int = 45
    image_model: str = "gemini_image3_pro"
    video_model: str = "seedance2"


@dataclass
class CrosspostSettings:
    """Each Short's social cut, posted to TikTok and Instagram through Zernio
    (romanfeed/crosspost.py). The relay is a Make scenario that holds the
    Zernio key; its webhook URL is the CROSSPOST_RELAY_URL secret.

    mode is the owner's switch:
      off   social cuts are rendered (as artifacts, to watch) and nothing posts
      test  TikTok only, as a draft in the TikTok app's Creator Inbox
            (private until posted there); Instagram is skipped
      on    both platforms, public, at the next slot"""
    mode: str = "off"
    tiktok_account: str = ""      # Zernio account ids (GET /accounts), not secrets
    instagram_account: str = ""
    # Posting times, local to `timezone`. Each Short is scheduled for the
    # first slot at least `lead_minutes` after it is rendered; the Shorts
    # workflow runs ~50 minutes before each slot (.github/workflows/shorts.yml).
    slots: list[str] = field(default_factory=lambda: ["12:00", "19:00", "21:30", "23:30"])
    timezone: str = "America/Chicago"
    lead_minutes: int = 5
    # Zernio's posting queue holding the slots above (created 2026-10-09).
    # With it set, each Short's clip takes the queue's next free slot, so
    # GitHub starting a run late (hours, measured) no longer moves a post.
    queue_profile: str = ""
    queue_id: str = ""
    made_with_ai: bool = True     # TikTok's AI disclosure: the voice is synthetic
    # Instagram Trial Reels: shown to non-followers first. Off by default;
    # worth a test once the account has some posts.
    instagram_trial: bool = False
    release_tag: str = "social-clips"
    keep_days: int = 30           # clips are deleted from the release after this
    hashtags: list[str] = field(default_factory=lambda: ["#space", "#sleepmusic", "#ambient", "#relaxing"])
    # The weekly cozy clip (romanfeed/cozy/clip.py, cozy-clip.yml): the
    # season's cozy scene, posted on its own slot so it never doubles up with
    # a Short. Posting follows `mode` like everything above.
    cozy_slots: list[str] = field(default_factory=lambda: ["20:15"])
    cozy_seconds: int = 20        # two passes of the 10 s loop, so it replays seamlessly
    cozy_hashtags: list[str] = field(default_factory=lambda: ["#cozy", "#ambience", "#sleep", "#cozyvibes"])


@dataclass
class JourneySettings:
    """Fly-into journeys (romanfeed/journey, .github/workflows/journey.yml):
    one real telescope image, flown into with depth parallax, as a long video.

    `enabled` is the PUBLISH SWITCH, the owner's call: false, the workflow
    renders previews only and nothing uploads. With it on, the scheduled run
    uploads on each date in `dates` (YYYY-MM-DD, UTC), or every day if
    `dates` is empty. Privacy follows publish.privacy like everything else."""
    enabled: bool = False
    dates: list[str] = field(default_factory=list)
    hours: float = 1.0
    extra_lengths_hours: list[float] = field(default_factory=lambda: [8.0])
    calm_minutes: float = 20.0                # lively start, settled by then (music and camera)
    sleep_dark_after_minutes: float = 45.0    # long cuts go dark after this; 0 = loop calm passes instead
    depth: str = "auto"                       # auto | model | brightness
    min_width: int = 3000                     # flying in needs pixels to spare
    title_template: str = "{verb} Into {lead} | Real {telescope} Image | Space Ambient"
    sleep_title_template: str = "{verb} Into {lead} | Real {telescope} Image | {length} Space Ambient for Sleep"
    short_seconds: float = 24.0
    workers: int = 0                          # render processes; 0 = one per core, less one


@dataclass
class ChannelConfig:
    channel: ChannelInfo
    video: VideoSettings
    sources: list[SourceSettings]
    audio: AudioSettings
    publish: PublishSettings
    live: LiveSettings = field(default_factory=LiveSettings)
    path: Path | None = None
    shorts: ShortsSettings = field(default_factory=ShortsSettings)
    cozy: CozySettings = field(default_factory=CozySettings)
    crosspost: CrosspostSettings = field(default_factory=CrosspostSettings)
    earth: EarthSettings = field(default_factory=EarthSettings)
    history: HistorySettings = field(default_factory=HistorySettings)
    journey: JourneySettings = field(default_factory=JourneySettings)

    @property
    def enabled_sources(self) -> list[SourceSettings]:
        return [s for s in self.sources if s.enabled]


def _build(cls, data: dict[str, Any] | None):
    data = dict(data or {})
    known = {f for f in cls.__dataclass_fields__}
    unknown = set(data) - known
    if unknown:
        raise ValueError(f"Unknown keys for {cls.__name__}: {sorted(unknown)}")
    return cls(**data)


def _build_live(data: dict[str, Any] | None) -> LiveSettings:
    data = dict(data or {})
    lanes = [_build(LaneSettings, x) for x in data.pop("lanes", None) or []]
    always = [_build(AlwaysSettings, x) for x in data.pop("always", None) or []]
    ws = data.pop("workshop", None)
    fw = data.pop("farewell", None)
    live = _build(LiveSettings, data)
    live.workshop = _build(WorkshopSettings, ws) if ws else None
    live.farewell = _build(FarewellSettings, fw) if fw else None
    live.lanes = lanes
    live.always = always
    return live


def load_config(path: str | Path) -> ChannelConfig:
    path = Path(path)
    raw = yaml.safe_load(path.read_text()) or {}
    sources = [_build(SourceSettings, s) for s in raw.get("sources", [])]
    cfg = ChannelConfig(
        channel=_build(ChannelInfo, raw.get("channel")),
        video=_build(VideoSettings, raw.get("video")),
        sources=sources,
        audio=_build(AudioSettings, raw.get("audio")),
        publish=_build(PublishSettings, raw.get("publish")),
        live=_build_live(raw.get("live")),
        path=path,
        shorts=_build(ShortsSettings, raw.get("shorts")),
        cozy=_build(CozySettings, raw.get("cozy")),
        crosspost=_build(CrosspostSettings, raw.get("crosspost")),
        earth=_build(EarthSettings, raw.get("earth")),
        history=_build(HistorySettings, raw.get("history")),
        journey=_build(JourneySettings, raw.get("journey")),
    )
    if cfg.publish.mode not in {"dry-run", "upload"}:
        raise ValueError("publish.mode must be 'dry-run' or 'upload'")
    if cfg.publish.privacy not in {"private", "unlisted", "public"}:
        raise ValueError("publish.privacy must be private, unlisted or public")
    if cfg.shorts.privacy not in {"private", "unlisted", "public"}:
        raise ValueError("shorts.privacy must be private, unlisted or public")
    if not 15 <= cfg.shorts.seconds <= 60:
        raise ValueError("shorts.seconds must be between 15 and 60")
    if cfg.channel.subject not in {"space", "ocean", "aviation"}:
        raise ValueError("channel.subject must be space, ocean or aviation")
    if cfg.audio.style not in {"space", "ocean", "aviation"}:
        raise ValueError("audio.style must be space, ocean or aviation")
    if cfg.audio.source not in {"library", "composed"}:
        raise ValueError("audio.source must be 'library' or 'composed'")
    _check_live(cfg.live)
    if cfg.live.scenes not in {"off", "alternate", "always"}:
        raise ValueError("live.scenes must be off, alternate or always")
    if cfg.cozy.privacy not in {"private", "unlisted", "public"}:
        raise ValueError("cozy.privacy must be private, unlisted or public")
    if cfg.crosspost.mode not in {"off", "test", "on"}:
        raise ValueError("crosspost.mode must be off, test or on")
    for t in cfg.crosspost.slots:
        hh, _, mm = t.partition(":")
        if not (hh.isdigit() and mm.isdigit() and int(hh) < 24 and int(mm) < 60):
            raise ValueError(f"crosspost.slots: {t!r} is not HH:MM")
    bad_days = [d for d in cfg.earth.weekdays if d not in WEEKDAYS]
    if bad_days:
        raise ValueError(f"earth.weekdays: {bad_days} are not among {list(WEEKDAYS)}")
    if not 0.5 <= cfg.cozy.hours <= 11.5:
        raise ValueError("cozy.hours must be between 0.5 and 11.5")
    _check_journey(cfg.journey)
    s = cfg.shorts
    from romanfeed.publish import schedule

    schedule.check([cfg.publish.publish_at] if cfg.publish.publish_at else [], "publish.publish_at")
    schedule.check(s.publish_slots, "shorts.publish_slots")
    if not (set(s.fly_into_publish_slots) | set(s.social_publish_slots)) <= set(s.publish_slots):
        raise ValueError("shorts.fly_into_publish_slots and social_publish_slots must be some of shorts.publish_slots")
    if any(not 0 <= p < 16 for p in s.part2_slots):
        raise ValueError("shorts.part2_slots are positions 0-15 in every run of 16 Shorts")
    if s.part2_from and set(s.part2_slots) & (set(s.sky_event_slots) | set(s.fly_into_slots)
                                              | set(s.fly_more_slots) | set(s.reach_slots)):
        raise ValueError("shorts.part2_slots must not share a position with the sky-event, fly-into or reach slots")
    if not 0 <= s.part2_first_hour < s.part2_last_hour:
        raise ValueError("shorts.part2_first_hour must be 0 or more and before part2_last_hour")
    if not 0 < s.part2_last_hour <= 24 or s.part2_gap_hours < 0:
        raise ValueError("shorts.part2_last_hour must be 1-24 and shorts.part2_gap_hours not negative")
    if any(not 0 <= p < 16 for p in s.fly_into_slots):
        raise ValueError("shorts.fly_into_slots are positions 0-15 in every run of 16 Shorts")
    if set(s.fly_into_slots) & set(s.sky_event_slots):
        raise ValueError("shorts.fly_into_slots must not share a position with shorts.sky_event_slots")
    if any(not 0 <= p < 16 for p in s.fly_more_slots):
        raise ValueError("shorts.fly_more_slots are positions 0-15 in every run of 16 Shorts")
    if set(s.fly_more_slots) & (set(s.sky_event_slots) | set(s.fly_into_slots)):
        raise ValueError("shorts.fly_more_slots must not share a position with the sky-event or fly-into slots")
    if s.reach_round not in (1, 2):
        raise ValueError("shorts.reach_round is 1 or 2")
    if s.reach_from and set(s.reach_slots) & (set(s.sky_event_slots) | set(s.fly_into_slots) | set(s.fly_more_slots)):
        raise ValueError("shorts.reach_slots must not share a position with the sky-event or fly-into slots")
    return cfg


def _check_journey(j: JourneySettings) -> None:
    from datetime import date as _date

    if j.depth not in {"auto", "model", "brightness"}:
        raise ValueError("journey.depth must be auto, model or brightness")
    if not 0.05 <= j.hours <= 11.5:
        raise ValueError("journey.hours must be between 0.05 and 11.5")
    if any(not 0 < h <= 11.5 for h in j.extra_lengths_hours):
        raise ValueError("journey.extra_lengths_hours must each be > 0 and <= 11.5")
    if not 20 <= j.short_seconds <= 30:
        raise ValueError("journey.short_seconds must be between 20 and 30")
    for d in j.dates:
        try:
            _date.fromisoformat(str(d))
        except ValueError:
            raise ValueError(f"journey.dates: {d!r} is not YYYY-MM-DD") from None


def _check_live(live: LiveSettings) -> None:
    """Fail at load time, not at 9 PM, on a live block that cannot work.

    hours above the ceiling is rejected rather than quietly clamped: someone
    who wrote `hours: 24` meant something this code will never do, and should
    hear so. (The runtime clamps anyway, as one more layer.)"""
    from zoneinfo import ZoneInfo

    if not 0 < live.hours <= LIVE_MAX_HOURS:
        raise ValueError(f"live.hours must be > 0 and <= {LIVE_MAX_HOURS} (YouTube archives streams under 12 h only)")
    try:
        hh, mm = (int(x) for x in live.start_local.split(":"))
        if not (0 <= hh < 24 and 0 <= mm < 60):
            raise ValueError
    except ValueError:
        raise ValueError("live.start_local must be HH:MM") from None
    try:
        ZoneInfo(live.timezone)
    except Exception:
        raise ValueError(f"live.timezone {live.timezone!r} is not an IANA time zone") from None
    if live.keep_files < 1:
        raise ValueError("live.keep_files must be at least 1")
    ids = [lane.id for lane in live.lanes]
    if len(set(ids)) != len(ids) or "night" in ids:
        raise ValueError("live.lanes: ids must be unique and not 'night'")
    for lane in live.lanes:
        if not 0 < lane.hours <= LIVE_MAX_HOURS:
            raise ValueError(f"live.lanes {lane.id}: hours must be > 0 and <= {LIVE_MAX_HOURS}")
        if not lane.key_env or lane.key_env == "YOUTUBE_STREAM_KEY":
            raise ValueError(f"live.lanes {lane.id}: key_env must name its own stream key")
        for t in lane.starts:
            hh, _, mm = t.partition(":")
            if not (hh.isdigit() and mm.isdigit() and int(hh) < 24 and int(mm) < 60):
                raise ValueError(f"live.lanes {lane.id}: start {t!r} is not HH:MM")
    always_ids = [x.id for x in live.always]
    if len(set(always_ids)) != len(always_ids) or set(always_ids) & set(ids + ["night"]):
        raise ValueError("live.always: ids must be unique and differ from the lanes' and 'night'")
    keys = ["YOUTUBE_STREAM_KEY"] + [lane.key_env for lane in live.lanes]
    for x in live.always:
        if not x.key_env or x.key_env in keys:
            raise ValueError(f"live.always {x.id}: key_env must name its own stream key")
        keys.append(x.key_env)
        if not x.key_name.strip():
            raise ValueError(f"live.always {x.id}: key_name must be the stream key's name in Studio")
        if x.music_minutes < 10:
            raise ValueError(f"live.always {x.id}: music_minutes must be at least 10")
