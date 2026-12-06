"""A metro line: stations, speed limits and signals along a 1-D track.

Positions are measured in metres from the start of the line and always grow
in the direction of travel.  Driving a line "backwards" is done by building a
mirrored :class:`Line` (see :func:`build_line`), so the simulation never has
to deal with negative speeds.

Lines are described in small TOML files in ``metrosim/data/lines``.  See
``docs/lines.md`` for the format.
"""

from __future__ import annotations

import re
import tomllib
import unicodedata
from dataclasses import dataclass, field, replace
from importlib import resources
from pathlib import Path
from typing import Any

from .train import TrainSpec
from .units import kmh_to_ms

#: Tunnel before the first platform and after the last one, metres.
LEAD_IN = 80.0
TAIL = 45.0
#: The platform continues this far beyond the stop marker.
STOP_MARGIN = 1.5
#: Spare platform behind the rear of a perfectly stopped train.
PLATFORM_SLACK = 7.0


def slugify(text: str) -> str:
    """Turn ``"Déli pályaudvar"`` into ``"deli_palyaudvar"``."""
    normalised = unicodedata.normalize("NFKD", text)
    ascii_text = normalised.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "_", ascii_text.lower()).strip("_")


def announcement_file_name(text: str) -> str:
    """The file name (without ending) of a recording of an announcement.

    ``"A Deák Ferenc tér következik."`` -> ``"a_deak_ferenc_ter_kovetkezik"``

    A question gets ``_q`` at the end: in Paris the name of the station is
    said twice, first with a rising voice (``"Bastille ?"`` -> ``"bastille_q"``)
    and then with a falling one (``"Bastille."`` -> ``"bastille"``).
    """
    name = slugify(text)[:96]
    return f"{name}_q" if text.rstrip().endswith("?") else name


@dataclass
class Station:
    """One station of a line.

    The most useful attributes for extensions:

    ``name``
        The real name of the station, e.g. ``"Blaha Lujza tér"``.
    ``position``
        Where the *front* of the train should stop (the stop marker), metres.
    ``platform_start`` / ``platform_end``
        The two ends of the platform, metres.
    ``index``
        0 for the first station of the trip, 1 for the second, ...
    """

    name: str
    index: int = 0
    #: Middle of the platform, metres from the start of the line.
    center: float = 0.0
    platform_length: float = 100.0
    #: Scheduled time with the doors open, seconds.
    dwell: float = 20.0
    #: The doors must stay open at least this long, seconds.
    min_dwell: float = 10.0
    #: Relative number of passengers (1.0 = average station).
    popularity: float = 1.0
    is_terminus: bool = False
    #: Free-form hints for the renderer (colours, decorations).
    style: dict = field(default_factory=dict)
    notes: str = ""

    @property
    def id(self) -> str:
        """A name that is safe for file names: ``"blaha_lujza_ter"``."""
        return slugify(self.name)

    @property
    def platform_start(self) -> float:
        return self.center - self.platform_length / 2.0

    @property
    def platform_end(self) -> float:
        return self.center + self.platform_length / 2.0

    @property
    def position(self) -> float:
        """The stop marker: where the front of the train should come to rest."""
        return self.platform_end - STOP_MARGIN

    def contains(self, x: float) -> bool:
        """Is the position ``x`` (metres) alongside this platform?"""
        return self.platform_start <= x <= self.platform_end

    def stop_window(self, train_length: float) -> tuple[float, float]:
        """Positions of the train front for which the whole train is at the platform."""
        return (self.platform_start + train_length, self.platform_end)

    def random_x(self, rng: Any, margin: float = 2.0) -> float:
        """A random position somewhere along the platform."""
        return rng.uniform(self.platform_start + margin, self.platform_end - margin)

    def __repr__(self) -> str:
        return f"<Station {self.index}: {self.name} at {self.position:.0f} m>"


@dataclass
class Signal:
    """A lineside signal.  ``aspect`` is ``"green"``, ``"yellow"`` or ``"red"``."""

    position: float
    kind: str = "block"
    aspect: str = "green"
    id: str = ""

    @property
    def is_red(self) -> bool:
        return self.aspect == "red"

    def __repr__(self) -> str:
        return f"<Signal {self.id or self.kind} at {self.position:.0f} m: {self.aspect}>"


