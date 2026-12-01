"""The clocks of the lab's LabVIEW acquisition, and the mapping of the behavior clock onto the odor clock.

The behavior rig and the odor rig each stamp their samples with a 10 MHz hardware counter that wraps at 2**32 counts
(about 429 s). The odor clock is the clock of every series in the NWB file. The behavior rig and the odor rig both
record the frame trigger of ScanImage, so the frames give the mapping from the behavior clock to the odor clock.
"""

from pathlib import Path

import h5py
import numpy as np

COUNTER_FREQUENCY = 1e7
COUNTER_PERIOD = 2**32


def open_split_hdf5(file_path: str | Path) -> h5py.File:
    """Open an HDF5 file that the acquisition wrote in parts of 2 GiB, from the path of its first part.

    The parts are named ``<stem>_0.h5``, ``<stem>_1.h5`` and so on, and are read together with the HDF5 family driver.
    A recording shorter than 2 GiB has only the first part.
    """
    file_path = Path(file_path)
    if not file_path.name.endswith("_0.h5"):
        raise ValueError(f"Expected the first part of a split HDF5 file, named '<stem>_0.h5', got {file_path.name}.")
    pattern = str(file_path)[: -len("0.h5")] + "%d.h5"
    return h5py.File(pattern, mode="r", driver="family", memb_size=2**31)


def counter_to_seconds(counter: np.ndarray, reference: float | None = None) -> np.ndarray:
    """Convert counter values to seconds, adding 2**32 counts at every wrap of the counter.

    Parameters
    ----------
    counter : np.ndarray
        Counter values in temporal order.
    reference : float, optional
        A counter value of the same clock, such as the first counter value of another stream of the same rig. The
        result is shifted by whole periods so that its first value is within half a period of the reference, which
        puts streams that start in different periods of the counter on one time axis.
    """
    counter = np.asarray(counter, dtype="float64")
    num_wraps = np.concatenate(([0], np.cumsum(np.diff(counter) < -COUNTER_PERIOD / 2)))
    unwrapped = counter + num_wraps * COUNTER_PERIOD
    if reference is not None and unwrapped.size:
        unwrapped += np.round((reference - unwrapped[0]) / COUNTER_PERIOD) * COUNTER_PERIOD
    return unwrapped / COUNTER_FREQUENCY


def get_packet_sampling(counter: np.ndarray) -> tuple[float, float]:
    """The time of the first sample and the sampling rate of a signal that the acquisition wrote in packets.

    The acquisition writes the samples in packets and stamps each sample of a packet with the counter value read at
    the end of the packet. The stamps jitter by tens of milliseconds, as packets are written in bursts, so a line
    fitted to them against the index of the last sample of each packet gives the time of every sample. The fitted
    rate can differ from the nominal one (4999.83 Hz for the nominal 5 kHz of the odor rig in sub-134 ses-22, a
    third of a second over the session).

    Returns
    -------
    starting_time : float
        Time of the first sample, in seconds of the counter.
    rate : float
        Sampling rate in Hz.
    """
    seconds = counter_to_seconds(counter)
    packet_starts = np.concatenate(([0], np.flatnonzero(np.diff(seconds)) + 1))
    packet_last_samples = np.concatenate((packet_starts[1:], [len(seconds)])) - 1
    if len(packet_starts) < 2:
        raise ValueError("The signal holds fewer than two packets, so its sampling rate cannot be measured.")
    period, intercept = np.polyfit(packet_last_samples, seconds[packet_starts], deg=1)
    return float(intercept), float(1 / period)


def get_rising_edges(signal: np.ndarray, threshold: float = 2.5) -> np.ndarray:
    """Indices of the samples at which a TTL signal crosses the threshold upwards."""
    above = np.asarray(signal) > threshold
    return np.flatnonzero(~above[:-1] & above[1:]) + 1


def fit_clock_mapping(
    source_frame_times: np.ndarray, target_frame_times: np.ndarray, max_residual: float = 0.01
) -> tuple[float, float]:
    """Slope and intercept of the line that maps times of one clock onto another, from the times of the same frames.

    One rig can record a trigger more than the other at the end of a session (sub-124 ses-3 has one after the last
    saved frame), so the first frames of the shorter list are matched.

    Raises
    ------
    ValueError
        If the frame counts differ by more than 2 or the times do not lie on a line within `max_residual` seconds,
        which would mean the frames do not correspond.
    """
    source_frame_times = np.asarray(source_frame_times, dtype="float64")
    target_frame_times = np.asarray(target_frame_times, dtype="float64")
    if abs(len(source_frame_times) - len(target_frame_times)) > 2:
        raise ValueError(
            f"The clocks record {len(source_frame_times)} and {len(target_frame_times)} frames, too different to match."
        )
    num_frames = min(len(source_frame_times), len(target_frame_times))
    slope, intercept = np.polyfit(source_frame_times[:num_frames], target_frame_times[:num_frames], deg=1)
    residual = np.abs(target_frame_times[:num_frames] - (slope * source_frame_times[:num_frames] + intercept)).max()
    if residual > max_residual:
        raise ValueError(f"The frame times of the two clocks do not lie on a line: largest residual {residual:.4f} s.")
    return float(slope), float(intercept)
