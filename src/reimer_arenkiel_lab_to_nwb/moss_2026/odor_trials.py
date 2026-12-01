"""Build odor presentations from the single valve openings of the olfactometer, and annotate them with HED."""

import re

ODORANT_NAME_CORRECTIONS = {"2-methypyrazine": "2-methylpyrazine"}

# The odorant of the channel without odorant, and the odorant written for a channel without configuration (in the
# lab's pipeline, a channel that odor.OdorConfig does not list for the recording).
EMPTY_CHANNEL_ODORANT = "empty"
UNLISTED_ODORANT = "unconfigured channel"

# In the random-order protocol the channel recorded as "Empty" holds mineral oil, the solvent of the odorants, presented
# like them as the control ("11 different odors and mineral oil" in the Methods of Moss et al. 2026).
MINERAL_OIL_ODORANT = "mineral oil"

# The protocols of the dataset, the keys of SessionDescriptions in the metadata file.
PROTOCOLS = ("block", "random")

# In the block protocol, channel 1 is the empty channel: one channel is open at a time, and channel 1 carries the air
# stream whenever no odor channel is open (in the valve pattern file of sub-134 ses-22, 9,400 openings and 95% of the
# session). The recordings of sub-134 ses-22 and sub-141 ses-1 do not configure it.
BLOCK_EMPTY_CHANNEL = 1

# The version of the HED standard schema (https://www.hedtags.org) of the annotations.
HED_SCHEMA_VERSION = "8.5.0"


def get_odorant(odorant: str | None, channel: int | None, protocol: str) -> str:
    """The odorant written for a valve opening.

    The configured name, normalized, except "Empty" in the random-order protocol, which is mineral oil. An unconfigured
    channel is the empty channel for channel 1 of the block protocol, and "unconfigured channel" otherwise.
    """
    if protocol not in PROTOCOLS:
        raise ValueError(f"Unknown protocol {protocol!r}; expected one of {PROTOCOLS}.")
    if odorant is not None:
        name = normalize_odorant_name(odorant)
        return MINERAL_OIL_ODORANT if protocol == "random" and name == EMPTY_CHANNEL_ODORANT else name
    if protocol == "block" and channel == BLOCK_EMPTY_CHANNEL:
        return EMPTY_CHANNEL_ODORANT
    return UNLISTED_ODORANT


def get_hed_annotation(odorant: str) -> str:
    """The HED annotation of a presentation of an odorant, as written by `get_odorant`.

    Every presentation is a sensory event of the olfactory modality, labelled with the odorant. A HED label takes
    letters, digits, hyphens and underscores, so every other run of characters becomes one hyphen ("methyl salicylate"
    becomes "methyl-salicylate", "1,4-cineole" becomes "1-4-cineole"). The presentations of an odorant, mineral oil
    included, are also an experimental stimulus. The empty channel, which carries the air stream between odor
    presentations in the block protocol, is not, and neither is a channel without configuration.
    """
    label = re.sub(r"[^A-Za-z0-9_-]+", "-", odorant).strip("-")
    if odorant in (EMPTY_CHANNEL_ODORANT, UNLISTED_ODORANT):
        return f"Sensory-event, Olfactory-presentation, Label/{label}"
    return f"Sensory-event, Experimental-stimulus, Olfactory-presentation, Label/{label}"


def normalize_odorant_name(name: str) -> str:
    """Return the odorant name in lower case, with the known misspelling corrected."""
    name = name.strip().lower()
    return ODORANT_NAME_CORRECTIONS.get(name, name)


def group_valve_openings(valve_openings: list[dict], max_gap: float = 0.1) -> list[dict]:
    """Merge consecutive openings of the same olfactometer channel into odor presentations.

    odor.OdorTrials stores one row per opening of a channel, about 1 s long, so a presentation of several seconds is
    several rows separated by a few milliseconds. An opening joins the current presentation of its channel when it
    starts at most `max_gap` seconds after that presentation stops.

    Parameters
    ----------
    valve_openings : list of dict
        One dict per opening, with at least `start_time`, `stop_time` and `channel`. The other fields are those of the
        channel, which are the same for every opening of it, and are copied from the first opening.
    max_gap : float, default: 0.1
        The longest gap, in seconds, between two openings of one presentation.

    Returns
    -------
    list of dict
        One dict per presentation, sorted by start time, with the fields of its first opening, the `stop_time` of its
        last opening and the number of openings in `num_valve_openings`.
    """
    presentations = []
    current_presentation_by_channel = {}
    for opening in sorted(valve_openings, key=lambda opening: opening["start_time"]):
        presentation = current_presentation_by_channel.get(opening["channel"])
        if presentation is not None and opening["start_time"] - presentation["stop_time"] <= max_gap:
            presentation["stop_time"] = max(presentation["stop_time"], opening["stop_time"])
            presentation["num_valve_openings"] += 1
        else:
            presentation = dict(opening, num_valve_openings=1)
            presentations.append(presentation)
            current_presentation_by_channel[opening["channel"]] = presentation
    return presentations