@dataclass(frozen=True)
class SpeedZone:
    """A stretch of track with its own speed limit."""

    start: float
    end: float
    limit_kmh: float
    note: str = ""


@dataclass(frozen=True)
class SceneryZone:
    """A stretch of the line that does not look like an ordinary tunnel.

    ``kind`` is ``"surface"`` (open air), ``"bridge"`` or ``"tunnel"``.
    """

    start: float
    end: float
    kind: str = "surface"


#: Hungarian vowels: station names starting with one of these take "az".
_HUNGARIAN_VOWELS = "aáeéiíoóöőuúüű"


def definite_article(name: str, language: str) -> str:
    """The definite article that goes in front of a station name.

    Only Hungarian needs one: ``"a"`` or ``"az"`` (``"az Astoria"``,
    ``"a Deák Ferenc tér"``).  For every other language it is empty.
    """
    if language != "hu" or not name:
        return ""
    return "az" if name[0].lower() in _HUNGARIAN_VOWELS else "a"


class _Placeholders(dict):
    """Leaves unknown ``{placeholders}`` in a text as they are."""

    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


class Line:
    """A line as driven in one direction, from ``stations[0]`` to ``stations[-1]``."""

    def __init__(
        self,
        id: str,
        name: str,
        stations: list[Station],
        train: TrainSpec,
        *,
        city: str = "",
        color: str = "#888888",
        text_color: str = "#FFFFFF",
        speed_limit_kmh: float = 70.0,
        zones: list[SpeedZone] | None = None,
        signals: list[Signal] | None = None,
        theme: str = "generic",
        start_time: str = "08:00",
        meta: dict | None = None,
    ) -> None:
        if len(stations) < 2:
            raise ValueError("A line needs at least two stations.")
        self.id = id
        self.name = name
        self.stations = stations
        self.train = train
        self.city = city
        self.color = color
        self.text_color = text_color
        self.speed_limit_kmh = speed_limit_kmh
        self.zones = sorted(zones or [], key=lambda zone: zone.start)
        self.signals = sorted(signals or [], key=lambda signal: signal.position)
        self.theme = theme
        self.start_time = start_time
        self.meta = meta or {}
        #: Stretches in the open air and the like (everything else is tunnel).
        self.scenery: list[SceneryZone] = []
        #: Hints for the renderer that apply to the whole line (colours ...).
        self.style: dict = {}
        #: Texts of the public announcements, see :meth:`announcement`.
        self.announcements: dict = {}
        #: Hints for the sound: ``door_signal``, ``motor``, ``wheels``.
        self.sounds: dict = {}
        self.length = stations[-1].platform_end + TAIL

    # --------------------------------------------------------------- stations
    @property
    def origin(self) -> Station:
        """The first station of the trip."""
        return self.stations[0]

    @property
    def terminus(self) -> Station:
        """The last station of the trip."""
        return self.stations[-1]

    @property
    def direction_name(self) -> str:
        """Where the train is heading, e.g. ``"Örs vezér tere"``."""
        return self.terminus.name

    def station_named(self, name: str) -> Station:
        """Find a station by (case-insensitive, accent-insensitive) name."""
        wanted = slugify(name)
        for station in self.stations:
            if station.id == wanted:
                return station
        raise KeyError(f"Line {self.name} has no station called {name!r}.")

    def station_at(self, x: float) -> Station | None:
        """The station whose platform is alongside position ``x``, if any."""
        for station in self.stations:
            if station.contains(x):
                return station
        return None

    def next_station(self, x: float) -> Station | None:
        """The first station whose stop marker is at or ahead of ``x``."""
        for station in self.stations:
            if station.position >= x:
                return station
        return None

    # ------------------------------------------------- scenery, announcements
    def scenery_at(self, x: float) -> str:
        """What the surroundings look like at ``x``: ``"tunnel"``, ``"surface"`` ..."""
        for zone in self.scenery:
            if zone.start <= x < zone.end:
                return zone.kind
        return "tunnel"

    def announcement(self, kind: str, station: Station | None = None) -> str:
        """The text of a public announcement in the language of the line.

        ``kind`` is the name of an entry in the ``[announcements]`` table of
        the line file: ``"next"``, ``"arrived"``, ``"doors_closing"`` ...
        Returns ``""`` if the line has no such announcement.

        Inside the texts ``{station}`` and ``{direction}`` stand for the
        station and for the end of the line; ``{the_station}`` and
        ``{The_station}`` add the article where the language needs one.
        """
        template = self.announcements.get(kind, "")
        if not template:
            return ""
        language = self.announcements.get("language", "")
        words = _Placeholders(line=self.name)
        for key, name in (
            ("station", station.name if station is not None else ""),
            ("direction", self.direction_name),
        ):
            article = definite_article(name, language)
            with_article = f"{article} {name}".strip()
            words[key] = name
            words[f"the_{key}"] = with_article
            words[f"The_{key}"] = with_article[:1].upper() + with_article[1:]
        return template.format_map(words)

    # ----------------------------------------------------------- speed limits
    def speed_limit_kmh_at(self, x: float) -> float:
        """The speed limit at position ``x`` in km/h."""
        limit = self.speed_limit_kmh
        for zone in self.zones:
            if zone.start <= x < zone.end:
                limit = min(limit, zone.limit_kmh)
        return limit

    def speed_limit_at(self, x: float) -> float:
        """The speed limit at position ``x`` in m/s."""
        return kmh_to_ms(self.speed_limit_kmh_at(x))

    def limit_changes_ahead(self, x: float, distance: float) -> list[tuple[float, float]]:
        """Speed limit changes within ``distance`` metres ahead of ``x``.

        Returns ``(position, new_limit_kmh)`` pairs, nearest first.
        """
        edges = sorted({edge for zone in self.zones for edge in (zone.start, zone.end)})
        changes: list[tuple[float, float]] = []
        current = self.speed_limit_kmh_at(x)
        for edge in edges:
            if x < edge <= x + distance:
                limit = self.speed_limit_kmh_at(edge)
                if limit != current:
                    changes.append((edge, limit))
                    current = limit
        return changes

    def lowest_limit_ahead(self, x: float, stations: int = 1) -> float:
        """The lowest speed limit (km/h) between ``x`` and the ``stations``-th station ahead."""
        ahead = [station for station in self.stations if station.position > x]
        end = ahead[min(stations, len(ahead)) - 1].platform_end if ahead else self.length
        lowest = self.speed_limit_kmh
        for zone in self.zones:
            if zone.start < end and zone.end > x:
                lowest = min(lowest, zone.limit_kmh)
        return lowest

    # ---------------------------------------------------------------- signals
    def next_signal(self, x: float) -> Signal | None:
        """The first signal ahead of position ``x``."""
        for signal in self.signals:
            if signal.position > x:
                return signal
        return None

    def signals_between(self, start: float, end: float) -> list[Signal]:
        """All signals with ``start < position <= end``."""
        return [signal for signal in self.signals if start < signal.position <= end]

    def __repr__(self) -> str:
        return (
            f"<Line {self.name} ({self.city}): {self.origin.name} -> "
            f"{self.terminus.name}, {len(self.stations)} stations, {self.length:.0f} m>"
        )


