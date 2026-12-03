"""The data of a session that the lab's pipeline computed, in plain Python and NumPy objects.

A reader fills a `SessionData` from a source (``datajoint_reader.read_session`` reads the lab's DataJoint database),
and ``write_session`` turns it, with the raw files of the scan, into an NWB file. Every time is on the odor clock.
"""

import datetime
from dataclasses import dataclass

import numpy as np


@dataclass
class FieldData:
    """The segmentation of one field of view and channel."""

    field: int
    channel: int
    pixel_masks: list[list[tuple[int, int, float]]]
    """One mask per ROI, in ROI order: (x, y, weight) per pixel, x the column and y the row of the field."""
    traces: np.ndarray
    """Fluorescence, (frames, ROIs), as the lab's pipeline extracted it."""
    average_image: np.ndarray
    """(columns, rows), the axis order of the raw imaging."""
    correlation_image: np.ndarray
    """(columns, rows), the axis order of the raw imaging."""
    motion_shifts: np.ndarray | None = None
    """The rigid motion correction shift of each frame, (frames, 2), in pixels: x along the columns, y along the rows."""
    num_motion_outlier_frames: int = 0
    """The number of frames whose shift was an outlier and is already corrected in `motion_shifts`."""


@dataclass
class TreadmillData:
    """The wheel position and velocity."""

    position: np.ndarray
    velocity: np.ndarray
    timestamps: np.ndarray
    position_description: str
    velocity_description: str


@dataclass
class RespirationData:
    """A respiration trace of the lab's pipeline."""

    trace: np.ndarray
    timestamps: np.ndarray
    description: str


@dataclass
class SessionData:
    """Everything of a session that does not come from its raw files."""

    animal_id: int
    session: int
    scan_idx: int
    odor_session: int
    frame_times: np.ndarray
    """The time of each imaging frame."""
    sex: str
    date_of_birth: datetime.date | None
    valve_openings: list[dict]
    """One dict per opening of an olfactometer channel: start_time, stop_time, channel, odorant, concentration and
    solution_date."""
    fields: list[FieldData]
    treadmill: TreadmillData | None = None
    respiration: RespirationData | None = None
    source_notes: str = ""
    """Notes on where the data were read from, written to the notes of the file when not empty."""

    @property
    def scan_name(self) -> str:
        """The stem of the raw files of the scan, for example ``134_22_00002``."""
        return f"{self.animal_id}_{self.session}_{self.scan_idx:05d}"

    @property
    def odor_recording_name(self) -> str:
        """The stem of the odor rig files, for example ``m134_32``."""
        return f"m{self.animal_id}_{self.odor_session}"

    @property
    def session_name(self) -> str:
        """The key of the session in the metadata file, ``<animal_id>_<session>``."""
        return f"{self.animal_id}_{self.session}"
