"""Read the dF/F of a block-protocol session from the code and data deposit of Moss et al. (2026).

The deposit (Figshare, doi:10.6084/m9.figshare.31435543) has one folder per session under "Figure 6", named
``m<animal_id>_<session>_<scan_idx>_dataset``. Its ``glomData2.mat`` holds a struct ``dataset`` with the session key
(animal_id, session, scan_idx), the frame times (times) and the dF/F of every glomerulus (df_f, frames x glomeruli, in
the ROI order of the segmentation, FOV1 then FOV2 then FOV3). The deposit has it for the block-protocol sessions only.
"""

from pathlib import Path

import numpy as np
from scipy.io import loadmat

DATASET_FILE_NAME = "glomData2.mat"

# The frame times of the deposit are those of the session plus a constant, which varies by up to 4 ms within a session.
MAX_CLOCK_SHIFT_SPREAD = 0.01


def read_figshare_dff(
    dataset_folder_path: str | Path,
    animal_id: int,
    session: int,
    scan_idx: int,
    frame_times: np.ndarray,
    num_rois: int,
) -> np.ndarray:
    """The dF/F of the session, (frames, ROIs), from one dataset folder of the deposit.

    The folder is checked by the session key stored in the file, not by its name: the folder of sub-148 ses-3 is
    named ``m149_3_1_dataset``, and its file gives animal 148, session 3, scan 1.

    Parameters
    ----------
    dataset_folder_path : str or Path
        The folder of the session in the deposit, for example ``Figure 6/m141_8_1_dataset``.
    animal_id, session, scan_idx : int
        The key of the session being converted.
    frame_times : np.ndarray
        The time of each imaging frame of the session. The deposit's frame times must match its first frames up to a
        constant.
    num_rois : int
        The number of ROIs of the session, all fields together.

    Returns
    -------
    np.ndarray
        float32, one row per frame of the session and one column per ROI.
    """
    file_path = Path(dataset_folder_path) / DATASET_FILE_NAME
    dataset = loadmat(file_path, squeeze_me=True, struct_as_record=False, variable_names=["dataset"])["dataset"]

    file_key = (int(dataset.animal_id), int(dataset.session), int(dataset.scan_idx))
    session_key = (animal_id, session, scan_idx)
    if file_key != session_key:
        raise ValueError(
            f"{file_path} holds animal {file_key[0]}, session {file_key[1]}, scan {file_key[2]}, not "
            f"animal {session_key[0]}, session {session_key[1]}, scan {session_key[2]}."
        )

    df_over_f = np.asarray(dataset.df_f, dtype="float32")
    times = np.asarray(dataset.times, dtype="float64").ravel()
    frame_times = np.asarray(frame_times, dtype="float64")
    if len(df_over_f) != len(times) or len(times) > len(frame_times):
        raise ValueError(
            f"{file_path} has {len(df_over_f)} frames of dF/F and {len(times)} frame times, but the session has "
            f"{len(frame_times)} frame times."
        )
    clock_shift = times - frame_times[: len(times)]
    if np.ptp(clock_shift) > MAX_CLOCK_SHIFT_SPREAD:
        raise ValueError(
            f"The frame times of {file_path} differ from those of the session by {clock_shift.min():.3f} to "
            f"{clock_shift.max():.3f} s, not by a constant."
        )
    if df_over_f.shape[1] != num_rois:
        raise ValueError(f"{file_path} has dF/F of {df_over_f.shape[1]} ROIs, but the session has {num_rois}.")
    return df_over_f
