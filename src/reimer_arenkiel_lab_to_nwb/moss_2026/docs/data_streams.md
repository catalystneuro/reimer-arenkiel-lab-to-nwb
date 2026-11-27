# Data streams

This page lists each data stream of a session, where it comes from and how it is written, and how the clocks of the
two rigs are put on one time axis. For the tables and files themselves, see [Data organization](data_organization.md).

## Streams

The first group is what Moss et al. (2026) analyses or describes as part of the setup. `session_to_nwb` in
`moss_2026_convert_session.py` writes these streams.

| Stream | NWB object | Written by | Source |
| --- | --- | --- | --- |
| raw imaging, one series per field | `acquisition/two_photon_series_FOV<n>_channel1` | `Moss2026MesoscopeImagingInterface` | ScanImage TIFF files |
| ROIs | `processing/ophys/image_segmentation/plane_segmentation_FOV<n>_channel1` | `add_plane_segmentation` | `meso.Segmentation.Mask` |
| fluorescence traces | `processing/ophys/fluorescence/fluorescence_FOV<n>_channel1` | `add_fluorescence` | `meso.Fluorescence.Trace` |
| average and correlation images | `processing/ophys/average_images`, `processing/ophys/correlation_images` | `add_summary_images` | `meso.SummaryImages` |
| odor presentations | `trials` | `add_odor_trials` | `odor.OdorTrials`, `odor.OdorConfig` |
| valve openings | `intervals/odor_valve_openings` | `add_odor_trials` | `odor.OdorTrials`, `odor.OdorConfig` |
| wheel position | `acquisition/treadmill_position` | `add_treadmill` | `treadmill.Treadmill` |
| wheel velocity | `processing/behavior/treadmill_velocity` | `add_treadmill` | `treadmill.Treadmill` |
| respiration, when the table has it | `acquisition/respiration` | `add_respiration` | `odor.Respiration` |
| subject | `general/subject` | `add_subject` | `common_mice.Mice` and `Subjects` in `moss_2026_metadata.yaml` |
| PID, not available | `acquisition/photoionization_detector` | `Moss2026PIDInterface` | the lab's PID recordings |

The functions `add_*` are in `datajoint_utils.py`, and the interfaces in `interfaces/`.

The rigs also recorded streams that the paper does not use. Each can be switched on or off by its name in
`OPTIONAL_STREAMS` (`optional_streams.py`):

| Name | NWB object | Interface | Source |
| --- | --- | --- | --- |
| `rig_analog_inputs` | `acquisition/behavior_rig_Photodiode`, `behavior_rig_LaserPower`, `behavior_rig_AudioStimWindow` | `Moss2026BehaviorAnalogInterface` | behavior file, `Analog Signals` |
| `temperature` | `acquisition/behavior_rig_temperature` | `Moss2026TemperatureInterface` | behavior file, `Temperature` |
| `behavior_videos` | `acquisition/video_pupil_camera`, `acquisition/video_posture_camera` | `Moss2026BehaviorCameraInterface` | `_beh.avi`, `_beh_1.avi` and their timestamps |
| `pupil_tracking` | `processing/behavior/pupil_tracking` | `Moss2026PupilTrackingInterface` | DeepLabCut output |
| `raw_respiration` | `acquisition/raw_respiration` | `Moss2026RawRespirationInterface` | odor rig file, `USBRespiration` |

`get_optional_stream_interfaces` builds the interfaces of the requested streams from the folder of a scan. A requested
stream whose files are not in the folder is left out with a warning. `align_behavior_streams` moves the behavior rig
streams to the odor clock. The session conversion does not add the optional streams; to write them, add their
interfaces to a `ConverterPipe`:

```python
from neuroconv import ConverterPipe

from reimer_arenkiel_lab_to_nwb.moss_2026.datajoint_utils import get_frame_times
from reimer_arenkiel_lab_to_nwb.moss_2026.optional_streams import (
    OPTIONAL_STREAMS,
    align_behavior_streams,
    get_optional_stream_interfaces,
)

interfaces = get_optional_stream_interfaces(
    folder_path="<scan folder>",
    scan_name="134_22_00002",
    odor_recording_name="m134_32",
    streams=list(OPTIONAL_STREAMS),
)
align_behavior_streams(interfaces, "<scan folder>/134_22_00002_beh_0.h5", odor_frame_times=get_frame_times(key))
converter = ConverterPipe(data_interfaces=interfaces)
```

## Raw imaging

`Moss2026MesoscopeImagingInterface` reads one field of the ScanImage recording with
`ScanImageMultiROIImagingExtractor`, which takes the lines of the field and its position from the ROI metadata of the
TIFF header, so the fly-back lines between fields are left out. The imaging plane of each field gets its pixel size,
the position of its corner and its field of view from the same metadata. The frames are stored as (frames, columns,
rows).

The frames take the times of `odor.OdorSync`. The session start time is the wall-clock time of the first frame in the
ScanImage header, minus the time of that frame on the odor clock, in America/Chicago.

## Segmentation and fluorescence

