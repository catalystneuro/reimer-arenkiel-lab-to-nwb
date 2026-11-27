"""Interfaces for the streams of the behavior rig: analog inputs, temperature, cameras and pupil tracking.

The behavior rig writes one HDF5 file per scan, ``<animal>_<session>_<scan>_beh_0.h5`` (split in parts of 2 GiB), with
the analog inputs at 10 kHz (``Analog Signals``), the wheel (``Wheel``), a temperature reading (``Temperature``) and the
frame times of two cameras (``videotimestamps`` and ``videotimestamps_posture``), every stream stamped with the
rig's counter. The videos are written next to it as ``<scan>_beh.avi`` and ``<scan>_beh_1.avi``.

The interfaces give their times on the behavior clock. ``align_to_odor_clock`` moves them to the odor clock with the
mapping that ``get_behavior_to_odor_clock_mapping`` fits from the ScanImage frame triggers.
"""

import os
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import numpy as np
from hdmf.data_utils import GenericDataChunkIterator
from neuroconv import BaseDataInterface
from neuroconv.datainterfaces import DeepLabCutInterface, ExternalVideoInterface
from neuroconv.utils import DeepDict
from pydantic import FilePath
from pynwb import NWBFile, TimeSeries

from .clocks import (
    counter_to_seconds,
    fit_clock_mapping,
    get_packet_sampling,
    get_rising_edges,
    open_split_hdf5,
)

FRAME_SYNC_CHANNEL = "ScanImageFrameSync"
COUNTER_CHANNEL = "Time"


def get_channel_names(attribute: bytes | str) -> list[str]:
    """The channel names of a comma-separated attribute of the acquisition, such as ``AS_channelNames``."""
    text = attribute.decode() if isinstance(attribute, bytes) else str(attribute)
    return [name.strip() for name in text.split(",")]


@dataclass(frozen=True)
class AnalogSampling:
    """The sample times of the analog inputs on the behavior clock."""

    starting_time: float
    rate: float
    reference_counter: float  # First counter value of the analog inputs, which places the other streams.
    num_samples: int


@cache
def get_analog_sampling(file_path: str) -> AnalogSampling:
    """Measure the sampling of the analog inputs from the counter channel. Cached, as it reads the whole channel."""
    with open_split_hdf5(file_path) as file:
        channel_names = get_channel_names(file.attrs["AS_channelNames"])
        counter = file["Analog Signals"][channel_names.index(COUNTER_CHANNEL), :]
    starting_time, rate = get_packet_sampling(counter)
    return AnalogSampling(
        starting_time=starting_time, rate=rate, reference_counter=float(counter[0]), num_samples=len(counter)
    )


@cache
def get_behavior_frame_times(file_path: str) -> np.ndarray:
    """The times of the ScanImage frame triggers on the behavior clock, from the analog input that records them."""
    sampling = get_analog_sampling(file_path)
    with open_split_hdf5(file_path) as file:
        channel_names = get_channel_names(file.attrs["AS_channelNames"])
        frame_sync = file["Analog Signals"][channel_names.index(FRAME_SYNC_CHANNEL), :]
    return sampling.starting_time + get_rising_edges(frame_sync) / sampling.rate


def get_behavior_to_odor_clock_mapping(file_path: str | Path, odor_frame_times: np.ndarray) -> tuple[float, float]:
    """The slope and intercept that map behavior-clock times onto the odor clock, from the frames of the scan."""
    return fit_clock_mapping(get_behavior_frame_times(str(file_path)), odor_frame_times)


def read_stream_times(file_path: str | Path, dataset_name: str, counter_row: int) -> np.ndarray:
    """The times, on the behavior clock, of a stream that stamps every sample with the counter."""
    sampling = get_analog_sampling(str(file_path))
    with open_split_hdf5(file_path) as file:
        counter = file[dataset_name][counter_row, :]
    return counter_to_seconds(counter, reference=sampling.reference_counter)


CAMERA_BIN_FILE_SUFFIXES = {"videotimestamps": "_beh_im.bin", "videotimestamps_posture": "_beh_im_1.bin"}


