# Data streams

This page lists each data stream of a session, where it comes from and how it is written, and how the clocks of the
two rigs are put on one time axis. For the tables and files themselves, see [Data organization](data_organization.md).

## How a session is put together

The conversion has two halves:

- A reader gathers what the lab's pipeline computed into a `SessionData` (`session_data.py`): frame times, subject,
  valve openings, the segmentation of each field, wheel and respiration, all with times on the odor clock.
  `read_session` in `datajoint_reader.py` reads it from the DataJoint database.
- `write_session` in `moss_2026_convert_session.py` writes a `SessionData`, with the raw files of the scan, to an NWB
  file. Each stream is added by one data interface (in `interfaces/`).

`session_to_nwb` runs both for a key of `odor.MesoMatch`.

## Streams

The first group is what Moss et al. (2026) analyses or describes as part of the setup. Every file has them.

| Stream | NWB object | Interface | Source |
| --- | --- | --- | --- |
| raw imaging, one series per field | `acquisition/two_photon_series_FOV<n>_channel1` | `Moss2026MesoscopeImagingInterface` | ScanImage TIFF files |
| ROIs | `processing/ophys/image_segmentation/plane_segmentation_FOV<n>_channel1` | `Moss2026SegmentationInterface` | `meso.Segmentation.Mask` |
| fluorescence traces | `processing/ophys/fluorescence/fluorescence_FOV<n>_channel1` | `Moss2026SegmentationInterface` | `meso.Fluorescence.Trace` |
| average and correlation images | `processing/ophys/average_images`, `processing/ophys/correlation_images` | `Moss2026SegmentationInterface` | `meso.SummaryImages` |
| motion correction shifts | `processing/ophys/motion_correction_shifts_FOV<n>` | `Moss2026SegmentationInterface` | `meso.MotionCorrection` |
| odor presentations | `trials` | `Moss2026OdorTrialsInterface` | `odor.OdorTrials`, `odor.OdorConfig` |
| valve openings | `intervals/odor_valve_openings` | `Moss2026OdorTrialsInterface` | `odor.OdorTrials`, `odor.OdorConfig` |
| wheel position | `acquisition/treadmill_position` | `Moss2026TreadmillInterface` | `treadmill.Treadmill` |
| wheel velocity | `processing/behavior/treadmill_velocity` | `Moss2026TreadmillInterface` | `treadmill.Treadmill` |
| respiration, when the table has it | `acquisition/respiration` | `Moss2026RespirationInterface` | `odor.Respiration` |
| subject | `general/subject` | metadata | `common_mice.Mice` and `Subjects` in `moss_2026_metadata.yaml` |
| PID, the sessions of mouse 141 | `acquisition/photoionization_detector` | `Moss2026PIDInterface` | the code and data deposit of Moss et al. (2026), read by `read_figshare_pid` |
| dF/F of the block-protocol sessions, when given | `processing/ophys/df_over_f/df_over_f_FOV<n>_channel1` | `Moss2026DfOverFInterface` | the code and data deposit of Moss et al. (2026), read by `read_figshare_dff` |

The rigs also recorded streams that the paper does not use. Each is converted only when its name is passed in the
`streams` argument of `session_to_nwb`, `write_session` or `convert_all_sessions` (see
[Converting sessions](converting_sessions.md)). The names are those of `OPTIONAL_STREAMS` in `optional_streams.py`:

| Name | NWB object | Interface | Source |
| --- | --- | --- | --- |
| `rig_analog_inputs` | `acquisition/behavior_rig_Photodiode`, `behavior_rig_LaserPower`, `behavior_rig_AudioStimWindow` | `Moss2026BehaviorAnalogInterface` | behavior file, `Analog Signals` |
| `temperature` | `acquisition/behavior_rig_temperature` | `Moss2026TemperatureInterface` | behavior file, `Temperature` |
| `behavior_videos` | `acquisition/video_pupil_camera`, `acquisition/video_posture_camera` | `Moss2026BehaviorCameraInterface` | `_beh.avi`, `_beh_1.avi` and their timestamps |
| `pupil_tracking` | `processing/behavior/pupil_tracking` | `Moss2026PupilTrackingInterface` | DeepLabCut output |
| `raw_respiration` | `acquisition/raw_respiration` | `Moss2026RawRespirationInterface` | odor rig file, `USBRespiration` |

