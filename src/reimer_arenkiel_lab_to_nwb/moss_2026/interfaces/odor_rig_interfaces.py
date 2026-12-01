"""Interfaces for the streams of the odor rig: the raw respiration signal and the photoionization detector (PID).

The odor rig writes ``m<animal>_<odor_session>_0.h5`` (split in parts of 2 GiB). Its ``waveform`` dataset holds the
analog inputs named in the ``channels Description`` attribute (the ScanImage frame trigger and the respiration
sensor), then the counter and the wall-clock time, at 5 kHz. The counter of this rig is the odor clock, the clock of
every series in the NWB file.
"""

import numpy as np
from neuroconv import BaseDataInterface
from neuroconv.utils import DeepDict
from pydantic import FilePath
from pynwb import NWBFile, TimeSeries
from pynwb.device import Device

from .behavior_rig_interfaces import _SplitHDF5RowIterator, get_channel_names
from .clocks import get_packet_sampling, open_split_hdf5

RESPIRATION_CHANNEL = "USBRespiration"


class Moss2026RawRespirationInterface(BaseDataInterface):
    """The respiration sensor signal as the odor rig recorded it, at 5 kHz on the odor clock."""

    display_name = "Raw respiration"
    info = "The USBRespiration input of the odor rig's waveform dataset."

    def __init__(self, file_path: FilePath, verbose: bool = False):
        """
        Parameters
        ----------
        file_path : FilePath
            First part of the odor rig HDF5 file, ``m<animal>_<odor_session>_0.h5``.
        verbose : bool, default: False
        """
        super().__init__(file_path=file_path, verbose=verbose)
        with open_split_hdf5(file_path) as file:
            channel_names = get_channel_names(file.attrs["channels Description"])
            self._row = channel_names.index(RESPIRATION_CHANNEL)
            # The counter follows the analog inputs in the rows of the waveform dataset.
            counter = file["waveform"][len(channel_names), :]
        self._starting_time, self._rate = get_packet_sampling(counter)
        self._num_samples = len(counter)

    def get_metadata(self) -> DeepDict:
        metadata = super().get_metadata()
        metadata["Behavior"]["RawRespiration"] = dict(
            name="raw_respiration",
            description="The respiration sensor signal (USBRespiration input) as the odor rig recorded it.",
        )
        return metadata

    def add_to_nwbfile(self, nwbfile: NWBFile, metadata: dict, stub_test: bool = False) -> None:
        series_metadata = metadata["Behavior"]["RawRespiration"]
        num_samples = min(self._num_samples, 50_000) if stub_test else self._num_samples
        data = _SplitHDF5RowIterator(
            file_path=str(self.source_data["file_path"]),
            dataset_name="waveform",
            row=self._row,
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


class Moss2026PIDInterface(BaseDataInterface):
    """Photoionization detector (PID) recordings of the odor concentration next to the mouse's nostril.

    Moss et al. (2026) verified the timing of odor onset and offset with a 200B miniPID (Aurora Scientific) placed
    next to the nostril (Figure S2). The interface takes the signal as arrays, so that any reader can feed it: the
    deposit of the paper holds it for the sessions of mouse 141 (``figshare_reader.read_figshare_pid``).
    """

    display_name = "Photoionization detector"
    info = "PID signal of odor concentration next to the nostril."

    def __init__(
        self,
        data: np.ndarray,
        timestamps: np.ndarray,
        unit: str = "volts",
        description: str = "Odor concentration measured by a photoionization detector next to the mouse's nostril.",
        verbose: bool = False,
    ):
        """
        Parameters
        ----------
        data : np.ndarray
            The PID signal.
        timestamps : np.ndarray
            The time of each sample on the odor clock, in seconds.
        unit : str, default: "volts"
            The unit of the signal, "n.a." when the source does not give it.
        description : str, optional
            The description of the series.
        verbose : bool, default: False
        """
        if len(data) != len(timestamps):
            raise ValueError(f"The PID signal has {len(data)} samples but {len(timestamps)} timestamps.")
        self._data = np.asarray(data)
        self._timestamps = np.asarray(timestamps, dtype="float64")
        self._unit = unit
        self._description = description
        super().__init__(verbose=verbose)

    def get_metadata(self) -> DeepDict:
        metadata = super().get_metadata()
        metadata["Behavior"]["PID"] = dict(
            name="photoionization_detector",
            description=self._description,
            device_name="pid",
            device_description="200B miniPID (Aurora Scientific), placed next to the mouse's nostril.",
        )
        return metadata

    def add_to_nwbfile(self, nwbfile: NWBFile, metadata: dict, stub_test: bool = False) -> None:
        pid_metadata = metadata["Behavior"]["PID"]
        if pid_metadata["device_name"] not in nwbfile.devices:
            nwbfile.add_device(Device(name=pid_metadata["device_name"], description=pid_metadata["device_description"]))
        num_samples = min(len(self._data), 50_000) if stub_test else len(self._data)
        nwbfile.add_acquisition(
            TimeSeries(
                name=pid_metadata["name"],
                description=pid_metadata["description"],
                data=self._data[:num_samples],
                timestamps=self._timestamps[:num_samples],
                unit=self._unit,
            )
        )
