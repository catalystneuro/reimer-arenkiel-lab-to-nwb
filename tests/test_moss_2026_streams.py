"""Tests of the clocks and the rig interfaces of the Moss et al. (2026) conversion, on small synthetic rig files."""

import datetime

import h5py
import numpy as np
import pytest
from pynwb import NWBFile

from reimer_arenkiel_lab_to_nwb.moss_2026.interfaces import (
    Moss2026BehaviorAnalogInterface,
    Moss2026PIDInterface,
    Moss2026RawRespirationInterface,
    Moss2026TemperatureInterface,
)
from reimer_arenkiel_lab_to_nwb.moss_2026.interfaces.behavior_rig_interfaces import (
    get_behavior_frame_times,
    read_camera_times,
)
from reimer_arenkiel_lab_to_nwb.moss_2026.interfaces.clocks import (
    COUNTER_FREQUENCY,
    COUNTER_PERIOD,
    counter_to_seconds,
    fit_clock_mapping,
    get_packet_sampling,
)
from reimer_arenkiel_lab_to_nwb.moss_2026.optional_streams import align_behavior_streams, get_optional_stream_interfaces


def to_counter(seconds: np.ndarray) -> np.ndarray:
    """Counter values of times in seconds, wrapping at 2**32 like the rigs' counters."""
    return np.mod(np.round(np.asarray(seconds) * COUNTER_FREQUENCY), COUNTER_PERIOD)


def packet_counter(num_samples: int, packet_length: int, starting_time: float, rate: float, rng) -> np.ndarray:
    """One counter value per packet, read at the end of the packet with up to 30 ms of jitter, repeated per sample."""
    last_samples = np.arange(packet_length - 1, num_samples, packet_length)
    stamps = starting_time + last_samples / rate + rng.uniform(0, 0.03, size=len(last_samples))
    return np.repeat(to_counter(stamps), packet_length)[:num_samples]


def make_nwbfile() -> NWBFile:
    return NWBFile(
        session_description="test",
        identifier="test",
        session_start_time=datetime.datetime(2022, 7, 21, tzinfo=datetime.timezone.utc),
    )


@pytest.fixture
def behavior_file_path(tmp_path):
    """A behavior rig file with 30 s of analog inputs at 10 kHz, a frame trigger at 15 Hz and a temperature reading.

    The counter starts 1 s before a wrap, so every stream crosses one.
    """
    rng = np.random.default_rng(0)
    rate, num_samples, packet_length = 10_000.0, 300_000, 2000
    starting_time = (COUNTER_PERIOD - 1e7) / COUNTER_FREQUENCY
    sample_times = starting_time + np.arange(num_samples) / rate
    # Trigger pulses of 5 ms that start 10 ms into each frame period, so the first sample is low.
    phase = np.mod(sample_times - starting_time, 1 / 15)
    frame_sync = np.where((phase >= 0.01) & (phase < 0.015), 5.0, 0.0)
    analog = np.vstack(
        [
            np.full(num_samples, 0.02),  # Photodiode
            frame_sync,  # ScanImageFrameSync
            np.sin(sample_times),  # LaserPower
            np.zeros(num_samples),  # AudioStimWindow
            packet_counter(num_samples, packet_length, starting_time, rate, rng),  # Time
        ]
    )
    temperature_times = starting_time + np.arange(150) / 5
    path = tmp_path / "1_1_00001_beh_%d.h5"
    with h5py.File(path, "w", driver="family", memb_size=2**31) as file:
        file.attrs["AS_channelNames"] = np.bytes_(b"Photodiode, ScanImageFrameSync, LaserPower, AudioStimWindow, Time")
        file.create_dataset("Analog Signals", data=analog)
        file.create_dataset("Temperature", data=np.vstack([np.full(150, 4.8), to_counter(temperature_times)]))
    return tmp_path / "1_1_00001_beh_0.h5"


