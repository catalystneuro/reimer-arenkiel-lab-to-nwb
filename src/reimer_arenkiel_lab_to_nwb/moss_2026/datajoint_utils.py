"""Read the session data from the Reimer lab DataJoint pipeline and add it to an NWBFile.

The connection to the database is made on first use, so this module can be imported without access to it.
"""

import datetime
from functools import cache
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import numpy as np
from neuroconv.tools.nwb_helpers import get_module
from pynwb import NWBFile, TimeSeries
from pynwb.base import Images
from pynwb.epoch import TimeIntervals
from pynwb.file import Subject
from pynwb.image import GrayscaleImage
from pynwb.ophys import Fluorescence, ImageSegmentation, ImagingPlane, PlaneSegmentation, RoiResponseSeries
from scipy.interpolate import interp1d

from .odor_trials import group_valve_openings, normalize_odorant_name

TIME_ZONE = ZoneInfo("America/Chicago")


@cache
def get_schemas() -> SimpleNamespace:
    """Connect to the DataJoint database and return the schemas used by the conversion."""
    import datajoint as dj

    dj.conn().set_query_cache()
    return SimpleNamespace(
        odor=dj.create_virtual_module("odor", "pipeline_odor"),
        stimulus=dj.create_virtual_module("stimulus", "pipeline_stimulus"),
        treadmill=dj.create_virtual_module("treadmill", "pipeline_treadmill"),
        mice=dj.create_virtual_module("mice", "common_mice"),
        meso=dj.create_virtual_module("meso", "pipeline_meso"),
    )


def get_session_keys() -> list[dict]:
    """One key per session: the rows of odor.MesoMatch, which pair an odor recording with a mesoscope scan."""
    return get_schemas().odor.MesoMatch().fetch("KEY")


def get_ophys_keys(key: dict) -> list[dict]:
    """The segmentation keys of the session, one per field and channel."""
    return (get_schemas().meso.Segmentation() & key).fetch("KEY")


def get_frame_times(key: dict) -> np.ndarray:
    """The times of the imaging frames on the odor clock, from odor.OdorSync."""
    odor = get_schemas().odor
    return (odor.OdorSync & (odor.MesoMatch & key)).fetch1("frame_times")


def get_column_comment(table, attribute: str) -> str:
    """The comment of a column in its table definition, where the lab records what the column holds."""
    return table.heading.attributes[attribute].comment


def add_subject(nwbfile: NWBFile, key: dict, subject_metadata: dict | None = None) -> None:
    """Add the subject from common_mice.Mice, with fields the database does not hold from the metadata file."""
    subject_info = (get_schemas().mice.Mice & key).fetch1()
    date_of_birth = datetime.datetime.combine(subject_info["dob"], datetime.time()).replace(tzinfo=TIME_ZONE)
    nwbfile.subject = Subject(
        subject_id=str(subject_info["animal_id"]),
        date_of_birth=date_of_birth,
        sex=subject_info["sex"] if subject_info["sex"] in ("M", "F") else "U",
        species="Mus musculus",
        **(subject_metadata or {}),
    )


def add_treadmill(nwbfile: NWBFile, key: dict) -> None:
    """Add the treadmill signals, moved from the behavior clock to the odor clock.

    The frame times on both clocks give the mapping, interpolated linearly and extrapolated at both ends.
    """
    schemas = get_schemas()
    restriction = schemas.odor.MesoMatch & key
    odor_frame_times = (schemas.odor.OdorSync & restriction).fetch1("frame_times")
    behavior_frame_times = (schemas.stimulus.BehaviorSync & restriction).fetch1("frame_times")
    treadmill_table = schemas.treadmill.Treadmill
    behavior_treadmill_times, treadmill_velocity, treadmill_raw = (treadmill_table & restriction).fetch1(
        "treadmill_time", "treadmill_vel", "treadmill_raw"
    )
    behavior_to_odor_clock = interp1d(
        behavior_frame_times,
        odor_frame_times[: len(behavior_frame_times)],
        kind="linear",
        fill_value="extrapolate",
    )
    treadmill_times = behavior_to_odor_clock(behavior_treadmill_times)

    # The units are set once they are read from the table definition (see get_column_comment).
    treadmill_position = TimeSeries(
        name="treadmill_position",
        description=(
            "Raw treadmill signal, column treadmill_raw of treadmill.Treadmill "
            f"({get_column_comment(treadmill_table, 'treadmill_raw')})."
        ),
        data=treadmill_raw,
        timestamps=treadmill_times,
        unit="n.a.",
    )
    nwbfile.add_acquisition(treadmill_position)

    behavior_module = nwbfile.create_processing_module(name="behavior", description="Processed behavioral data.")
    behavior_module.add(
        TimeSeries(
            name="treadmill_velocity",
            description=(
                "Treadmill velocity, column treadmill_vel of treadmill.Treadmill "
                f"({get_column_comment(treadmill_table, 'treadmill_vel')})."
            ),
            data=treadmill_velocity,
            timestamps=treadmill_position,
            unit="n.a.",
        )
    )