def read_camera_times(file_path: str | Path, dataset_name: str, num_frames: int) -> np.ndarray:
    """The times, on the behavior clock, of the `num_frames` frames of a camera.

    In sub-125 ses-1 and sub-148 ses-3 the behavior HDF5 file ends before the raw LabVIEW streams, and holds one frame
    time fewer than the video has frames. The camera's raw stream (``<scan>_beh_im.bin`` or ``_beh_im_1.bin``: per
    frame, the frame index, the counter and the wall-clock time, as little-endian float64) starts with the same values
    and goes on, so the missing times are taken from it.
    """
    file_path = Path(file_path)
    sampling = get_analog_sampling(str(file_path))
    with open_split_hdf5(file_path) as file:
        counter = file[dataset_name][0, :]
    if len(counter) < num_frames:
        bin_file_path = file_path.with_name(file_path.name.replace("_beh_0.h5", CAMERA_BIN_FILE_SUFFIXES[dataset_name]))
        if not bin_file_path.exists():
            raise ValueError(
                f"{file_path.name} has {len(counter)} times in '{dataset_name}' for {num_frames} frames, and there is "
                f"no {bin_file_path.name} to complete them."
            )
        raw_counter = np.fromfile(bin_file_path, dtype="<f8").reshape(-1, 3)[:, 1]
        if len(raw_counter) < num_frames or not np.array_equal(raw_counter[: len(counter)], counter):
            raise ValueError(f"{bin_file_path.name} does not continue the frame times of '{dataset_name}'.")
        counter = raw_counter[:num_frames]
    return counter_to_seconds(counter, reference=sampling.reference_counter)


class _SplitHDF5RowIterator(GenericDataChunkIterator):
    """Iterate over one row of a dataset of a split HDF5 file, so that long signals are written without loading them."""

    def __init__(self, file_path: str, dataset_name: str, row: int, num_samples: int, **kwargs):
        self._file = open_split_hdf5(file_path)
        self._dataset = self._file[dataset_name]
        self._row = row
        self._num_samples = num_samples
        super().__init__(**kwargs)

    def _get_data(self, selection: tuple[slice]) -> np.ndarray:
        return self._dataset[self._row, selection[0]]

    def _get_dtype(self) -> np.dtype:
        return self._dataset.dtype

    def _get_maxshape(self) -> tuple[int]:
        return (self._num_samples,)


class Moss2026BehaviorAnalogInterface(BaseDataInterface):
    """Analog inputs of the behavior rig other than the frame trigger, such as the photodiode and the laser power."""

    display_name = "Behavior rig analog inputs"
    info = "Analog inputs of the behavior rig, sampled at about 10 kHz."

    def __init__(
        self,
        file_path: FilePath,
        channel_names: list[str] | None = None,
        verbose: bool = False,
    ):
        """
        Parameters
        ----------
        file_path : FilePath
            First part of the behavior HDF5 file, ``<scan>_beh_0.h5``.
        channel_names : list of str, optional
            The channels to write, as named in the ``AS_channelNames`` attribute. Defaults to Photodiode, LaserPower
            and AudioStimWindow. A channel the file does not have is left out: sub-1716 ses-1 has no AudioStimWindow.
        verbose : bool, default: False
        """
        channel_names = channel_names or ["Photodiode", "LaserPower", "AudioStimWindow"]
        super().__init__(file_path=file_path, channel_names=channel_names, verbose=verbose)
        with open_split_hdf5(file_path) as file:
            available_channels = get_channel_names(file.attrs["AS_channelNames"])
        self._channel_rows = {
            name: available_channels.index(name) for name in channel_names if name in available_channels
        }
        sampling = get_analog_sampling(str(file_path))
        self._starting_time, self._rate = sampling.starting_time, sampling.rate
        self._num_samples = sampling.num_samples

    def get_metadata(self) -> DeepDict:
        metadata = super().get_metadata()
        for channel_name in self._channel_rows:
            metadata["Behavior"]["RigAnalogInputs"][channel_name] = dict(
                name=f"behavior_rig_{channel_name}",
                description=f"The {channel_name} analog input of the behavior rig.",
            )
        return metadata

    def align_to_odor_clock(self, slope: float, intercept: float) -> None:
        self._starting_time = slope * self._starting_time + intercept
        self._rate = self._rate / slope

    def add_to_nwbfile(self, nwbfile: NWBFile, metadata: dict, stub_test: bool = False) -> None:
        num_samples = min(self._num_samples, 100_000) if stub_test else self._num_samples
        for channel_name, row in self._channel_rows.items():
            series_metadata = metadata["Behavior"]["RigAnalogInputs"][channel_name]
            data = _SplitHDF5RowIterator(
                file_path=str(self.source_data["file_path"]),
                dataset_name="Analog Signals",
                row=row,
                num_samples=num_samples,
            )
            nwbfile.add_acquisition(
                TimeSeries(
                    name=series_metadata["name"],
                    description=series_metadata["description"],
                    data=data,
                    unit="volts",
                    starting_time=self._starting_time,
                    rate=self._rate,
                )
            )