def test_counter_to_seconds_unwraps_and_follows_a_reference():
    times = np.array([428.0, 429.0, 430.0, 431.0])  # the counter wraps at about 429.5 s
    assert np.allclose(counter_to_seconds(to_counter(times)), times)
    # A stream that starts after the wrap is placed after it when given a counter value from before the wrap.
    later = to_counter(np.array([430.0, 431.0]))
    assert np.allclose(counter_to_seconds(later, reference=to_counter(428.0)), [430.0, 431.0])


def test_get_packet_sampling_recovers_the_rate_despite_jitter():
    rng = np.random.default_rng(1)
    counter = packet_counter(num_samples=500_000, packet_length=100, starting_time=7.25, rate=4999.83, rng=rng)
    starting_time, rate = get_packet_sampling(counter)
    # 100 s of stamps with 30 ms of jitter pin the rate to about 1e-6; a 10,000 s session pins it 100 times better.
    # The tolerance still tells the measured rate from the nominal 5000 Hz, 3.4e-5 away.
    assert rate == pytest.approx(4999.83, rel=5e-6)
    assert starting_time == pytest.approx(7.25 + 0.015, abs=0.002)  # the mean jitter shifts every stamp


def test_fit_clock_mapping_matches_the_first_frames_and_rejects_unrelated_ones():
    source = np.arange(1000) / 15.0 + 100.0
    target = 1.000001 * source - 60.0
    slope, intercept = fit_clock_mapping(np.append(source, source[-1] + 1 / 15), target)  # one extra trigger
    assert slope == pytest.approx(1.000001) and intercept == pytest.approx(-60.0)
    with pytest.raises(ValueError, match="too different"):
        fit_clock_mapping(source, target[:900])
    with pytest.raises(ValueError, match="do not lie on a line"):
        fit_clock_mapping(source, np.random.default_rng(2).permutation(target))


def test_behavior_analog_and_temperature_interfaces_move_to_the_odor_clock(behavior_file_path):
    frame_times = get_behavior_frame_times(str(behavior_file_path))
    assert len(frame_times) == 450
    odor_frame_times = frame_times - frame_times[0] + 40.0  # the odor clock puts the first frame at 40 s
    interfaces = dict(
        analog=Moss2026BehaviorAnalogInterface(file_path=behavior_file_path),
        temperature=Moss2026TemperatureInterface(file_path=behavior_file_path),
    )
    align_behavior_streams(interfaces, behavior_file_path, odor_frame_times)

    nwbfile = make_nwbfile()
    for interface in interfaces.values():
        interface.add_to_nwbfile(nwbfile=nwbfile, metadata=interface.get_metadata())
    laser_power = nwbfile.acquisition["behavior_rig_LaserPower"]
    assert laser_power.starting_time == pytest.approx(40.0, abs=0.03)
    assert laser_power.rate == pytest.approx(10_000.0, rel=1e-4)  # 30 s of jittered stamps pin it to about 5e-5
    assert set(nwbfile.acquisition) >= {"behavior_rig_Photodiode", "behavior_rig_AudioStimWindow"}
    temperature = nwbfile.acquisition["behavior_rig_temperature"]
    assert temperature.timestamps[0] == pytest.approx(40.0, abs=0.03)
    assert np.allclose(np.diff(temperature.timestamps), 0.2)  # no jump at the wrap of the counter


def test_raw_respiration_interface_reads_the_respiration_row(tmp_path):
    rng = np.random.default_rng(3)
    num_samples = 500_000  # 100 s
    counter = packet_counter(num_samples=num_samples, packet_length=100, starting_time=7.0, rate=5000.0, rng=rng)
    respiration = np.sin(np.arange(num_samples) / 500)
    path = tmp_path / "m1_2_%d.h5"
    with h5py.File(path, "w", driver="family", memb_size=2**31) as file:
        file.attrs["channels Description"] = np.bytes_(b"USBFrameSync, USBRespiration")
        file.create_dataset(
            "waveform", data=np.vstack([np.zeros(num_samples), respiration, counter, np.zeros(num_samples)])
        )
    interface = Moss2026RawRespirationInterface(file_path=tmp_path / "m1_2_0.h5")
    nwbfile = make_nwbfile()
    interface.add_to_nwbfile(nwbfile=nwbfile, metadata=interface.get_metadata())
    series = nwbfile.acquisition["raw_respiration"]
    assert series.rate == pytest.approx(5000.0, rel=5e-6)
    assert np.array_equal(np.concatenate(list(_iterate(series.data))), respiration)


