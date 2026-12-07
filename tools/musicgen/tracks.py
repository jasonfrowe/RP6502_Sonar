"""Registry of RP6502 Sonar's music tracks and their musical moods.

Each `resource` matches both the ROM asset name ("ROM:<resource>.vgm") and the
output filenames (`music/<resource>.vgm`, `music/fur/<resource>.fur`).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class MoodPreset:
    """Musical parameters for a track's mood. Semitone 0 = C."""

    key_root: int
    scale: str
    bpm: float
    intensity: float
    target_seconds: float = 95.0
    lead_octave: int = 5
    arp_octave: int = 4
    bass_octave: int = 2
    use_drums: bool = True
    meter: str = "4/4"
    form: str = "song"


@dataclass
class TrackSpec:
    resource: str
    description: str
    aliases: list
    mood: MoodPreset
    default_style: int
    default_seed: int
    skip_intro: bool = False
    default_prog: tuple | None = None
    default_patch: dict | None = None
    default_vol: dict | None = None


TRACKS: list[TrackSpec] = [
    TrackSpec(
        resource="Title",
        description="Title / attract screen — brooding deep-sea orchestral sonar theme",
        aliases=["title"],
        # Style 9 (silvergun): dramatic minor orchestral brass/strings/choir/harp/timpani
        # in C minor at 104 BPM — completely distinct from Cosmic Arc II's synthwave.
        mood=MoodPreset(
            key_root=0, scale="minor", bpm=104, intensity=0.52,
            target_seconds=155.0, lead_octave=5, arp_octave=4, bass_octave=2,
            use_drums=True, meter="4/4", form="song",
        ),
        default_style=9,   # silvergun
        default_seed=4270,
        skip_intro=True,
        default_prog=(3, 7),  # Andalusian minor (i bVII bVI V) & Neapolitan (i bVI bII V)
        # French Horn lead (3C), Orchestral Harp ostinato (2E), Contrabass (2B), Choir Aahs pad (34)
        default_patch={"lead": 0x3C, "arp": 0x2E, "bass": 0x2B, "pad": 0x34},
        default_vol={"pad": -2, "hat": -4},
    ),
    TrackSpec(
        resource="Dive",
        description="Underwater cave exploration — hypnotic minimal pulse (layers open with depth)",
        aliases=["dive"],
        # Style 6 (techno): deadmau5-leaning minimal progressive pulse in A minor.
        # skip_intro=True ensures all 7 channels play from bar 0 so depth-based
        # OPL2 voice masking controls which layers are audible.
        mood=MoodPreset(
            key_root=9, scale="minor", bpm=100, intensity=0.45,
            target_seconds=150.0, lead_octave=5, arp_octave=4, bass_octave=2,
            use_drums=True, meter="4/4", form="song",
        ),
        default_style=6,   # techno
        default_seed=2060,
        skip_intro=True,
        default_vol={"pad": -2, "hat": -3},
    ),
    TrackSpec(
        resource="Hunt",
        description="Hunter pursuit — urgent breakbeat DnB (layers open as hunter closes in)",
        aliases=["hunt"],
        # Style 8 (dnb): restless E-minor drum-and-bass at 150 BPM.
        # skip_intro=True ensures all 7 channels play from bar 0 for proximity masking.
        mood=MoodPreset(
            key_root=4, scale="minor", bpm=150, intensity=0.85,
            target_seconds=120.0, lead_octave=5, arp_octave=4, bass_octave=2,
            use_drums=True, meter="4/4", form="song",
        ),
        default_style=8,   # dnb
        default_seed=6660,
        skip_intro=True,
        default_vol={"hat": -2},
    ),
]

_ALIAS_INDEX = {}
for _t in TRACKS:
    _ALIAS_INDEX[_t.resource] = _t
    for _a in _t.aliases:
        _ALIAS_INDEX[_a] = _t


def resolve(name: str) -> TrackSpec:
    key = name.strip().lower()
    for candidate_key, spec in _ALIAS_INDEX.items():
        if candidate_key.lower() == key:
            return spec
    raise KeyError(f"unknown track '{name}'. Known: {sorted(set(_ALIAS_INDEX.keys()))}")