class Moss2026TemperatureInterface(BaseDataInterface):
    """The temperature reading of the behavior rig, about 5 times per second."""

    display_name = "Behavior rig temperature"
    info = "The Temperature dataset of the behavior HDF5 file."

    def __init__(self, file_path: FilePath, verbose: bool = False):
        """
        Parameters
        ----------
        file_path : FilePath
            First part of the behavior HDF5 file, ``<scan>_beh_0.h5``.
        verbose : bool, default: False
        """
        super().__init__(file_path=file_path, verbose=verbose)
        with open_split_hdf5(file_path) as file:
            self._data = file["Temperature"][0, :]
        self._timestamps = read_stream_times(file_path, dataset_name="Temperature", counter_row=1)

    def get_metadata(self) -> DeepDict:
        metadata = super().get_metadata()
        metadata["Behavior"]["Temperature"] = dict(
            name="behavior_rig_temperature",
            description="The Temperature reading of the behavior rig. The acquisition does not record its unit.",
            unit="n.a.",
        )
        return metadata

    def align_to_odor_clock(self, slope: float, intercept: float) -> None:
        self._timestamps = slope * self._timestamps + intercept

    def add_to_nwbfile(self, nwbfile: NWBFile, metadata: dict, stub_test: bool = False) -> None:
        series_metadata = metadata["Behavior"]["Temperature"]
        num_samples = min(len(self._data), 100) if stub_test else len(self._data)
        nwbfile.add_acquisition(
            TimeSeries(
                name=series_metadata["name"],
                description=series_metadata["description"],
                unit=series_metadata["unit"],
                data=self._data[:num_samples],
                timestamps=self._timestamps[:num_samples],
            )
        )