def announcement_texts(line: Line, partial: bool = False) -> list[str]:
    """Every announcement that can be heard on ``line`` in this direction.

    A whole trip does not need every text for every station: "..., terminus"
    is only said at the last one.  With ``partial`` the texts for trips that
    end at another station (``--to``) are included as well.
    """
    texts: list[str] = []
    for kind, template in line.announcements.items():
        if kind == "language" or not isinstance(template, str):
            continue
        stations: list[Station | None]
        if "station}" not in template:
            stations = [None]
        elif kind in ("next_terminus", "terminus") and not partial:
            stations = [line.terminus]
        elif kind == "arrived":
            stations = list(line.stations[1:-1])  # the last station has a text of its own
        elif kind == "next":
            stations = list(line.stations[1:])
        else:
            stations = list(line.stations)
        for station in stations:
            sentence = line.announcement(kind, station)
            if sentence and sentence not in texts:
                texts.append(sentence)
    return texts


# --------------------------------------------------------------------------
# Building lines from data
# --------------------------------------------------------------------------


def train_spec_from_dict(train_id: str, data: dict) -> TrainSpec:
    """Create a :class:`TrainSpec` from a table of ``trains.toml``."""
    known = set(TrainSpec.__dataclass_fields__)
    unknown = set(data) - known
    if unknown:
        raise ValueError(f"Train {train_id!r}: unknown setting(s) {sorted(unknown)}")
    return TrainSpec(id=train_id, **data)


