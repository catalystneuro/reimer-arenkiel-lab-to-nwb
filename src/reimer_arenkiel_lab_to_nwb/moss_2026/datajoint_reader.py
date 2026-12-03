"""Read a session from the lab's DataJoint pipeline into a `SessionData`.

The connection to the database is made on first use, so this module can be imported without access to it. Set the
connection with the environment variables DJ_HOST, DJ_USER and DJ_PASS, or a dj_local_conf.json (see the DataJoint
documentation). The lab's pipeline uses the DataJoint 0.x API.
"""

import warnings
from functools import cache
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from .interfaces.clocks import fit_clock_mapping
from .session_data import FieldData, RespirationData, SessionData, TreadmillData

SEGMENTED_CHANNEL = 1


@cache
def get_schemas() -> SimpleNamespace:
    """Connect to the DataJoint database and return the schemas the conversion reads."""
    import datajoint as dj

    return SimpleNamespace(
        odor=dj.create_virtual_module("odor", "pipeline_odor"),
        stimulus=dj.create_virtual_module("stimulus", "pipeline_stimulus"),
        treadmill=dj.create_virtual_module("treadmill", "pipeline_treadmill"),
        mice=dj.create_virtual_module("mice", "common_mice"),
        meso=dj.create_virtual_module("meso", "pipeline_meso"),
    )


def get_session_keys() -> list[dict]:
    """One key per session: the rows of odor.MesoMatch, which pair an odor recording with a mesoscope scan.

    Each key holds the odor recording (animal_id, odor_session, recording_idx) and the scan (session, scan_idx).
    """
    return get_schemas().odor.MesoMatch.proj("session", "scan_idx").fetch(as_dict=True)


def get_scan_key(key: dict) -> dict:
    """The scan (animal_id, session, scan_idx) that odor.MesoMatch pairs with the odor recording of a key.

    The meso tables are keyed by scan. Restricted by an odor recording alone, they would match every scan of the
    animal.
    """
    session, scan_idx = (get_schemas().odor.MesoMatch & key).fetch1("session", "scan_idx")
    return dict(animal_id=int(key["animal_id"]), session=int(session), scan_idx=int(scan_idx))


def get_scan_folder(key: dict) -> Path:
    """The folder of the raw files of a scan on this computer, from the lab's `pipeline` package.

    ``experiment.Scan.local_filenames_as_wildcard`` maps the path stored in the database to the mount of the data on
    the computer running the conversion, as the lab's own tools do.
    """
    from pipeline import experiment

    return Path((experiment.Scan & get_scan_key(key)).local_filenames_as_wildcard).parent


def get_column_comment(table, attribute: str) -> str:
    """The comment of a column in its table definition, where the lab records what the column holds."""
    return table.heading.attributes[attribute].comment


def get_pixel_mask(pixels: np.ndarray, weights: np.ndarray, image_shape: tuple[int, int]) -> list[tuple]:
    """Convert column-major pixel indices over a (rows, columns) image to (x=column, y=row, weight) entries."""
    rows, columns = np.unravel_index(np.ravel(pixels).astype("int64"), image_shape, order="F")
    return list(zip(columns.tolist(), rows.tolist(), np.ravel(weights).tolist()))


def get_valve_openings(rows: list[dict]) -> list[dict]:
    """The valve openings from the rows of odor.OdorTrials left-joined with odor.OdorConfig.

    A channel that odor.OdorConfig does not list for the recording keeps its openings, with the odorant, concentration
    and solution date set to None, and a warning names it. An inner join would drop them silently. The first published
    version, made with one, has no channel-1 openings in sub-134 ses-22 and sub-141 ses-1.
    """
    unlisted_channels = sorted({int(row["channel"]) for row in rows if row["odorant"] is None})
    if unlisted_channels:
        warnings.warn(f"odor.OdorConfig does not list channels {unlisted_channels}; their openings have no odorant.")
    return [
        dict(
            start_time=float(row["trial_start_time"]),
            stop_time=float(row["trial_end_time"]),
            channel=int(row["channel"]),
            odorant=row["odorant"],
            concentration=row["concentration"],
            solution_date=row["solution_date"],
        )
        for row in rows
    ]