The masks of `meso.Segmentation.Mask` are flat indices into the (rows, columns) summary image of their field, in
column-major order. They are written as pixel masks with x the column and y the row, so that they lie on the frames
and the summary images, which are stored in (columns, rows) order. `moss_2026_check_nwbfile.py` checks this: the
average image matches the mean of the first raw frames at a row offset of 0.

The traces of `meso.Fluorescence.Trace` are written as they are stored: fluorescence extracted from each ROI, not
converted to dF/F, filtered or normalized. The paper's analysis converts them to dF/F and median filters them. When
the raw imaging of a field has a time for every trace sample, the traces link to its timestamps.

## Odor delivery

`odor.OdorTrials` holds one row per opening of one olfactometer channel, about 1 s long, and `odor.OdorConfig` the
odorant, concentration and solution date of each channel. A 5 s presentation is five consecutive openings of one
channel, a few milliseconds apart.

- `intervals/odor_valve_openings` holds every opening, with its channel, odorant, concentration and solution date.
- `trials` holds the presentations: consecutive openings of the same channel, each starting within 0.1 s of the end
  of the previous one, merged by `group_valve_openings` in `odor_trials.py`. Two channels can be open at the same
  time, so presentations can overlap.

Odorant names are written in lower case, with "2-methypyrazine" corrected to "2-methylpyrazine"
(`normalize_odorant_name`). `odor.OdorConfig` does not record the unit of the concentration and stores it with two
decimals. The Methods give the block-protocol odors as 10% by volume in mineral oil, which matches the 0.1 stored for
those sessions.

Known differences in the source:

- Channel 1 is "Empty". `add_odor_trials` joins `OdorTrials` with `OdorConfig`, so the openings of a channel that
  `OdorConfig` does not list are left out. In the published files of sub-134 ses-22 and sub-141 ses-1 the 9,400
  openings of channel 1 are missing, while the other block sessions have them.
- In the random-order sessions sub-124 ses-3, sub-125 ses-1 and sub-126 ses-1, 2-ethylphenol and anisaldehyde have a
  concentration of 0.0, which with two decimals may stand for a value below 0.005. The database lists 2-ethylphenol
  and anisaldehyde where the Methods name 2-ethylpyrazine and isoamyl acetate.
- In sub-141 ses-5 the Empty channel has a concentration of 0.1.

## Wheel

`treadmill.Treadmill` gives the wheel position (`treadmill_raw`) and velocity (`treadmill_vel`) on the behavior clock.
In the published files the position equals the `Wheel` encoder count of the behavior file minus its first value, with
the wraps of the count at 2^32 removed.
`add_treadmill` writes the comment of each column, from the table definition, into the description of the series. The
unit is "n.a." until the comments are read from the database.

## PID

The paper verified the timing of odor onset and offset with a photoionization detector (200B miniPID, Aurora
Scientific) next to the mouse's nostril (Figure S2). The recordings are not in the data shared for this conversion.
`Moss2026PIDInterface` takes the signal and its times as arrays and adds the detector as a device, so that a function
reading the lab's files can feed it once they are available.

## Clocks and alignment

Every series of a file is on the odor clock, the clock of the odor rig. The times of `odor.OdorSync`,
`odor.OdorTrials` and `odor.Respiration` are on it already.

Both rigs stamp their samples with a 10 MHz counter that wraps at 2^32, about every 429 s. `clocks.py` converts
counter values to seconds (`counter_to_seconds`), adding a period at every wrap. When a rig writes its samples in
packets with one counter value per packet, `get_packet_sampling` fits a line to the packet stamps, which jitter by tens
of milliseconds, to get the time of the first sample and the sampling rate. The fitted rate can differ from the
nominal one: the odor rig's nominal 5 kHz is 4999.83 Hz in sub-134 ses-22.

Both rigs record the ScanImage frame trigger, which links their clocks:

- The wheel (`add_treadmill`) is moved to the odor clock by linear interpolation between the frame times of
  `stimulus.BehaviorSync` and `odor.OdorSync`, extrapolated before the first and after the last frame.
- The optional behavior rig streams (`align_behavior_streams`) are moved by one line fitted to the rising edges of
  `ScanImageFrameSync` in the behavior file against the frame times of the odor clock (`fit_clock_mapping`). If one
  rig recorded a trigger more at the end, as in sub-124 ses-3, the first frames of the shorter list are matched. The
  fit stops the conversion if the residual exceeds 10 ms. In sub-134 ses-22 the slope differs from 1 by 3 in 10^9 and
  the largest residual is 3.6 ms.
- The raw respiration needs no alignment: its counter is the odor clock.

In all 12 sessions, the published wheel times agree with the `Wheel` counter mapped by the frame triggers within
3.5 ms during the imaging.

## Not converted

- The sixth, unlabeled analog channel of `_beh_pd.bin`, which the HDF5 file does not have.
- The `.bin` files: the raw LabVIEW streams, which hold the same samples as the HDF5 file (see
  [Data organization](data_organization.md#behavior-rig-file)).
- The frame trigger channels (`ScanImageFrameSync`, `USBFrameSync`): used only to align the clocks.
- `_IntegrationRois_*.csv`, the valve pattern file (`m*_D_0.h5`, whose openings are in `odor.OdorTrials`) and the
  DeepLabCut metadata pickle.