def build_line(
    data: dict,
    trains: dict[str, TrainSpec] | None = None,
    *,
    reverse: bool = False,
    start: str | int | None = None,
    end: str | int | None = None,
) -> Line:
    """Build a drivable :class:`Line` from the content of a line file.

    ``reverse``
        Drive the line in the opposite direction.
    ``start`` / ``end``
        Only drive a part of the line: station names or indexes *in the
        direction of travel*.
    """
    train = _resolve_train(data, trains or {})
    raw = [dict(entry) for entry in data["stations"]]
    if len(raw) < 2:
        raise ValueError("A line needs at least two stations.")

    # Distances between neighbours, in the direction of travel.
    gaps = [float(entry.get("distance", 0.0)) for entry in raw]
    if reverse:
        raw.reverse()
        gaps = [0.0] + list(reversed(gaps[1:]))

    first = _station_index(raw, start, default=0)
    last = _station_index(raw, end, default=len(raw) - 1)
    if last <= first:
        raise ValueError("The end station must come after the start station.")
    raw = raw[first : last + 1]
    gaps = [0.0] + gaps[first + 1 : last + 1]

    default_platform = float(data.get("platform_length", 0.0))
    needed = train.length + PLATFORM_SLACK
    default_dwell = float(data.get("dwell", 20.0))
    stations: list[Station] = []
    center = 0.0
    for index, (entry, gap) in enumerate(zip(raw, gaps, strict=True)):
        platform = max(float(entry.get("platform_length", default_platform)), needed)
        if index == 0:
            center = LEAD_IN + platform / 2.0
        else:
            center += gap
        stations.append(
            Station(
                name=entry["name"],
                index=index,
                center=center,
                platform_length=platform,
                dwell=float(entry.get("dwell", default_dwell)),
                min_dwell=float(entry.get("min_dwell", data.get("min_dwell", 10.0))),
                popularity=float(entry.get("popularity", 1.0)),
                is_terminus=index in (0, len(raw) - 1),
                style=dict(entry.get("style", {})),
                notes=entry.get("notes", ""),
            )
        )
    _check_spacing(stations)

    line = Line(
        id=data["id"],
        name=data["name"],
        stations=stations,
        train=train,
        city=data.get("city", ""),
        color=data.get("color", "#888888"),
        text_color=data.get("text_color", "#FFFFFF"),
        speed_limit_kmh=float(data.get("speed_limit", 70.0)),
        theme=data.get("theme", "generic"),
        start_time=data.get("start_time", "08:00"),
        meta={
            key: data[key]
            for key in ("long_name", "description", "country", "era", "sources", "demand")
            if key in data
        },
    )
    line.zones = _build_zones(data.get("restrictions", []), line, reverse)
    line.scenery = _build_scenery(data.get("scenery", []), line, reverse)
    line.signals = _build_signals(line, float(data.get("signal_spacing", 320.0)))
    line.style = dict(data.get("style", {}))
    line.announcements = dict(data.get("announcements", {}))
    line.sounds = dict(data.get("sounds", {}))
    return line


def _resolve_train(data: dict, trains: dict[str, TrainSpec]) -> TrainSpec:
    train = data.get("train")
    if isinstance(train, TrainSpec):
        return train
    if isinstance(train, dict):
        return train_spec_from_dict(
            train.get("id", "custom"), {k: v for k, v in train.items() if k != "id"}
        )
    if train in trains:
        return trains[train]
    raise KeyError(f"Line {data.get('id')!r} uses the unknown train {train!r}.")


def _station_index(raw: list[dict], which: str | int | None, default: int) -> int:
    if which is None:
        return default
    if isinstance(which, int):
        if not -len(raw) <= which < len(raw):
            raise IndexError(f"There is no station number {which}.")
        return which % len(raw)
    wanted = slugify(which)
    for index, entry in enumerate(raw):
        if slugify(entry["name"]) == wanted:
            return index
    raise KeyError(f"There is no station called {which!r}.")


def _check_spacing(stations: list[Station]) -> None:
    for before, after in zip(stations, stations[1:], strict=False):
        if after.platform_start - before.platform_end < 40.0:
            raise ValueError(
                f"{before.name} and {after.name} are too close together "
                f"({after.center - before.center:.0f} m between platform centres)."
            )


