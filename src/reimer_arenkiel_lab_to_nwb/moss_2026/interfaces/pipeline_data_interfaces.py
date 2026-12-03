"""Interfaces for the data the lab's pipeline computed: segmentation, odor trials, wheel and respiration.

They take the plain data of a `SessionData` (see ``session_data.py``), so the same code writes the data whatever
source a reader took them from.
"""

import numpy as np
from ndx_hed import HedLabMetaData, HedTags
from neuroconv import BaseDataInterface
from neuroconv.tools.nwb_helpers import get_module
from pynwb import NWBFile, TimeSeries
from pynwb.base import Images
from pynwb.epoch import TimeIntervals
from pynwb.image import GrayscaleImage
from pynwb.ophys import DfOverF, Fluorescence, ImageSegmentation, RoiResponseSeries

from ..odor_trials import (
    HED_SCHEMA_VERSION,
    PROTOCOLS,
    UNLISTED_ODORANT,
    get_hed_annotation,
    get_odorant,
    group_valve_openings,
)
from ..session_data import FieldData, RespirationData, TreadmillData

VALVE_COLUMN_DESCRIPTIONS = dict(
    channel="The olfactometer channel that delivered the odorant.",
    odorant=(
        "The odorant of the channel, as configured for the recording, in lower case. 'empty' is the channel without "
        "odorant; in the block protocol it "
        "is channel 1, which carries the air stream whenever "
        "no odor channel is open. 'mineral oil' is the solvent of the odorants, recorded as 'Empty', which the "
        f"random-order protocol presents like them as the control. '{UNLISTED_ODORANT}' marks another channel that has "
        "no odorant configured for the recording."
    ),
    concentration=(
        "The concentration of the odorant as a dilution fraction, so 0.1 is a 1:10 dilution, recorded with two "
        "decimals, so 0.0 can stand for a value below 0.005. The Methods of Moss et al. (2026) give the odors of the "
        "block protocol as 10% "
        "by volume in mineral oil, recorded as 0.1. Mineral oil, the solvent, is recorded as 0.0. NaN for a channel "
        "without configuration."
    ),
    solution_date="The date the odorant solution was made, empty for a channel without configuration.",
)

# What the rows of the empty channel are, in the description of the trials table, and which presentations are not a
# stimulus, in the description of the HED column, by protocol.
EMPTY_CHANNEL_NOTES = dict(
    block=(
        "The rows of the empty channel are the intervals between odor presentations, when the air stream runs through "
        "the empty channel."
    ),
    random="Mineral oil, the solvent of the odorants, is presented like them as the control.",
)
HED_NOT_STIMULUS = dict(
    block="the channel is the empty one, which carries the air stream between odor presentations, or one without "
    "configuration.",
    random="the channel has no configuration.",
)


