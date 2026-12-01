# Converting sessions

A session is one row of `odor.MesoMatch`, an odor recording paired with a mesoscope scan, and becomes one NWB file,
`sub-<animal_id>_ses-<session>.nwb`. Sessions are converted with the scripts of the package (see the
[README](../../../../README.md#installation) to install it). Run them from the conda environment of the package:

```bash
conda activate reimer_arenkiel_lab_to_nwb_env
```

## Before converting

The conversion needs:

- The connection to the lab's DataJoint database, in the environment (`DJ_HOST`, `DJ_USER`, `DJ_PASS`) or in a
  `dj_local_conf.json` outside the repository.
- The raw files of each scan. By default the folder of a scan is the one the lab's `pipeline` package gives
  (`experiment.Scan.local_filenames_as_wildcard`), so the package must be importable, as it is on the lab's analysis
  computers. Without it, pass `scan_folder_path` to `session_to_nwb`.
- An entry for the session under `Sessions` in `moss_2026_metadata.yaml` (see [Metadata](metadata.md)).

Each script has an `if __name__ == "__main__":` block at the bottom with a placeholder output folder. Edit it, then run
the file. Keep the output folder on the same drive as the raw files when converting the videos: the NWB files link
them by a path relative to the file, which is not possible across drives.

## Choosing the streams

Every file has the streams of the paper (see [Data streams](data_streams.md#streams)). The other recorded streams
are converted only when their names are listed in `streams`:

| Name | Stream |
| --- | --- |
| `rig_analog_inputs` | Photodiode, LaserPower and AudioStimWindow of the behavior rig |
| `temperature` | temperature reading of the behavior rig |
| `behavior_videos` | the pupil and posture cameras, as external video files |
| `pupil_tracking` | DeepLabCut eyelid and pupil keypoints |
| `raw_respiration` | the odor rig's respiration sensor signal |

`streams=[]` converts none of them; `streams=list(OPTIONAL_STREAMS)` (from `optional_streams.py`) converts all.

## 1. Convert one session as a stub

In `moss_2026_convert_session.py`, set `output_dir_path`, the session (`animal_id` and `session`) and `streams`, and
run:

```bash
python src/reimer_arenkiel_lab_to_nwb/moss_2026/moss_2026_convert_session.py
```

The `__main__` block converts with `stub_test=True`: the file holds the first 100 frames of each field, the first
1,000 samples of the wheel and respiration, 100,000 samples of each analog input, 50,000 of the raw respiration and
100 of the temperature, and is written to `<output folder>/nwb_stub/` (an existing stub is replaced). The
segmentation, the trials, the videos and the pupil tracking are written in full. It is a quick way to check the
metadata after a change; open it as shown in [NWB file structure](nwb_file_structure.md).

## 2. Convert all sessions

In `moss_2026_convert_all_sessions.py`, set `output_dir_path` and `streams`, and run:

```bash
python src/reimer_arenkiel_lab_to_nwb/moss_2026/moss_2026_convert_all_sessions.py
```

This converts every session of `odor.MesoMatch`. A session whose NWB file exists is skipped unless `overwrite=True`,
so running it again after new recordings converts only the new sessions. A session that fails does not stop the
others: its key and traceback are written to `<output folder>/exceptions/ERROR_sub-<animal_id>_ses-<session>.txt`.
See [Troubleshooting](troubleshooting.md).

Then NWB Inspector, with the DANDI configuration, checks the files written by the run and saves its report as
`inspector_report.txt` next to them. A file with `CRITICAL` messages cannot be uploaded to DANDI.

## Output folder

```text
<output folder>/
├── sub-134_ses-22.nwb
├── ...
├── inspector_report.txt
├── nwb_stub/                 stub files
└── exceptions/               one file per failed session
```

## Converting from Python

```python
from reimer_arenkiel_lab_to_nwb.moss_2026.datajoint_reader import get_session_keys
from reimer_arenkiel_lab_to_nwb.moss_2026.moss_2026_convert_all_sessions import convert_all_sessions
from reimer_arenkiel_lab_to_nwb.moss_2026.moss_2026_convert_session import session_to_nwb
from reimer_arenkiel_lab_to_nwb.moss_2026.optional_streams import OPTIONAL_STREAMS

# One session, with the raw files in a given folder
key = next(key for key in get_session_keys() if key["animal_id"] == 134 and key["session"] == 22)
session_to_nwb(
    key=key,
    output_dir_path="<output folder>",
    scan_folder_path="<folder of the scan>",
    streams=["behavior_videos", "pupil_tracking"],
    stub_test=True,
    overwrite=True,
)

# One block-protocol session, with the dF/F (and the PID, for mouse 141) of the deposit of Moss et al. (2026)
key = next(key for key in get_session_keys() if key["animal_id"] == 141 and key["session"] == 8)
session_to_nwb(
    key=key,
    output_dir_path="<output folder>",
    figshare_dataset_folder_path="<deposit folder>/Figure 6/m141_8_1_dataset",
)

# All sessions, with every optional stream
convert_all_sessions(output_dir_path="<output folder>", streams=list(OPTIONAL_STREAMS))
```

`write_session` in `moss_2026_convert_session.py` writes a file from a `SessionData` and the folder of the scan,
without the database: build the `SessionData` from another source to convert a session that is not in DataJoint.
Its `df_over_f` argument takes the dF/F of the session, for example from `read_figshare_dff` (see
[Data streams](data_streams.md#dff) for the folders of the deposit).