class Moss2026BehaviorCameraInterface(ExternalVideoInterface):
    """One camera of the behavior rig, linked as an external video file, with its frame times from the HDF5 file."""

    display_name = "Behavior rig camera"
    info = "A behavior camera video (.avi), with the frame times the behavior rig recorded."

    def __init__(
        self,
        file_path: FilePath,
        behavior_file_path: FilePath,
        timestamps_dataset_name: str,
        metadata_key: str,
        verbose: bool = False,
    ):
        """
        Parameters
        ----------
        file_path : FilePath
            The video, ``<scan>_beh.avi`` or ``<scan>_beh_1.avi``.
        behavior_file_path : FilePath
            First part of the behavior HDF5 file, ``<scan>_beh_0.h5``.
        timestamps_dataset_name : str
            The dataset of the frame times of this camera: ``videotimestamps`` for ``_beh.avi`` and
            ``videotimestamps_posture`` for ``_beh_1.avi``.
        metadata_key : str
            Key of this camera in ``metadata["Behavior"]["ExternalVideos"]``.
        verbose : bool, default: False
        """
        super().__init__(file_paths=[file_path], verbose=verbose, metadata_key=metadata_key)
        self.source_data.update(
            behavior_file_path=str(behavior_file_path), timestamps_dataset_name=timestamps_dataset_name
        )
        self._behavior_timestamps = read_camera_times(
            behavior_file_path, timestamps_dataset_name, num_frames=self._get_header_frame_counts()[0]
        )
        if len(self._behavior_timestamps) == 0:
            raise ValueError(f"{behavior_file_path} has no frame times in '{timestamps_dataset_name}'.")

    def get_metadata(self) -> DeepDict:
        metadata = super().get_metadata()
        camera_name = self.metadata_key.removesuffix("_camera")
        device_key = metadata["Behavior"]["ExternalVideos"][self.metadata_key]["device_metadata_key"]
        metadata["Behavior"]["ExternalVideos"][self.metadata_key].update(
            name=f"video_{self.metadata_key}",
            description=(
                f"Video of the {camera_name} camera of the behavior rig, with the frame times the rig recorded."
            ),
        )
        metadata["Devices"][device_key].update(
            name=self.metadata_key, description=f"The {camera_name} camera of the behavior rig."
        )
        return metadata

    def get_original_timestamps(self, stub_test: bool = False) -> list[np.ndarray]:
        return [self._behavior_timestamps.copy()]

    def align_to_odor_clock(self, slope: float, intercept: float) -> None:
        self.set_aligned_timestamps([slope * self._behavior_timestamps + intercept])

    def add_to_nwbfile(
        self, nwbfile: NWBFile, metadata: dict, nwbfile_path: str | Path | None = None, **conversion_options
    ) -> None:
        """Add the ImageSeries, linking the video by its path relative to the NWB file when `nwbfile_path` is given.

        DANDI and NWB Inspector expect the external file path relative to the NWB file, which the interface only
        knows once the output path is chosen. NeuroConv opens the video while adding it, so the series is added with
        the path as given and the path is made relative afterwards.
        """
        super().add_to_nwbfile(nwbfile=nwbfile, metadata=metadata, **conversion_options)
        if nwbfile_path is not None:
            series_name = metadata["Behavior"]["ExternalVideos"][self.metadata_key]["name"]
            image_series = nwbfile.acquisition[series_name]
            image_series.fields["external_file"] = [
                Path(os.path.relpath(file_path, start=Path(nwbfile_path).parent)).as_posix()
                for file_path in self.source_data["file_paths"]
            ]


class Moss2026PupilTrackingInterface(DeepLabCutInterface):
    """DeepLabCut tracking of the eyelid and pupil on the video of ``_beh.avi``, with that camera's frame times."""

    display_name = "Pupil tracking (DeepLabCut)"
    info = "DeepLabCut output of the eyelid and pupil keypoints, one row per frame of the pupil camera."

    def __init__(self, file_path: FilePath, behavior_file_path: FilePath, verbose: bool = False):
        """
        Parameters
        ----------
        file_path : FilePath
            The DeepLabCut output (.h5), in ``<scan>_beh_tracking/compressed_cropped/``.
        behavior_file_path : FilePath
            First part of the behavior HDF5 file, ``<scan>_beh_0.h5``, whose ``videotimestamps`` are the frame times
            of the tracked video.
        verbose : bool, default: False
        """
        super().__init__(file_path=file_path, verbose=verbose)
        self.source_data.update(behavior_file_path=str(behavior_file_path))
        self._behavior_timestamps = read_camera_times(
            behavior_file_path, "videotimestamps", num_frames=len(self._read_animal_dataframe())
        )

    def get_metadata(self) -> DeepDict:
        metadata = super().get_metadata()
        pose_metadata = metadata["Pose"]["PoseEstimations"][self.metadata_key]
        metadata["Pose"]["Skeletons"][self.metadata_key].update(name="pupil_tracking_skeleton")
        pose_metadata.update(
            name="pupil_tracking",
            description=(
                f"Eyelid and pupil keypoints that DeepLabCut (scorer {pose_metadata['scorer']}) found in each frame of "
                "a compressed and cropped copy of the pupil camera video. Pixel coordinates refer to that copy."
            ),
        )
        for bodypart, series_metadata in pose_metadata["PoseEstimationSeries"].items():
            series_metadata.update(name=bodypart)
        return metadata

    def align_to_odor_clock(self, slope: float, intercept: float) -> None:
        self.set_aligned_timestamps(slope * self._behavior_timestamps + intercept)