def add_respiration(nwbfile: NWBFile, key: dict) -> None:
    """Add the respiration trace of odor.Respiration, which exists for few sessions."""
    respiration_table = get_schemas().odor.Respiration & key
    if not respiration_table:
        return
    trace, times = respiration_table.fetch1("trace", "times")
    nwbfile.add_acquisition(
        TimeSeries(
            name="respiration",
            description=(
                "Respiration trace, column trace of odor.Respiration "
                f"({get_column_comment(get_schemas().odor.Respiration, 'trace')})."
            ),
            data=trace,
            timestamps=times,
            unit="n.a.",
        )
    )


def add_odor_trials(nwbfile: NWBFile, key: dict) -> None:
    """Add the odor presentations as trials and the single valve openings they are made of as a separate table."""
    odor = get_schemas().odor
    valve_openings = [
        dict(
            start_time=float(row["trial_start_time"]),
            stop_time=float(row["trial_end_time"]),
            channel=int(row["channel"]),
            odorant=normalize_odorant_name(row["odorant"]),
            concentration=float(row["concentration"]),
            solution_date=str(row["solution_date"]),
        )
        for row in ((odor.OdorTrials & key) * odor.OdorConfig).fetch(as_dict=True)
    ]
    valve_openings.sort(key=lambda opening: opening["start_time"])

    column_descriptions = dict(
        channel="The olfactometer channel that delivered the odorant.",
        odorant=(
            "The odorant of the channel in odor.OdorConfig, in lower case, with '2-methypyrazine' corrected to "
            "'2-methylpyrazine'. 'empty' is stored as the source lists it."
        ),
        concentration=(
            "The concentration of the odorant in odor.OdorConfig, which stores it with two decimals and does not "
            "record its unit."
        ),
        solution_date="The date the odorant solution was made.",
    )

    valve_table = TimeIntervals(
        name="odor_valve_openings",
        description=(
            "One row per entry of odor.OdorTrials: a single opening of one olfactometer channel, about 1 s long. "
            "Consecutive openings of the same channel make up one odor presentation in the trials table."
        ),
    )
    for name, description in column_descriptions.items():
        valve_table.add_column(name=name, description=description)
    for opening in valve_openings:
        valve_table.add_row(**opening)
    nwbfile.add_time_intervals(valve_table)

    nwbfile.trials = TimeIntervals(
        name="trials",
        description=(
            "One row per odor presentation: consecutive openings of the same olfactometer channel in "
            "odor_valve_openings, each starting within 0.1 s of the end of the previous one, merged into one "
            "interval. More than one channel can be open at the same time."
        ),
    )
    for name, description in column_descriptions.items():
        nwbfile.add_trial_column(name=name, description=description)
    nwbfile.add_trial_column(
        name="num_valve_openings", description="The number of rows of odor_valve_openings in this presentation."
    )
    for presentation in group_valve_openings(valve_openings):
        nwbfile.add_trial(**presentation)