A requested stream whose files are not in the folder of the scan is left out with a warning.

## Raw imaging

`Moss2026MesoscopeImagingInterface` reads one field of the ScanImage recording with
`ScanImageMultiROIImagingExtractor`, which takes the lines of the field and its position from the ROI metadata of the
TIFF header, so the fly-back lines between fields are left out. The imaging plane of each field gets its pixel size,
the position of its corner and its field of view from the same metadata. The frames are stored as (frames, columns,
rows).

The frames take the times of `odor.OdorSync`. A TIFF file with more frames than `OdorSync` has times stops the
conversion. The session start time is the wall-clock time of the first frame in the ScanImage header, minus the time
of that frame on the odor clock, in America/Chicago.

## Segmentation and fluorescence

The masks of `meso.Segmentation.Mask` are flat indices into the (rows, columns) summary image of their field, in
column-major order. `read_field` converts them to pixel masks with x the column and y the row, and transposes the
summary images, so that masks and images are in the axis order of the frames, (columns, rows).

The raw imaging is written as ScanImage recorded it, without motion correction, while the summary images and the
ROIs come from the lab's pipeline. Over a session the raw frames can therefore move against the ROIs. Measured in 20
windows of 100 frames across the recording, by the shift at which the mean of the window best matches the average
image:

| Session | Shift of the raw frames against the average image |
| --- | --- |
| sub-134 ses-22 | up to 1.7 columns at the start and 2 rows at the end, near 0 in the middle; the three fields move together |
| sub-148 ses-3 | within 0.3 pixels, and up to 0.8 columns in a few windows of FOV3 |
| sub-126 ses-1 | 0.1 to 0.6 columns in FOV1 and FOV2 throughout, near 0 in FOV3 |

A pixel is about 5 µm. A shift that changes over the session is the motion of the brain, not an offset of the
conversion, which cuts each field from the page at whole pixels. To overlay the ROIs on raw frames, register the frames
to the average image first.

`processing/ophys/motion_correction_shifts_FOV<n>` holds the rigid shift of each frame that the lab's pipeline
computed against a template of the field (`x_shifts` and `y_shifts` of `meso.MotionCorrection`), in pixels, with x in
column 0 and y in column 1. The pipeline computes them once per field, on its correction channel. The shifts of
frames that were outliers are already corrected in the table, and the description of the series gives their number.
The raw imaging in the file is not corrected with them.

The traces of `meso.Fluorescence.Trace` are written as they are stored: fluorescence extracted from each ROI, not
converted to dF/F, filtered or normalized. The paper's analysis converts them to dF/F and median filters them. When
the raw imaging of a field has a time for every trace sample, the traces link to its timestamps.

## dF/F