class Moss2026SegmentationInterface(BaseDataInterface):
    """The ROIs, fluorescence traces and summary images of one field of view and channel."""

    display_name = "Moss 2026 segmentation"
    info = "Glomerular ROIs, their fluorescence traces and the average and correlation images of one field."

    def __init__(self, field_data: FieldData, frame_times: np.ndarray, verbose: bool = False):
        """
        Parameters
        ----------
        field_data : FieldData
        frame_times : np.ndarray
            The time of each imaging frame, the times of the traces when the raw imaging of the field is not in the
            file or has fewer frames.
        verbose : bool, default: False
        """
        self.field_data = field_data
        self.frame_times = np.asarray(frame_times)
        super().__init__(verbose=verbose)

    def add_to_nwbfile(self, nwbfile: NWBFile, metadata: dict, stub_test: bool = False) -> None:
        data = self.field_data
        field_name = f"FOV{data.field}_channel{data.channel}"
        ophys_module = get_module(nwbfile, name="ophys", description="Processed optical physiology data.")

        for image_type, image in (("average", data.average_image), ("correlation", data.correlation_image)):
            container_name = f"{image_type}_images"
            if container_name not in ophys_module.data_interfaces:
                ophys_module.add(
                    Images(
                        name=container_name,
                        description=(
                            f"The {image_type} image of each field, in the (columns, rows) axis order of the raw "
                            "imaging."
                        ),
                    )
                )
            ophys_module[container_name].add_image(
                GrayscaleImage(
                    name=f"{image_type}_image_{field_name}",
                    description=f"{image_type.capitalize()} image of FOV{data.field}, channel {data.channel}.",
                    data=np.asarray(image, dtype="float32"),
                )
            )

        if "image_segmentation" not in ophys_module.data_interfaces:
            ophys_module.add(ImageSegmentation(name="image_segmentation"))
        plane_segmentation = ophys_module["image_segmentation"].create_plane_segmentation(
            name=f"plane_segmentation_{field_name}",
            description=(
                f"Glomerular ROIs of FOV{data.field}, channel {data.channel}, drawn by hand. "
                "Pixel x is the column and y the row of the field. The raw imaging is not motion corrected, so over the "
                "session its frames can move by a pixel or two against these ROIs."
            ),
            imaging_plane=nwbfile.imaging_planes[f"imaging_plane_FOV{data.field}"],
        )
        for pixel_mask in data.pixel_masks:
            plane_segmentation.add_roi(pixel_mask=pixel_mask)

        traces = np.asarray(data.traces, dtype="float32")
        photon_series_name = f"two_photon_series_{field_name}"
        photon_series = nwbfile.acquisition.get(photon_series_name)
        if photon_series is not None and photon_series.timestamps is not None and len(photon_series.timestamps) == len(
            traces
        ):
            timestamps = photon_series
        else:
            if len(traces) > len(self.frame_times):
                raise ValueError(
                    f"{field_name} has {len(traces)} trace samples but only {len(self.frame_times)} frame times."
                )
            timestamps = self.frame_times[: len(traces)]

        if "fluorescence" not in ophys_module.data_interfaces:
            ophys_module.add(Fluorescence(name="fluorescence"))
        ophys_module["fluorescence"].add_roi_response_series(
            RoiResponseSeries(
                name=f"fluorescence_{field_name}",
                description=(
                    f"Raw fluorescence of the ROIs of FOV{data.field}, channel {data.channel}, not converted to dF/F, "
                    "filtered or normalized. The analysis of Moss et al. (2026) converts it to dF/F and median filters "
                    "it."
                ),
                data=traces,
                unit="n.a.",
                timestamps=timestamps,
                rois=plane_segmentation.create_roi_table_region(region=slice(None), description="All ROIs."),
            )
        )

        if data.motion_shifts is not None:
            shifts = np.asarray(data.motion_shifts, dtype="float32")
            if len(shifts) != len(traces):
                raise ValueError(
                    f"{field_name} has {len(shifts)} motion correction shifts but {len(traces)} trace samples."
                )
            ophys_module.add(
                TimeSeries(
                    name=f"motion_correction_shifts_FOV{data.field}",
                    description=(
                        f"Rigid motion correction shift of each frame of FOV{data.field}, in pixels, computed by the "
                        "processing pipeline against a template image of the field: column 0 is x, along the columns "
                        "of the field, and column 1 is y, along the rows. The raw imaging in acquisition is not "
                        f"corrected with these shifts. The shifts of {data.num_motion_outlier_frames} frames that were "
                        "outliers are already corrected here."
                    ),
                    data=shifts,
                    unit="pixels",
                    timestamps=timestamps,
                )
            )