def add_summary_images(nwbfile: NWBFile, ophys_keys: list[dict]) -> None:
    """Add the average and correlation images of meso.SummaryImages.

    The images are stored as (columns, rows), the axis order of the TwoPhotonSeries.
    """
    meso = get_schemas().meso
    ophys_module = get_module(nwbfile, name="ophys", description="Processed optical physiology data.")
    for image_type, table in (("average", meso.SummaryImages.Average), ("correlation", meso.SummaryImages.Correlation)):
        images = [
            GrayscaleImage(
                name=f"{image_type}_image_FOV{key['field']}_channel{key['channel']}",
                description=f"{image_type.capitalize()} image of FOV{key['field']}, channel {key['channel']}.",
                data=(table & key).fetch1(f"{image_type}_image").T.astype("float32"),
            )
            for key in ophys_keys
        ]
        ophys_module.add(
            Images(
                name=f"{image_type}_images",
                images=images,
                description=f"{image_type.capitalize()} images from meso.SummaryImages.{image_type.capitalize()}.",
            )
        )


def add_plane_segmentation(nwbfile: NWBFile, imaging_plane: ImagingPlane, ophys_key: dict) -> PlaneSegmentation:
    """Add the ROI masks of meso.Segmentation.Mask.

    The pixel indices of the masks are column-major (Fortran order) over the (rows, columns) average image. They are
    stored with x as the column and y as the row, the axis order of the TwoPhotonSeries and the summary images.
    """
    meso = get_schemas().meso
    field, channel = ophys_key["field"], ophys_key["channel"]
    image_shape = (meso.SummaryImages.Average & ophys_key).fetch1("average_image").shape

    ophys_module = get_module(nwbfile, name="ophys", description="Processed optical physiology data.")
    if "image_segmentation" not in ophys_module.data_interfaces:
        ophys_module.add(ImageSegmentation(name="image_segmentation"))
    plane_segmentation = ophys_module["image_segmentation"].create_plane_segmentation(
        name=f"plane_segmentation_FOV{field}_channel{channel}",
        description=f"ROIs of FOV{field}, channel {channel}, from meso.Segmentation.Mask.",
        imaging_plane=imaging_plane,
    )
    for mask_row in (meso.Segmentation.Mask & ophys_key).fetch(as_dict=True, order_by="mask_id"):
        pixel_mask = get_pixel_mask(pixels=mask_row["pixels"], weights=mask_row["weights"], image_shape=image_shape)
        plane_segmentation.add_roi(pixel_mask=pixel_mask)
    return plane_segmentation


def get_pixel_mask(pixels: np.ndarray, weights: np.ndarray, image_shape: tuple[int, int]) -> list[tuple]:
    """Convert column-major pixel indices over a (rows, columns) image to (x=column, y=row, weight) entries."""
    rows, columns = np.unravel_index(np.ravel(pixels).astype("int64"), image_shape, order="F")
    return list(zip(columns.tolist(), rows.tolist(), np.ravel(weights).tolist()))


def add_fluorescence(
    nwbfile: NWBFile, plane_segmentation: PlaneSegmentation, ophys_key: dict, frame_times: np.ndarray
) -> None:
    """Add the fluorescence traces of meso.Fluorescence.Trace.

    When the TwoPhotonSeries of the field holds every frame, the traces link to its timestamps.
    """
    meso = get_schemas().meso
    field, channel = ophys_key["field"], ophys_key["channel"]
    traces = np.vstack((meso.Fluorescence.Trace & ophys_key).fetch("trace", order_by="mask_id")).T

    photon_series = nwbfile.acquisition[f"two_photon_series_FOV{field}_channel{channel}"]
    if photon_series.timestamps is not None and len(photon_series.timestamps) == len(traces):
        timestamps = photon_series
    else:
        timestamps = frame_times[: len(traces)]

    ophys_module = get_module(nwbfile, name="ophys", description="Processed optical physiology data.")
    if "fluorescence" not in ophys_module.data_interfaces:
        ophys_module.add(Fluorescence(name="fluorescence"))
    ophys_module["fluorescence"].add_roi_response_series(
        RoiResponseSeries(
            name=f"fluorescence_FOV{field}_channel{channel}",
            description=(
                f"Fluorescence traces of the ROIs of FOV{field}, channel {channel}, as stored in "
                "meso.Fluorescence.Trace. They are not converted to dF/F, filtered or normalized."
            ),
            data=traces.astype("float32"),
            unit="n.a.",
            timestamps=timestamps,
            rois=plane_segmentation.create_roi_table_region(region=slice(None), description="All ROIs."),
        )
    )