def _span(entry: dict, line: Line, reverse: bool) -> tuple[float, float] | None:
    """Where a ``[[restrictions]]`` or ``[[scenery]]`` entry is, in metres.

    Two forms are understood::

        { between = ["A", "B"], ... }            # all the way from A to B
        { at = "A", from = -150, to = 60, ... }  # metres around the middle of A

    ``from`` and ``to`` are measured in the direction the line file is
    written in; when the line is driven backwards they are mirrored.
    Returns ``None`` if a station is outside the part of the line being driven.
    """
    try:
        if "between" in entry:
            first, second = (line.station_named(name) for name in entry["between"])
            if first.index > second.index:
                first, second = second, first
            return first.platform_end, second.platform_start
        station = line.station_named(entry["at"])
    except KeyError:
        return None
    before = float(entry.get("from", -station.platform_length / 2))
    after = float(entry.get("to", station.platform_length / 2))
    if reverse:
        before, after = -after, -before
    return station.center + before, station.center + after


def _build_zones(restrictions: list[dict], line: Line, reverse: bool) -> list[SpeedZone]:
    """Turn the ``[[restrictions]]`` of a line file into speed zones."""
    zones: list[SpeedZone] = []
    for entry in restrictions:
        span = _span(entry, line, reverse)
        if span is not None:
            zones.append(SpeedZone(span[0], span[1], float(entry["limit"]), entry.get("note", "")))
    return zones


def _build_scenery(scenery: list[dict], line: Line, reverse: bool) -> list[SceneryZone]:
    """Turn the ``[[scenery]]`` of a line file into scenery zones."""
    zones: list[SceneryZone] = []
    for entry in scenery:
        span = _span(entry, line, reverse)
        if span is not None:
            zones.append(SceneryZone(span[0], span[1], entry.get("kind", "surface")))
    return sorted(zones, key=lambda zone: zone.start)


def _build_signals(line: Line, spacing: float) -> list[Signal]:
    """Place an exit signal after every platform and block signals in between."""
    signals: list[Signal] = []
    for station, following in zip(line.stations, line.stations[1:], strict=False):
        exit_position = station.platform_end + 5.0
        signals.append(Signal(exit_position, "exit", id=f"exit:{station.id}"))
        gap = following.platform_start - exit_position
        blocks = int(gap // spacing)
        for number in range(1, blocks + 1):
            position = exit_position + gap * number / (blocks + 1)
            signals.append(Signal(position, "block", id=f"block:{station.id}:{number}"))
    return signals


# --------------------------------------------------------------------------
# Loading the line files that ship with the game
# --------------------------------------------------------------------------


def data_directory() -> Path:
    """The folder with the game's data files."""
    return Path(str(resources.files("metrosim") / "data"))


def load_trains(path: Path | None = None) -> dict[str, TrainSpec]:
    """Load every train type from ``trains.toml``."""
    path = path or data_directory() / "trains.toml"
    with open(path, "rb") as handle:
        tables = tomllib.load(handle)
    return {train_id: train_spec_from_dict(train_id, table) for train_id, table in tables.items()}


def line_files(extra_directories: list[Path] | None = None) -> dict[str, Path]:
    """Find all line files.  Returns ``{line_id: path}``."""
    found: dict[str, Path] = {}
    directories = [data_directory() / "lines", *(extra_directories or [])]
    for directory in directories:
        if directory.is_dir():
            for path in sorted(directory.glob("*.toml")):
                found[path.stem] = path
    return found


def read_line_file(path: Path) -> dict:
    """Read a line file and return its raw content."""
    with open(path, "rb") as handle:
        data = tomllib.load(handle)
    data.setdefault("id", path.stem)
    return data


def load_line(
    line_id: str,
    *,
    reverse: bool = False,
    start: str | int | None = None,
    end: str | int | None = None,
    extra_directories: list[Path] | None = None,
) -> Line:
    """Load one of the lines that ship with the game (or a custom one)."""
    files = line_files(extra_directories)
    if line_id not in files:
        raise KeyError(f"Unknown line {line_id!r}. Available: {', '.join(sorted(files))}")
    data = read_line_file(files[line_id])
    return build_line(data, load_trains(), reverse=reverse, start=start, end=end)


def with_train(line: Line, **changes: Any) -> Line:
    """Return a copy of ``line`` whose train has some settings changed (for tests)."""
    line.train = replace(line.train, **changes)
    return line