def read_session(key: dict) -> SessionData:
    """Read every table of a session, with times on the odor clock.

    Parameters
    ----------
    key : dict
        A key of odor.MesoMatch, from ``get_session_keys``.
    """
    schemas = get_schemas()
    odor, meso = schemas.odor, schemas.meso
    restriction = odor.MesoMatch & key
    odor_session = restriction.fetch1("odor_session")
    scan_key = get_scan_key(key)
    frame_times = (odor.OdorSync & restriction).fetch1("frame_times")
    subject = (schemas.mice.Mice & key).fetch1()

    valve_rows = (odor.OdorTrials & key).join(odor.OdorConfig, left=True).fetch(as_dict=True)

    ophys_keys = [
        ophys_key
        for ophys_key in (meso.Segmentation & scan_key).fetch("KEY")
        if ophys_key["channel"] == SEGMENTED_CHANNEL
    ]
    fields = [read_field(ophys_key) for ophys_key in ophys_keys]

    return SessionData(
        animal_id=int(key["animal_id"]),
        session=scan_key["session"],
        scan_idx=scan_key["scan_idx"],
        odor_session=int(odor_session),
        frame_times=np.asarray(frame_times, dtype="float64"),
        sex=subject["sex"] if subject["sex"] in ("M", "F") else "U",
        date_of_birth=subject["dob"],
        valve_openings=get_valve_openings(valve_rows),
        fields=fields,
        treadmill=read_treadmill(restriction, odor_frame_times=frame_times),
        respiration=read_respiration(key),
    )


def read_field(ophys_key: dict) -> FieldData:
    """The masks, traces, summary images and motion correction shifts of one field and channel of meso.Segmentation."""
    meso = get_schemas().meso
    average_image = (meso.SummaryImages.Average & ophys_key).fetch1("average_image")
    correlation_image = (meso.SummaryImages.Correlation & ophys_key).fetch1("correlation_image")
    masks = (meso.Segmentation.Mask & ophys_key).fetch(as_dict=True, order_by="mask_id")
    traces = (meso.Fluorescence.Trace & ophys_key).fetch("trace", order_by="mask_id")
    # The motion correction of a field is computed once, on the correction channel, for every channel of the field.
    motion_key = {name: ophys_key[name] for name in ("animal_id", "session", "scan_idx", "pipe_version", "field")}
    x_shifts, y_shifts, outlier_frames = (meso.MotionCorrection & motion_key).fetch1(
        "x_shifts", "y_shifts", "outlier_frames"
    )
    return FieldData(
        field=int(ophys_key["field"]),
        channel=int(ophys_key["channel"]),
        pixel_masks=[
            get_pixel_mask(pixels=mask["pixels"], weights=mask["weights"], image_shape=average_image.shape)
            for mask in masks
        ],
        traces=np.vstack(traces).T,
        average_image=average_image.T,
        correlation_image=correlation_image.T,
        motion_shifts=np.column_stack([np.ravel(x_shifts), np.ravel(y_shifts)]).astype("float64"),
        num_motion_outlier_frames=int(np.count_nonzero(outlier_frames)),
    )


def read_treadmill(restriction, odor_frame_times: np.ndarray) -> TreadmillData | None:
    """The wheel of treadmill.Treadmill, moved from the behavior clock to the odor clock.

    One line fitted to the frame times of stimulus.BehaviorSync against those of odor.OdorSync maps the times, as for
    the behavior rig streams (``fit_clock_mapping``), so the samples before the first and after the last frame follow
    the same line. The table stores no time for the first samples of a recording (31 to 76 in the dataset), whose
    position is 0 and velocity NaN; they are left out.
    """
    schemas = get_schemas()
    treadmill_table = schemas.treadmill.Treadmill
    if not (treadmill_table & restriction):
        return None
    behavior_frame_times = (schemas.stimulus.BehaviorSync & restriction).fetch1("frame_times")
    times, velocity, position = (treadmill_table & restriction).fetch1(
        "treadmill_time", "treadmill_vel", "treadmill_raw"
    )
    times = np.ravel(times).astype("float64")
    has_time = ~np.isnan(times)
    slope, intercept = fit_clock_mapping(behavior_frame_times, odor_frame_times)
    return TreadmillData(
        position=np.ravel(position)[has_time],
        velocity=np.ravel(velocity)[has_time],
        timestamps=slope * times[has_time] + intercept,
        position_description=(
            "Running wheel position in encoder counts, from the start of the recording "
            f"({get_column_comment(treadmill_table, 'treadmill_raw')})."
        ),
        velocity_description=(
            f"Running wheel velocity ({get_column_comment(treadmill_table, 'treadmill_vel')})."
        ),
    )


def read_respiration(key: dict) -> RespirationData | None:
    """The respiration trace of odor.Respiration, which exists for few sessions."""
    respiration_table = get_schemas().odor.Respiration
    if not (respiration_table & key):
        return None
    trace, times = (respiration_table & key).fetch1("trace", "times")
    return RespirationData(
        trace=np.asarray(trace),
        timestamps=np.asarray(times, dtype="float64"),
        description=(
            f"Respiration trace ({get_column_comment(respiration_table, 'trace')})."
        ),
    )