The figures of Moss et al. (2026) on the block protocol start from a dF/F of each glomerulus over the whole session,
which the paper's code and data deposit on Figshare
([doi:10.6084/m9.figshare.31435543](https://doi.org/10.6084/m9.figshare.31435543)) holds for six of the seven
block-protocol sessions. Each is in `Figure 6/m<animal_id>_<session>_<scan_idx>_dataset/glomData2.mat`, in the struct
`dataset` (fields `animal_id`, `session`, `scan_idx`, `times` and `df_f`, frames x glomeruli):

| Session | Folder of the deposit |
| --- | --- |
| sub-141 ses-1 | `m141_1_1_dataset` |
| sub-141 ses-5 | `m141_5_1_dataset` |
| sub-141 ses-8 | `m141_8_1_dataset` |
| sub-148 ses-2 | `m148_2_1_dataset` |
| sub-148 ses-3 | `m149_3_1_dataset`; its `dataset` gives animal 148, session 3, scan 1 |
| sub-149 ses-1 | `m149_1_2_dataset` |

sub-134 ses-22 has none. For the random-order sessions the deposit holds the z-score of the fluorescence over the
session, which the files already allow to compute.

`read_figshare_dff` in `figshare_reader.py` reads `df_f` and checks the session key of the file (not the folder
name), that its frame times are those of the session plus a constant (to within 10 ms), and its number of ROIs. The
columns are the ROIs in the order of the segmentation, FOV1 then FOV2 then FOV3: in every session each column
correlates best with the fluorescence of its own ROI, frame to frame. `Moss2026DfOverFInterface` splits the columns by
field and writes one series per field in `processing/ophys/df_over_f`, with the timestamps of the fluorescence.

The paper says the traces were converted to dF/F and median filtered, without the baseline or the filter. The
deposited values are not a ratio to a positive baseline: they go below -1, and their 1st to 99th percentiles span
about -1,000 to 1,200 in sub-149 ses-1 and -12,000 to 14,000 in sub-141 ses-5.

## Odor delivery

`odor.OdorTrials` holds one row per opening of one olfactometer channel, about 1 s long, and `odor.OdorConfig` the
odorant, concentration and solution date of each channel. A 5 s presentation is five consecutive openings of one
channel, a few milliseconds apart.

- `intervals/odor_valve_openings` holds every opening, with its channel, odorant, concentration and solution date.
- `trials` holds the presentations: consecutive openings of the same channel, each starting within 0.1 s of the end
  of the previous one, merged by `group_valve_openings` in `odor_trials.py`. Two channels can be open at the same
  time, so presentations can overlap.

The channel without odorant has a different role in each protocol:

- In the block protocol it is channel 1, and it carries the air stream whenever no odor channel is open. In the valve
  pattern file of sub-134 ses-22 one channel is open at a time, with switches about 4 ms apart, and channel 1 is
  open for 9,400 openings, 9,433 s of the 9,972 s session; 99 of the 100 odor presentations start right after an
  opening of channel 1, and all 100 end right before one. Its rows in
  `trials` are therefore the intervals between odor presentations, not stimuli.
- In the random-order protocol it holds mineral oil, the solvent of the odorants, and is presented like them, 1 s at a
  time in random order, as the control: the Methods describe this protocol as "11 different odors and mineral oil".
  `odor.OdorConfig` records it as "Empty" with a concentration of 0.0; the files write it as "mineral oil".

`read_session` left-joins `OdorTrials` with `OdorConfig`, so the openings of a channel that `OdorConfig` does not list
are kept, with a NaN concentration and an empty solution date, and a warning names the channel. In the block
protocol an unlisted channel 1 is the empty channel and gets the odorant "empty"; any other unlisted channel gets
"unconfigured channel" (`get_odorant` in `odor_trials.py`). The first published version, made with an inner join,
has no openings of channel 1 in sub-134 ses-22 and sub-141 ses-1, while the valve pattern file of sub-134 ses-22
has 9,400, as many as the Empty rows of the five other block sessions: `OdorConfig` does not list channel 1 for
these two recordings.

Odorant names are written in lower case, with "2-methypyrazine" corrected to "2-methylpyrazine"
(`normalize_odorant_name`). `odor.OdorConfig` does not record the unit of the concentration and stores it with two
decimals. The Methods give the block-protocol odors as 10% by volume in mineral oil, which matches the 0.1 stored for
those sessions.

Known differences in the source:

- In the random-order sessions sub-124 ses-3, sub-125 ses-1 and sub-126 ses-1, 2-ethylphenol and anisaldehyde have a
  concentration of 0.0, which with two decimals may stand for a value below 0.005. The database lists 2-ethylphenol
  and anisaldehyde, as do the Methods of Pirhayati, Smith et al. (2024), where the Methods of Moss et al. (2026)
  name 2-ethylpyrazine and isoamyl acetate.
- In sub-141 ses-5 the Empty channel has a concentration of 0.1.

## Annotations

The odor presentations carry HED annotations, and some terms of the file are linked to ontologies and databases:

- `trials` has a `HED` column (`HedTags` of [ndx-hed](https://github.com/hed-standard/ndx-hed)) with one
  [HED](https://www.hedtags.org) annotation per presentation, from `get_hed_annotation` in `odor_trials.py`:
  `Sensory-event, Experimental-stimulus, Olfactory-presentation, Label/<odorant>`. A HED label takes letters, digits,
  hyphens and underscores, so other characters become hyphens (`Label/methyl-salicylate`, `Label/1-4-cineole`). Mineral
  oil, the control of the random-order protocol, is marked `Experimental-stimulus` like the odorants. The empty
  channel of the block protocol, which carries the air stream between presentations, is not, and neither is an
  unconfigured channel. The HED schema version, 8.5.0, is stored in `general/hed_schema` (`HedLabMetaData`).
- The HERD of the file (`general/external_resources`), written by `add_external_resources` in
  `external_resources.py`, links each odorant of the `odorant` column of `trials` and `odor_valve_openings` to its
  PubChem compound (mineral oil, a mixture with no PubChem compound, to ChEBI `CHEBI:754044`), the species to NCBI Taxonomy (`NCBITaxon:10090`), and the location of the imaging planes, "Main
  olfactory bulb", to structure 507 of the Allen Mouse Brain Atlas (`MBA:507`). The compound of an odorant is the
  one PubChem gives for its name. `odor.OdorConfig` records the isomer of neither anisaldehyde nor isoeugenol;
  PubChem gives 4-methoxybenzaldehyde (CID 31244) and (E)-isoeugenol (CID 853433) for these names.

The genotype is not linked: the Methods of Moss et al. (2026) give line GP5.11 with JAX stock 025393, but that stock
is line GP5.17 (C57BL/6J-Tg(Thy1-GCaMP6f)GP5.17Dkim/J), and line GP5.11 is stock 024339.

## Wheel

`treadmill.Treadmill` gives the wheel position (`treadmill_raw`) and velocity (`treadmill_vel`) on the behavior clock.
The position is the encoder count from the start of the recording: in the published files it equals the `Wheel`
count of the behavior file minus its first value, with the wraps of the count at 2^32 removed. It is written with the
unit "counts". The unit of the velocity is not known; its description quotes the comment of the column in the table
definition, which is where the lab records it.

## PID

The paper verified the timing of odor onset and offset with a photoionization detector (200B miniPID, Aurora
Scientific) next to the mouse's nostril (Figure S2). The raw recordings are not in the data shared for this
conversion, but the deposit of the paper holds the signal of the three sessions of mouse 141 (sub-141 ses-1, 5 and 8)
in `dataset.PID` of the same `glomData2.mat` as the dF/F (see [dF/F](#dff)): one row per sample, its time and its
value, at about 50 Hz. The times are on the clock of the deposit, so `read_figshare_pid` subtracts the session's
clock shift. The signal rises at each odor onset and falls at the offset, within the 0.5 s bins of that check. The
unit is not given; the values lie between about 0.8 and 1.0, so the series is written with unit "n.a.".

`Moss2026PIDInterface` takes the signal, its times, its unit and its description as arrays and strings and adds the
detector as a device, so that a function reading the original PID files can feed it once they are available.

## Clocks and alignment

Every series of a file is on the odor clock, the clock of the odor rig. The times of `odor.OdorSync`,
`odor.OdorTrials` and `odor.Respiration` are on it already.

Both rigs stamp their samples with a 10 MHz counter that wraps at 2^32, about every 429 s. `interfaces/clocks.py`
converts counter values to seconds (`counter_to_seconds`), adding a period at every wrap. When a rig writes its samples
in packets with one counter value per packet, `get_packet_sampling` fits a line to the packet stamps, which jitter by
tens of milliseconds, to get the time of the first sample and the sampling rate. The fitted rate can differ from the
nominal one: the odor rig's nominal 5 kHz is 4999.83 Hz in sub-134 ses-22.

Both rigs record the ScanImage frame trigger, which links their clocks. One line fitted to the frame times of the
behavior clock against those of the odor clock (`fit_clock_mapping`) maps every behavior-clock time:

- the wheel, from the frame times of `stimulus.BehaviorSync` and `odor.OdorSync` (`read_treadmill`);
- the optional behavior rig streams, from the rising edges of `ScanImageFrameSync` in the behavior file
  (`align_behavior_streams`).

If one rig recorded a trigger more at the end, as in sub-124 ses-3, the first frames of the shorter list are matched.
The fit stops the conversion if the residual exceeds 10 ms. In sub-134 ses-22 the slope differs from 1 by 3 in 10^9
and the largest residual is 3.6 ms. The samples before the first and after the last frame follow the same line.

The raw respiration needs no alignment: its counter is the odor clock.

## Not converted

- The sixth, unlabeled analog channel of `_beh_pd.bin`, which the HDF5 file does not have.
- The `.bin` files: the raw LabVIEW streams, which hold the same samples as the HDF5 file (see
  [Data organization](data_organization.md#behavior-rig-file)).
- The frame trigger channels (`ScanImageFrameSync`, `USBFrameSync`): used only to align the clocks.
- `_IntegrationRois_*.csv`, the valve pattern file (`m*_D_0.h5`, whose openings are in `odor.OdorTrials`) and the
  DeepLabCut metadata pickle.
