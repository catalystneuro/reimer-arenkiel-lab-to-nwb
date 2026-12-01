"""The data streams that Moss et al. (2026) does not use, which a conversion can switch on or off one by one.

The paper analyses the imaging, the odor delivery and, as part of the setup, the running wheel. The rigs also recorded
the streams below. Each is converted only when its name is passed in ``streams``.
"""

import warnings
from pathlib import Path

import numpy as np
from neuroconv import BaseDataInterface

from .interfaces import (
    Moss2026BehaviorAnalogInterface,
    Moss2026BehaviorCameraInterface,
    Moss2026PupilTrackingInterface,
    Moss2026RawRespirationInterface,
    Moss2026TemperatureInterface,
)
from .interfaces.behavior_rig_interfaces import get_behavior_to_odor_clock_mapping

OPTIONAL_STREAMS = {
    "rig_analog_inputs": "Photodiode, LaserPower and AudioStimWindow inputs of the behavior rig, at about 10 kHz.",
    "temperature": "Temperature reading of the behavior rig.",
    "behavior_videos": "The two behavior cameras, linked as external video files.",
    "pupil_tracking": "DeepLabCut tracking of the eyelid and pupil.",
    "raw_respiration": "The respiration sensor signal as the odor rig recorded it, at 5 kHz.",
}


def get_optional_stream_interfaces(
    folder_path: str | Path,
    scan_name: str,
    odor_recording_name: str,
    streams: list[str],
    verbose: bool = False,
) -> dict[str, BaseDataInterface]:
    """Create the interfaces of the requested streams whose source files are in the folder of the scan.

    Parameters
    ----------
    folder_path : str or Path
        The folder of the behavior and odor rig files of the scan.
    scan_name : str
        ``<animal>_<session>_<scan_idx>`` with the scan index on 5 digits, the stem of the behavior files, for example
        ``134_22_00002``.
    odor_recording_name : str
        ``m<animal>_<odor_session>``, the stem of the odor rig file, for example ``m134_32``.
    streams : list of str
        Names of ``OPTIONAL_STREAMS`` to convert.
    verbose : bool, default: False

    Returns
    -------
    dict
        The interfaces by name. A requested stream whose files are missing is left out with a warning; the shared
        copy of the data has the pupil tracking and the odor rig file only for sub-134 ses-22, for example.
    """
    unknown_streams = set(streams) - set(OPTIONAL_STREAMS)
    if unknown_streams:
        raise ValueError(
            f"Unknown streams {sorted(unknown_streams)}; the optional streams are {list(OPTIONAL_STREAMS)}."
        )

    folder_path = Path(folder_path)
    behavior_file_path = folder_path / f"{scan_name}_beh_0.h5"
    odor_file_path = folder_path / f"{odor_recording_name}_0.h5"
    interfaces = dict()
    missing = []

    behavior_streams = {"rig_analog_inputs", "temperature", "behavior_videos", "pupil_tracking"} & set(streams)
    if behavior_streams and not behavior_file_path.exists():
        missing += [f"{stream} ({behavior_file_path.name})" for stream in sorted(behavior_streams)]
        behavior_streams = set()

    if "rig_analog_inputs" in behavior_streams:
        interfaces["RigAnalogInputs"] = Moss2026BehaviorAnalogInterface(file_path=behavior_file_path, verbose=verbose)
    if "temperature" in behavior_streams:
        interfaces["Temperature"] = Moss2026TemperatureInterface(file_path=behavior_file_path, verbose=verbose)
    if "behavior_videos" in behavior_streams:
        cameras = {
            "pupil_camera": (f"{scan_name}_beh.avi", "videotimestamps"),
            "posture_camera": (f"{scan_name}_beh_1.avi", "videotimestamps_posture"),
        }
        for metadata_key, (video_file_name, timestamps_dataset_name) in cameras.items():
            video_file_path = folder_path / video_file_name
            if not video_file_path.exists():
                missing.append(f"behavior_videos ({video_file_name})")
                continue
            interfaces[f"Video_{metadata_key}"] = Moss2026BehaviorCameraInterface(
                file_path=video_file_path,
                behavior_file_path=behavior_file_path,
                timestamps_dataset_name=timestamps_dataset_name,
                metadata_key=metadata_key,
                verbose=verbose,
            )
    if "pupil_tracking" in behavior_streams:
        tracking_file_paths = sorted((folder_path / f"{scan_name}_beh_tracking").glob("**/*DeepCut*.h5"))
        if tracking_file_paths:
            interfaces["PupilTracking"] = Moss2026PupilTrackingInterface(
                file_path=tracking_file_paths[0], behavior_file_path=behavior_file_path, verbose=verbose
            )
        else:
            missing.append(f"pupil_tracking ({scan_name}_beh_tracking/**/*DeepCut*.h5)")
    if "raw_respiration" in streams:
        if odor_file_path.exists():
            interfaces["RawRespiration"] = Moss2026RawRespirationInterface(file_path=odor_file_path, verbose=verbose)
        else:
            missing.append(f"raw_respiration ({odor_file_path.name})")

    if missing:
        warnings.warn(f"Streams left out of {scan_name}, their files are not in {folder_path}: {', '.join(missing)}.")
    return interfaces


def align_behavior_streams(
    interfaces: dict[str, BaseDataInterface], behavior_file_path: str | Path, odor_frame_times: np.ndarray
) -> None:
    """Move the behavior-clock interfaces onto the odor clock, matching the frames both rigs recorded."""
    behavior_interfaces = [interface for interface in interfaces.values() if hasattr(interface, "align_to_odor_clock")]
    if not behavior_interfaces:
        return
    slope, intercept = get_behavior_to_odor_clock_mapping(behavior_file_path, odor_frame_times)
    for interface in behavior_interfaces:
        interface.align_to_odor_clock(slope=slope, intercept=intercept)
