# Data organization

The conversion reads the lab's DataJoint database and the raw files of each scan. This page describes the experiment,
the tables and files the conversion uses, and the sessions of the dataset.

## The experiment

Thy1-GCaMP6f mice (line GP5.11; the Methods give JAX stock 025393, which is line GP5.17, see
[Data streams](data_streams.md#annotations)) with a cranial window over the olfactory bulbs are head-fixed, awake, on
a running wheel. A custom multi-channel olfactometer 6 cm in front of the mouse injects odors into a constant stream
of room air. A Thorlabs/Janelia 2p-RAM mesoscope, controlled with ScanImage, images GCaMP6f at 920 nm on the dorsal
surface of both olfactory bulbs in three tiled fields of view, at 5 µm per pixel and the fastest frame rate the scan
allows (15 to 18 Hz in the Methods of the paper). Custom LabVIEW software runs two rigs, each with its own clock:

- the odor rig delivers the odors and records the ScanImage frame trigger and a respiration sensor;
- the behavior rig records the wheel, the frame trigger, a few analog inputs, a temperature reading and two cameras.

The dataset has two protocols:

| Protocol | Sessions | Odors | Paper |
| --- | --- | --- | --- |
| block | 7 sessions of mice 134, 141, 148 and 149 | methyl salicylate, allyl sulfide, acetophenone and eugenol, 10% v/v in mineral oil; 5 s presentations, 10 per block, 55 s apart, 15 min between blocks; in some sessions also sequential pairs (5 s, 1 s gap, 5 s) | Moss et al. (2026) |
| random | 5 sessions of mice 124, 125, 126, 134 and 1716 | 11 odorants and mineral oil, recorded as "Empty", 1 s presentations in random order | Moss et al. (2026), Figure 6I: sub-125 ses-1, sub-126 ses-1, sub-134 ses-6 and sub-1716 ses-1 (its Table 1 matches only sub-126 ses-1 and sub-134 ses-6 by ROI count); Pirhayati, Smith et al. (2024): five sessions of 480 presentations, not named in the paper, a protocol that sub-125 ses-1, sub-126 ses-1 and sub-1716 ses-1 have |

The Methods of Moss et al. (2026) describe the block protocol, and a random-order protocol with 11 odors and mineral
oil. The Methods of Pirhayati, Smith et al. (2024) describe the random-order protocol with the odorants the database
records; Moss et al. (2026) names two of them differently (see [Data streams](data_streams.md#odor-delivery)).

## DataJoint tables

The conversion reads these tables. A session is one row of `odor.MesoMatch`, which pairs an odor recording
(`animal_id`, `odor_session`, `recording_idx`) with a mesoscope scan (`animal_id`, `session`, `scan_idx`).

| Schema | Table | Content |
| --- | --- | --- |
| `pipeline_odor` | `MesoMatch` | the sessions: odor recording and scan keys |
| `pipeline_odor` | `OdorSync` | `frame_times`: the time of each imaging frame on the odor clock |
| `pipeline_odor` | `OdorTrials` | one row per opening of one olfactometer channel, about 1 s, on the odor clock |
| `pipeline_odor` | `OdorConfig` | the odorant, concentration and solution date of each channel of a recording |
| `pipeline_odor` | `Respiration` | a respiration trace and its times, for few sessions |
| `pipeline_stimulus` | `BehaviorSync` | `frame_times`: the time of each imaging frame on the behavior clock |
| `pipeline_treadmill` | `Treadmill` | `treadmill_raw`, `treadmill_vel` and `treadmill_time` on the behavior clock |
| `common_mice` | `Mice` | date of birth and sex |
| `pipeline_meso` | `Segmentation`, `Segmentation.Mask` | the ROIs of each field: pixel indices and weights |
| `pipeline_meso` | `Fluorescence.Trace` | the fluorescence trace of each ROI |
| `pipeline_meso` | `SummaryImages.Average`, `SummaryImages.Correlation` | the average and correlation image of each field |

Notes on the tables:

- A key with several channels can occur in `OdorTrials`: two channels can be open at the same time, so one trial
  index does not mean one odorant.
- `Segmentation.Mask` stores the pixels of a mask as flat indices into the (rows, columns) summary image of its
  field, in column-major (Fortran) order. Only channel 1 is segmented. The glomerular ROIs were drawn by hand
  (Methods of the paper), and the lab's tutorial notes that the weights carry no information for such masks.
- `Fluorescence.Trace` holds the fluorescence extracted from each ROI, before the dF/F and median filter that the
  paper's analysis applies.
- `field` numbers the fields of a scan from 1, in the order of the ScanImage ROIs from the top of the page.

## Raw files of a scan

The files of a scan are in its folder, `scan_path` of `experiment.Session`, which for sub-134 ses-22 ends in
`2022-07-21_12-09-48`. The conversion finds the folder on the computer running it with the lab's `pipeline` package
(`experiment.Scan.local_filenames_as_wildcard`), or takes it as `scan_folder_path`. The odor rig files are read from
the same folder. Their names start with the scan name,
`<animal_id>_<session>_<scan_idx>` with the scan index on 5 digits (`134_22_00002`):

```text
<scan folder>/
├── <scan>_<part>.tif, or <scan>.tif          ScanImage mesoscope recording, in one or several files
├── <scan>_beh_0.h5, <scan>_beh_1.h5, ...     behavior rig, one HDF5 file in parts of 2 GiB
├── <scan>_beh.avi                            pupil camera, 1936 x 1216, MJPG, 20 fps
├── <scan>_beh_1.avi                          posture camera, 427 x 320, MJPG, 20 fps
├── <scan>_beh_tracking/compressed_cropped/
│   └── <scan>_beh_compressed_croppedDeepCut_*.h5     DeepLabCut eyelid and pupil keypoints
├── <scan>_beh_wh.bin, _beh_pd.bin, _beh_im.bin, _beh_im_1.bin, _beh_vid.bin, _beh_vid_1.bin
│                                             raw LabVIEW streams of the behavior rig (not read)
├── <scan>_IntegrationRois_<scan_idx>.csv     ScanImage integration ROIs (not read)
├── m<animal_id>_<odor_session>_0.h5          odor rig waveforms
└── m<animal_id>_<odor_session>_D_0.h5        odor rig valve pattern (not read)
```

### ScanImage files

Each page of the TIFF files holds the three fields of one frame, stacked along the slow scan axis with fly-back lines
between them. In sub-134 ses-22 a page has 1300 lines: three fields of 400 lines and two gaps of 50 lines. The
conversion reads each field with `ScanImageMultiROIImagingExtractor` of roiextractors, which takes the lines and the
position of each field from the ROI metadata of the TIFF header.

![One page of sub-134 ses-22, shown with the slow scan axis horizontal: three fields of 400 lines, separated by two fly-back gaps of 50 lines.](images/raw_scanimage_page.png)

### Behavior rig file

`<scan>_beh_0.h5` is one HDF5 file written in parts of 2 GiB (`_beh_0.h5`, `_beh_1.h5`, ...), which h5py opens
together with the family driver. Every stream carries the value of the rig's 10 MHz counter, which wraps at 2^32
(about every 429 s).

| Dataset | Rows | Rate |
| --- | --- | --- |
| `Analog Signals` | the channels of the `AS_channelNames` attribute: `Photodiode`, `ScanImageFrameSync`, `LaserPower`, `AudioStimWindow` (missing in sub-1716 ses-1), then the counter `Time` | 10 kHz, written in packets of 2000 samples with one counter value per packet |
| `Wheel` | position (encoder count), counter, wall-clock time | 100 Hz |
| `Temperature` | value, counter | 5 Hz |
| `videotimestamps` | counter, wall-clock time of each frame of `_beh.avi` | 20 Hz |
| `videotimestamps_posture` | counter, wall-clock time of each frame of `_beh_1.avi` | 20 Hz |

The datasets `Audio Signals`, `framenum_ts`, `trialnum_ts` and `vidoetimestamps_hdmi` are empty. The cameras are
named by what their files show: DeepLabCut tracked the eyelid and pupil on the video of `_beh.avi`, and the rig names
the timestamps of `_beh_1.avi` "posture". In sub-1716 ses-1
`videotimestamps` is empty and the folder has only `_beh_1.avi`.

The `.bin` files are the raw streams that LabVIEW wrote before the HDF5 file. `_beh_wh.bin` and `_beh_im*.bin` hold
the same values as `Wheel` and the camera timestamps. `_beh_pd.bin` holds the analog inputs from the second packet on,
and a sixth, unlabeled channel that the HDF5 file does not have. In sub-125 ses-1 and sub-148 ses-3 the `.bin` files
continue after the end of the HDF5 file, by about 410 s and 175 s, and each video has one frame more than the HDF5
file has frame times. The conversion takes the time of that frame from `_beh_im.bin` or `_beh_im_1.bin`
(`read_camera_times`), after checking that the file starts with the frame times of the HDF5 file. `_beh_vid*.bin` are
NI-Vision image dumps.

### Odor rig files

`m<animal_id>_<odor_session>_0.h5`, also in parts of 2 GiB, holds the dataset `waveform` at 5 kHz: the channels of the
`channels Description` attribute (`USBFrameSync`, the ScanImage frame trigger, and `USBRespiration`), then the counter
and the wall-clock time. The counter is written once per packet of 100 samples. It is the odor clock: in sub-134
ses-22, its value in seconds at the frame triggers matches `OdorSync` within 2 ms.

`m<animal_id>_<odor_session>_D_0.h5` holds the valve pattern of the olfactometer (`Digital Pattern`): one row per
valve change, with the channel mask (`2**(channel - 1)`, or 0 for closed) and the counter. In sub-134 ses-22 its
openings match those of `OdorTrials` within 6 ms.

## Sessions

The 12 sessions of the dataset. The folder is the name of the scan folder in the copy of the data the lab shared with
CatalystNeuro, which renamed all folders but one to `<animal_id>_<session>_<scan_idx>`. The paper dataset is the
dataset of Table 1 of Moss et al. (2026) with the same number of ROIs.

| Session | Scan | Folder in the shared copy | Protocol | Frames | Paper dataset (ROIs) |
| --- | --- | --- | --- | ---: | --- |
| sub-124 ses-3 | 124_3_00001 | `124_3_1` | random | 73,610 | |
| sub-125 ses-1 | 125_1_00001 | `125_1_1` | random | 147,000 | |
| sub-126 ses-1 | 126_1_00001 | `126_1_1` | random | 133,000 | m7 s1 (323) |
| sub-134 ses-6 | 134_6_00001 | `134_6_1` | random | 75,000 | m8 s1 (306) |
| sub-134 ses-22 | 134_22_00002 | `2022-07-21_12-09-48` | block | 182,000 | m1 s1 (73) |
| sub-141 ses-1 | 141_1_00001 | `141_1_1` | block | 150,000 | m2 s1 (210) |
| sub-141 ses-5 | 141_5_00001 | `141_5_1` | block | 147,000 | m2 s2 (153) |
| sub-141 ses-8 | 141_8_00001 | `141_8_1` | block | 167,000 | m2 s3 (198) |
| sub-148 ses-2 | 148_2_00001 | `148_2_1` | block | 165,000 | m3 s1 (286) |
| sub-148 ses-3 | 148_3_00001 | `148_3_1` | block | 160,000 | m4 s2 (318) |
| sub-149 ses-1 | 149_1_00002 | `149_1_2` | block | 155,000 | m4 s1 (219) |
| sub-1716 ses-1 | 1716_1_00001 | `1716_1_1` | random | 140,000 | |

- Table 1 of the paper puts the 318-ROI dataset under mouse 4 with the 219-ROI one (sub-149); the lab's records put
  it under mouse 148.
- The shared copy has the odor rig files and the pupil tracking only for sub-134 ses-22.
- The TIFF files of sub-1716 ses-1 save two channels, the others one. The conversion reads the channel that
  `meso.Segmentation` segmented, channel 1; its mean image matches the average image of the pipeline (r = 0.88 on
  the first 100 frames of FOV1, against 0.20 for channel 2).
- In sub-134 ses-22, sub-141 ses-5 and sub-141 ses-8, two channels were active during the scan and only channel 1
  was saved.