class Moss2026DfOverFInterface(BaseDataInterface):
    """The dF/F of the ROIs of every field, as deposited with the code of Moss et al. (2026).

    Added after the segmentation interfaces: the columns are split by field in the order of the plane segmentations
    of the file, and the timestamps link to those of the fluorescence.
    """

    display_name = "Moss 2026 dF/F"
    info = "dF/F of the glomerular ROIs over the whole session."

    def __init__(self, df_over_f: np.ndarray, verbose: bool = False):
        """
        Parameters
        ----------
        df_over_f : np.ndarray
            (frames, ROIs), the ROIs of all fields in order, FOV1 first.
        verbose : bool, default: False
        """
        self.df_over_f = np.asarray(df_over_f, dtype="float32")
        super().__init__(verbose=verbose)

    def add_to_nwbfile(self, nwbfile: NWBFile, metadata: dict) -> None:
        ophys_module = nwbfile.processing["ophys"]
        plane_segmentations = sorted(
            ophys_module["image_segmentation"].plane_segmentations.values(),
            key=lambda plane_segmentation: int(plane_segmentation.name.split("_FOV")[1].split("_")[0]),
        )
        num_rois = [len(plane_segmentation) for plane_segmentation in plane_segmentations]
        if sum(num_rois) != self.df_over_f.shape[1]:
            raise ValueError(f"The dF/F has {self.df_over_f.shape[1]} ROIs, but the fields have {sum(num_rois)}.")

        df_over_f_container = DfOverF(name="df_over_f")
        ophys_module.add(df_over_f_container)
        first_column = 0
        for plane_segmentation, field_num_rois in zip(plane_segmentations, num_rois):
            field_name = plane_segmentation.name.removeprefix("plane_segmentation_")
            fluorescence_series = ophys_module["fluorescence"][f"fluorescence_{field_name}"]
            if len(fluorescence_series.data) != len(self.df_over_f):
                raise ValueError(
                    f"The dF/F has {len(self.df_over_f)} frames, but the fluorescence of {field_name} has "
                    f"{len(fluorescence_series.data)}."
                )
            field, channel = field_name.removeprefix("FOV").split("_channel")
            df_over_f_container.add_roi_response_series(
                RoiResponseSeries(
                    name=f"df_over_f_{field_name}",
                    description=(
                        f"dF/F of the ROIs of FOV{field}, channel {channel}, over the whole session, from the code and "
                        "data deposit of Moss et al. (2026) (https://doi.org/10.6084/m9.figshare.31435543), where it is "
                        "the start of the analysis of the block-protocol sessions. It was computed from the "
                        "fluorescence; the baseline and the filter used are not given in the source. The values are "
                        "not bounded below by -1."
                    ),
                    data=self.df_over_f[:, first_column : first_column + field_num_rois],
                    unit="n.a.",
                    timestamps=fluorescence_series,
                    rois=plane_segmentation.create_roi_table_region(region=slice(None), description="All ROIs."),
                )
            )
            first_column += field_num_rois


