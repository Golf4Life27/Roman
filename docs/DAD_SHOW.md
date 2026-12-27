# The Stick Figure Dad Show

A hand-drawn kids' cartoon on its own channel, @StickFigureDadShow
(`UCdf7tzEpczpr9OoMrG8OHTg`). The episodes are drawn and mixed elsewhere; this
repository only uploads finished ones, the way Space Screens' sister channels
do, and never renders one.

## How an episode goes up

1. A folder with `film.mp4`, `cover.jpg` and `episode.json` (title,
   description, tags) is sealed: `python -m romanfeed.show seal --folder F
   --public-key K --out ep01.sealed`. K is the "Sealing key" notice on any
   Dad show run. Anyone may seal; only this repository's Actions can open.
2. `ep01.sealed` goes on the `dad-show-episodes` branch (its own history, kept
   away from main), and its checksum, time and
   `approved` go in `config/shows/stick-figure-dad.yaml`.
3. The daily job uploads it up to 5 days early, private, with the public time
   set, so YouTube releases it on schedule.

## Safety

- The access token must belong to the exact channel id and name, checked
  before every upload, and the reply is checked again. Space Screens, Deep
  Blue Screens and Night Flight Screens are refused by id.
- A marker tag on each upload stops a second copy.
- One new upload per run. A sealed file whose checksum differs is refused.
- Switches, each the owner's word: `made_for_kids` (null stops everything),
  `public` (off keeps uploads private), `approved` per episode.

## One-time access

`connect/stick-figure-dad.txt` (or the Connect channel workflow with slug
`stick-figure-dad`) shows a code for google.com/device. The owner signs in,
picks The Stick Figure Dad Show and allows. The code lives 30 minutes.

## Rules that decide the money

YouTube's inauthentic-content policy names characters put in the same
situation over and over with the same outcome, and template-made stories.
Every episode needs its own problem, setting and ending. Kids' quality rules
also count against confusing stories, product promotion and unsafe behaviour.
