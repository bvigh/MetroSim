# Pictures, sounds and voices

The game needs **no media files**.  Every station, train and person is drawn
by code, and every sound - the motor, the doors, the horn - is computed when
the game starts.  That was a decision: the game runs anywhere, the repository
contains nothing whose licence is in doubt, and a line of your own gets its
stations without anyone having to paint them.

Files can still make it better.  Any figure and any sound can be **replaced**
by a file, and the announcements can get a real voice.  This page explains
how, where suitable media can be found, what they may cost - and, at the end,
[how you can help](#how-you-can-help).

- [Where the game looks for files](#where-the-game-looks-for-files)
- [Pictures](#pictures)
- [Sounds](#sounds)
- [Announcements](#announcements)
- [The font](#the-font)
- [What a file cannot change](#what-a-file-cannot-change)
- [Licences: what may go into the repository](#licences-what-may-go-into-the-repository)
- [Where to find media](#where-to-find-media)
- [Making media with AI](#making-media-with-ai)
- [How you can help](#how-you-can-help)
- [Why there is no London line](#why-there-is-no-london-line)

## Where the game looks for files

In four `assets` folders, one after the other - a file in a later folder wins:

1. the folder inside the game, [`src/metrosim/data/assets`](../src/metrosim/data/assets)
   (it ships almost empty),
2. `assets/` in the folder the game is started from,
3. `assets/` in the settings folder of the game (`~/.config/metrosim` on
   Linux, `%APPDATA%\MetroSim` on Windows),
4. every folder given with `--assets FOLDER`.

```
assets/
    sprites/cat.png                      a picture for actors of kind "cat"
    sprites/cat_eat.png                  ... while their state is "eat"
    sounds/horn.ogg                      replaces the built-in horn
    sounds/quack.ogg                     a new sound for game.sound("quack")
    announcements/az_opera_kovetkezik.ogg    the voice for one announcement
    fonts/game.ttf                       the font of the whole game
    CREDITS.md                           where every file comes from
```

While the game is running, **F5** reads pictures and sounds again (together
with the extensions), so you can draw, save, press F5 and look.

`assets/` in the project folder is listed in `.gitignore`: it is *your*
folder, and nothing in it is committed by accident.

## Pictures

`sprites/<kind>.png` is drawn for every actor of that kind - the ones an
extension creates with `game.spawn("<kind>", ...)`.

| | |
|---|---|
| **Name** | the kind in small letters without accents: `teddy.png`, `ice_cream_van.png` |
| **For one state** | `teddy_happy.png` is used while `actor.state == "happy"`; otherwise `teddy.png` |
| **Format** | PNG with a transparent background (JPEG and WebP also work) |
| **Direction** | draw the figure looking to the **right** - the game mirrors it when the actor faces left |
| **Where it stands** | on the bottom edge of the picture, so leave no empty rows below the feet |
| **How big** | new kinds are drawn 1 m tall; say otherwise with `game.spawn("giraffe", height=4.5)` |
| **Resolution** | one metre is 34 pixels on the screen (24 when zoomed out); two or three times that keeps a picture sharp: about 128 pixels high for a person |

Pictures can also replace the figures the game draws itself.  They are then
drawn as tall as the drawn ones:

| Kind | Height | States worth a picture of their own |
|---|---|---|
| `person`, `passenger`, `police`, `firefighter`, `worker`, `thief`, `driver` | 1.74 m | `walk`, `run`, `angry`, `wave`, `spray`, `arrested` |
| `cat` | 0.8 m | `walk`, `eat` |
| `fire` | 2 m at full size - it shrinks while it is being put out | `sprayed` |
| `bomb` | 0.9 m | - |

A drawn figure moves its legs; a picture does not.  The passengers of the
crowd, the driver and the trains are always drawn by the game.

The guide has a small example:
[`docs/examples/assets/sprites/teddy.png`](examples/assets/sprites/teddy.png),
used in [lesson 8](extension-guide.md#lesson-8---your-own-pictures-and-sounds).

## Sounds

`sounds/<name>.ogg` (or `.wav`) is played instead of the built-in sound of
that name - or adds a new one that an extension can play with
`game.sound("<name>")`.

```bash
uv run metrosim --list-sounds
```

| Sound | When it is heard |
|---|---|
| `door_open`, `door_close` | the doors move |
| `door_signal_beeps`, `door_signal_buzzer`, `door_signal_tone` | the warning before the doors close - the line file chooses one ([lines.md](lines.md#sounds)) |
| `brake_hiss`, `brake_squeal` | the train comes to a stand; an emergency stop |
| `clack` | a rail joint (not on rubber tyres) |
| `horn`, `click`, `deny` | the horn, a button, a button that refuses |
| `chime` | before an announcement |
| `radio`, `attention`, `phone` | a radio message, a dialog, a call |
| `score_up`, `score_down` | points |
| `alarm`, `siren`, `crash`, `explosion`, `whistle`, `cheer`, `meow`, `purr` | for scenarios |

Three sounds play all the time and are repeated without a gap, so a
replacement must be a *loop* - its end has to fit its beginning:

| Loop | What it is |
|---|---|
| `rolling_steel`, `rolling_rubber` | the wheels; louder with speed |
| `station` | the murmur of a platform while the doors are open |

The motor is made of five such loops, `motor_0` (slow) to `motor_4` (fast),
which the game blends by speed.  Replace all five or none.  A file called
`motor_dc_0` or `motor_inverter_0` is only used on lines with that kind of
motor ([lines.md](lines.md#sounds)).

OGG Vorbis is the better choice (small files); WAV works everywhere.  Any
sample rate will do.

## Announcements

Every announcement appears as text on the screen and is preceded by a chime.
If there is a recording of exactly that text, the game also says it - after
the chime, and never two at once.

The name of the file is the text in small letters without accents, with `_`
for everything that is not a letter or a number:

```bash
uv run metrosim --list-announcements budapest_m1
```

```
  az_opera_kovetkezik.ogg
      Az Opera következik.
```

The list shows first what a trip over the whole line needs (27 files for the
M1, 28 for the M2, 56 for Paris line 1) and then the texts that are only
heard when a trip ends at another station.

A text that ends in a question mark gets `_q` at the end of its name.  That
is for Paris, where the name of a station is said twice: on the way in with
a rising voice (`bastille_q.ogg` for "Bastille ?") and at the platform with a
falling one (`bastille.ogg` for "Bastille.").  If there is no `_q` file the
plain one is used for both.

### A voice from your own computer

[`tools/voice_announcements.py`](../tools/voice_announcements.py) makes all
recordings of a line with a text-to-speech program.  The default is
[Piper](https://github.com/OHF-Voice/piper1-gpl), which is free, runs without
the internet once a voice is fetched, and has Hungarian and French voices:

```bash
uv run --with piper-tts python -m piper_tts.download_voices hu_HU-anna-medium --data-dir voices
uv run --with piper-tts python tools/voice_announcements.py budapest_m2
```

The first command fetches the voice into a folder `voices` (roughly 60 MB; the
folder is in `.gitignore`).  The second writes the recordings to
`assets/announcements` and notes in `assets/CREDITS.md` how they were made.
Start the game and listen.

| Line | Voice the script picks | Licence of the voice data |
|---|---|---|
| `budapest_m1`, `budapest_m2` | `hu_HU-anna-medium` (others: `berta`, `imre`) | CC0 |
| `paris_m1` | `fr_FR-siwis-medium` | CC BY 4.0 - name the SIWIS corpus in the credits |

Useful options: `--voice NAME`, `--all` (also the texts for shorter trips),
`--force` (make existing files again), `--dry-run` (only show the list), and
`--command` for any other program - `{text}` stands for the sentence and
`{file}` for the file to write:

```bash
uv run python tools/voice_announcements.py paris_m1 --command "my-speech-program --out {file} {text}"
```

Two things to know about Piper: its program is under the GPL-3.0, which is
why the game does not contain it and only uses the sound files it writes; and
the voices were not listened to when this page was written - try one sentence
before you make a hundred.

### Why not the real announcements?

Because they are not free to use.  A recording made in a station and published
under a Creative Commons licence clears the rights of the person who held the
microphone - not those of the speaker or of the operator.  BKK's metro
announcements are studio recordings by a well-known voice artist.  Use a
synthetic voice, or your own.

## The font

`fonts/game.ttf` (or `.otf`) replaces the font of the whole game.  The game
needs the letters of Hungarian (ő, ű) and French (é, ç, œ).  A new font is
only picked up when the game starts.

## What a file cannot change

Stations, tunnels, trains and the driver's desk are painted by code.  Their
colours and shapes come from the line file - see
[lines.md](lines.md#style-how-the-stations-look).  There is no way yet to put
a photograph or a painted picture on a station wall; that would be the next
thing to build if generated pictures of stations are wanted (see
[how you can help](#how-you-can-help)).

## Licences: what may go into the repository

The code is under the MIT licence.  Media are not code, and almost every
picture or sound on the internet has a licence of its own.  The rules of this
project:

1. **Your own `assets/` folder is never committed.**  Try out whatever you
   like there.
2. **Media that ship with the game** go into `src/metrosim/data/assets` and
   must be listed in the [`CREDITS.md`](../src/metrosim/data/assets/CREDITS.md)
   of that folder: file, author, source, licence, and what was changed.  A
   test fails if a file is missing from the list.
3. **Only these licences**: CC0, CC BY, CC BY-SA, or "made for this project"
   (then it is MIT like the code).  CC BY-SA files stay CC BY-SA after
   editing - that is fine as long as the credits say so.
4. **Not these**: anything "non-commercial" (NC), GFDL-only files, sound
   libraries that forbid passing on the files, real announcements, and
   logos or trademarks of the operators.
5. **Generated media** need the model, the service and the prompt in the
   credits, and a service whose terms leave the result to you.

Station names, line colours and the order of the stations are facts, not
media, and are used freely.  The game is not connected with BKK, BKV or RATP
and does not use their logos.

## Where to find media

What a search on **6 December 2026** found.  Numbers change and licences are
set per file, so check each file before using it.  Things marked (?) were not
confirmed on the provider's own page.

### Pictures

| Source | What is there | Notes |
|---|---|---|
| [Wikimedia Commons](https://commons.wikimedia.org/wiki/Category:Budapest_Metro_line_1) | M1: about 540 files in 11 station categories; M2: about 1,380; Paris line 1: station signs, MP 89 and MP 05 trains, 26 station categories | mostly CC BY-SA; almost all are photographs taken at an angle - good as *reference*, not as side views |
| [metros_hu](https://github.com/christo161/metros_hu) | a side elevation drawing of the Ganz M1 train (SVG) | the repository is CC0, the copy on Commons CC BY-SA 4.0 |
| [Openverse](https://openverse.org) | searches Flickr and Commons at once; filter "commercial use" | licence per picture |
| [Kenney](https://kenney.nl), [OpenGameArt](https://opengameart.org), [itch.io](https://itch.io/game-assets/free/tag-trains) | general game art | no side-view metro train was found (?) |

Clean side views of stations do not exist as photographs - a platform cannot
be photographed from where the game's camera stands.  That is the reason the
stations are painted by code from descriptions and photographs.

### Sounds

| Source | What is there | Notes |
|---|---|---|
| [Freesound](https://freesound.org) | "paris metro": 115 recordings (57 CC0), "budapest metro": 40 (13 CC0), "subway doors": 368 (204 CC0) | a free account is needed to download; skip the "NC" ones |
| ... one find | [the door buzzer and the doors of a Paris train](https://freesound.org/people/wlabarron/sounds/510932/) | CC0 |
| Wikimedia Commons | about 76 Paris recordings (MP 89 and MP 05 arriving and leaving), 2 from Budapest | CC BY-SA |
| Pixabay, Sonniss GDC bundles, Zapsplat, BBC Sound Effects | large libraries | **not usable here**: their licences do not allow putting the files into a public repository |

Recordings of real trains contain everything at once - motor, wheels, people,
echo.  The game needs the parts separately (a motor loop, one door, one
buzzer), so field recordings have to be cut and cleaned, or the part is
generated.

## Making media with AI

Prices as published on 6 December 2026.

| For | Service | Price | Notes |
|---|---|---|---|
| pictures | [fal.ai](https://fal.ai/pricing): FLUX.2 pro, Recraft V3 | $0.03-0.04 per picture | one account for many models, also sound; has a connector (MCP) for Claude Code |
| pictures with a transparent background | [Ideogram](https://ideogram.ai/features/api-pricing) | $0.03-0.10 per picture, $10 minimum | has a connector |
| pixel art | [PixelLab](https://www.pixellab.ai/pixellab-api) | about $0.01 per picture | has a connector |
| sound effects | [ElevenLabs](https://elevenlabs.io/pricing) sound effects | the $6/month plan is enough for about 150 effects; through fal.ai $0.002 per second | the free plan has no commercial licence |
| voices | Piper (see above) | free, on your own computer | the quality was not checked |
| voices | ElevenLabs | about $0.08 per 1,000 letters - a whole line costs less than ten cents | speaks Hungarian and French |

A rough budget for everything the game could use - 60 pictures, 40 sound
effects, the announcements of all three lines: **5 to 12 US dollars**, most of
it for trying pictures again until they fit.

What generated pictures are good for here: figures (a cat, a firefighter, a
thief), things for scenarios, posters.  What they are bad at: a consistent
set of animation frames, lettering, and exact side views of a real train.

## How you can help

The game is complete without any of this - these are improvements, in the
order of how much they add for how little effort.  For each one I need your
**explicit go-ahead**, because it means downloading files or spending money.

### 1. Give the lines a voice (free, 10 minutes)

Run the two Piper commands from [above](#a-voice-from-your-own-computer) for
`budapest_m1`, `budapest_m2` and - with the French voice - `paris_m1`.  Or
tell me to do it: "download Piper and the voices hu_HU-anna-medium and
fr_FR-siwis-medium and make the announcements" is enough.  Then please
**listen** and say whether the voices are good enough; if not, ElevenLabs is
the paid alternative.

### 2. Tell me how it sounds and feels

I could run the game only without a window and without loudspeakers.  Nobody
has heard the synthesised sounds yet, and nobody has held the joystick.

- Start `uv run metrosim`, drive two stations and note which sounds are
  wrong, too loud or annoying.
- Plug in the Thrustmaster T.Flight Hotas X, open *Controls* in the menu and
  check that the throttle and the buttons do what the screen says (see the
  [README](../README.md#joystick)).

### 3. Connect a picture and sound generator (about $20 of credit)

With a connector I can generate, look at and install media myself.

1. Make an account at [fal.ai](https://fal.ai) and add credit - $20 is far
   more than needed.
2. In a terminal:

   ```bash
   claude mcp add --transport http --scope user fal https://mcp.fal.ai/mcp-relay
   ```

3. Start Claude Code, type `/mcp`, choose `fal`, then *Authenticate*, and
   sign in in the browser.
4. Tell me what to make first.  My suggestion: the door and motor sounds of
   one line, then figures for the scenarios.

Other connectors work the same way, if you prefer them:

```bash
claude mcp add --transport http ideogram https://mcp.ideogram.ai/mcp
```

ElevenLabs offers its connector at `https://api.elevenlabs.io/v1/mcp` (sign
in through the browser; its documentation describes adding it in the Claude
app under *Settings > Connectors*).

### 4. Download a few free recordings by hand

Freesound needs a personal account, so this is yours to do: download CC0
recordings (start with the Paris door buzzer linked above) into `assets/sounds/`
under the name of the sound they replace, and add a line to
`assets/CREDITS.md`.  Tell me and I will cut and loop them.

### 5. Decide what is committed

Voices and generated media can stay on your computer (`assets/`) or ship with
the game (`src/metrosim/data/assets`, with credits).  Shipping them makes the
download bigger - the announcements of one line are a few MB as WAV, well
under 1 MB as OGG - and makes you the one who vouches for their licences.

### 6. Photographs, if you are in Budapest or Paris

Your own photographs are the only ones with no licence question at all.
Useful: station walls photographed straight on from the opposite platform,
name signs, the trains from the side.  They would be reference for the
painted stations today - and material for real station pictures later.

## Why there is no London line

London was considered, because it has by far the most free photographs and
recordings.  But what makes a station look like London is exactly what
Transport for London licenses for money: the roundel, the Johnston lettering,
the seat fabrics, the map, even the words "Mind the gap".  Its published
guidance asks for a licence for *every* third-party use, with fees in the
thousands of pounds, and does not allow passing the rights on - which an
open-source project would have to do.  A London line without any of that
would be a line that does not look like London.

The data would be easy (TfL's open data lists every station with the track
geometry), so a `london_*.toml` with generic stations is a quiet afternoon's
work for anyone who wants it - see [lines.md](lines.md).  It just cannot ship
with the things people would recognise.