class Moss2026OdorTrialsInterface(BaseDataInterface):
    """The odor presentations, and the single valve openings they are made of."""

    display_name = "Moss 2026 odor trials"
    info = "Olfactometer valve openings and the odor presentations they form."

    def __init__(self, valve_openings: list[dict], protocol: str, verbose: bool = False):
        """
        Parameters
        ----------
        valve_openings : list of dict
            One dict per opening of one olfactometer channel, with start_time, stop_time, channel, odorant,
            concentration and solution_date. An odorant of None marks a channel the source does not list.
        protocol : str
            "block" or "random", the protocol of the session. In the block protocol, channel 1 is the empty channel
            and carries the air stream between odor presentations; in the random-order protocol the empty channel is
            presented like the odorants, as the control.
        verbose : bool, default: False
        """
        if protocol not in PROTOCOLS:
            raise ValueError(f"Unknown protocol {protocol!r}; expected one of {PROTOCOLS}.")
        self.protocol = protocol
        self.valve_openings = sorted(
            (
                dict(
                    start_time=float(opening["start_time"]),
                    stop_time=float(opening["stop_time"]),
                    channel=int(opening["channel"]),
                    odorant=get_odorant(opening["odorant"], opening["channel"], protocol),
                    concentration=np.nan if opening["concentration"] is None else float(opening["concentration"]),
                    solution_date="" if opening["solution_date"] is None else str(opening["solution_date"]),
                )
                for opening in valve_openings
            ),
            key=lambda opening: opening["start_time"],
        )
        super().__init__(verbose=verbose)

    def add_to_nwbfile(self, nwbfile: NWBFile, metadata: dict) -> None:
        valve_table = TimeIntervals(
            name="odor_valve_openings",
            description=(
                "One row per opening of one olfactometer channel, about 1 s long. Consecutive "
                "openings of the same channel make up one odor presentation in the trials table."
            ),
        )
        for name, description in VALVE_COLUMN_DESCRIPTIONS.items():
            valve_table.add_column(name=name, description=description)
        for opening in self.valve_openings:
            valve_table.add_row(**opening)
        nwbfile.add_time_intervals(valve_table)

        nwbfile.trials = TimeIntervals(
            name="trials",
            description=(
                "One row per odor presentation: consecutive openings of the same olfactometer channel in "
                "odor_valve_openings, each starting within 0.1 s of the end of the previous one, merged into one "
                "interval. More than one channel can be open at the same time, so presentations can overlap. "
                + EMPTY_CHANNEL_NOTES[self.protocol]
            ),
        )
        for name, description in VALVE_COLUMN_DESCRIPTIONS.items():
            nwbfile.add_trial_column(name=name, description=description)
        nwbfile.add_trial_column(
            name="num_valve_openings", description="The number of rows of odor_valve_openings in this presentation."
        )
        presentations = group_valve_openings(self.valve_openings)
        for presentation in presentations:
            nwbfile.add_trial(**presentation)

        if "hed_schema" not in nwbfile.lab_meta_data:
            nwbfile.add_lab_meta_data(HedLabMetaData(hed_schema_version=HED_SCHEMA_VERSION))
        nwbfile.trials.add_column(
            name="HED",
            description=(
                f"HED annotation of the presentation (HED schema {HED_SCHEMA_VERSION}): a sensory event of the "
                "olfactory modality, labelled with the odorant, and an experimental stimulus unless "
                + HED_NOT_STIMULUS[self.protocol]
            ),
            col_cls=HedTags,
            data=[get_hed_annotation(presentation["odorant"]) for presentation in presentations],
        )


class Moss2026TreadmillInterface(BaseDataInterface):
    """The position and velocity of the running wheel."""

    display_name = "Moss 2026 wheel"
    info = "Running wheel position (encoder counts) and velocity."

    def __init__(self, treadmill_data: TreadmillData, verbose: bool = False):
        self.treadmill_data = treadmill_data
        super().__init__(verbose=verbose)

    def add_to_nwbfile(self, nwbfile: NWBFile, metadata: dict, stub_test: bool = False) -> None:
        data = self.treadmill_data
        num_samples = min(len(data.position), 1000) if stub_test else len(data.position)
        position = TimeSeries(
            name="treadmill_position",
            description=data.position_description,
            data=np.asarray(data.position)[:num_samples],
            timestamps=np.asarray(data.timestamps)[:num_samples],
            unit="counts",
        )
        nwbfile.add_acquisition(position)
        behavior_module = get_module(nwbfile, name="behavior", description="Processed behavioral data.")
        behavior_module.add(
            TimeSeries(
                name="treadmill_velocity",
                description=data.velocity_description,
                data=np.asarray(data.velocity)[:num_samples],
                timestamps=position,
                unit="n.a.",
            )
        )


class Moss2026RespirationInterface(BaseDataInterface):
    """A respiration trace of the lab's pipeline."""

    display_name = "Moss 2026 respiration"
    info = "A respiration trace."

    def __init__(self, respiration_data: RespirationData, verbose: bool = False):
        self.respiration_data = respiration_data
        super().__init__(verbose=verbose)

    def add_to_nwbfile(self, nwbfile: NWBFile, metadata: dict, stub_test: bool = False) -> None:
        data = self.respiration_data
        num_samples = min(len(data.trace), 1000) if stub_test else len(data.trace)
        nwbfile.add_acquisition(
            TimeSeries(
                name="respiration",
                description=data.description,
                data=np.asarray(data.trace)[:num_samples],
                timestamps=np.asarray(data.timestamps)[:num_samples],
                unit="n.a.",
            )
        )