def _iterate(data_iterator):
    for chunk in data_iterator:
        yield chunk.data


def test_pid_interface_checks_lengths_and_adds_its_device():
    with pytest.raises(ValueError, match="samples but"):
        Moss2026PIDInterface(data=np.zeros(10), timestamps=np.zeros(9))
    interface = Moss2026PIDInterface(data=np.zeros(10), timestamps=np.arange(10) / 100)
    nwbfile = make_nwbfile()
    interface.add_to_nwbfile(nwbfile=nwbfile, metadata=interface.get_metadata())
    assert "photoionization_detector" in nwbfile.acquisition and "pid" in nwbfile.devices


def test_read_camera_times_completes_a_short_hdf5_file_from_the_raw_stream(tmp_path):
    # As in sub-148 ses-3: the HDF5 file holds one frame time fewer than the video has frames.
    frame_times = 100.0 + np.arange(6) / 20
    counter = to_counter(frame_times)
    packet_stamps = np.repeat(to_counter([100.2, 100.4]), 2000)  # two packets of 2000 samples
    analog = np.vstack([np.zeros((4, 4000)), packet_stamps])
    with h5py.File(tmp_path / "1_1_00001_beh_%d.h5", "w", driver="family", memb_size=2**31) as file:
        file.attrs["AS_channelNames"] = np.bytes_(b"Photodiode, ScanImageFrameSync, LaserPower, AudioStimWindow, Time")
        file.create_dataset("Analog Signals", data=analog)
        file.create_dataset("videotimestamps", data=np.vstack([counter[:5], np.zeros(5)]))
    behavior_file_path = tmp_path / "1_1_00001_beh_0.h5"
    with pytest.raises(ValueError, match="no 1_1_00001_beh_im.bin to complete them"):
        read_camera_times(behavior_file_path, "videotimestamps", num_frames=6)

    # The raw stream: frame index, counter and wall-clock time per frame, one frame further than the video.
    raw = np.column_stack([np.arange(7.0), to_counter(100.0 + np.arange(7) / 20), np.zeros(7)])
    raw.astype("<f8").tofile(tmp_path / "1_1_00001_beh_im.bin")
    assert np.allclose(read_camera_times(behavior_file_path, "videotimestamps", num_frames=6), frame_times)
    assert len(read_camera_times(behavior_file_path, "videotimestamps", num_frames=5)) == 5

    raw[2, 1] += 1.0  # a raw stream that does not start with the HDF5 values
    raw.astype("<f8").tofile(tmp_path / "1_1_00001_beh_im.bin")
    with pytest.raises(ValueError, match="does not continue"):
        read_camera_times(behavior_file_path, "videotimestamps", num_frames=6)


def test_get_optional_stream_interfaces_warns_about_missing_files(behavior_file_path):
    with pytest.warns(UserWarning, match="pupil_tracking"):
        interfaces = get_optional_stream_interfaces(
            folder_path=behavior_file_path.parent,
            scan_name="1_1_00001",
            odor_recording_name="m1_2",
            streams=["temperature", "pupil_tracking", "raw_respiration"],
        )
    assert list(interfaces) == ["Temperature"]
    with pytest.raises(ValueError, match="Unknown streams"):
        get_optional_stream_interfaces(behavior_file_path.parent, "1_1_00001", "m1_2", streams=["treadmill"])
