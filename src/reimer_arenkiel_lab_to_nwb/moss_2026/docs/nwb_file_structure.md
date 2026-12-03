# NWB file structure

Each file holds one session. This page lists where each part of the session is stored. Times are in seconds on the
odor clock, from the session start time (in America/Chicago), which is the wall-clock time of the odor clock's zero.

| Path in the file | Content |
| --- | --- |
| `acquisition/two_photon_series_FOV<n>_channel1` | raw imaging of field n, (frames, columns, rows), with the frame times |
| `acquisition/treadmill_position` | wheel position, encoder counts |
| `acquisition/respiration` | respiration trace of the lab's pipeline, when the session has one |
| `acquisition/photoionization_detector` | PID signal next to the nostril, in the sessions of mouse 141 |
| `processing/ophys/image_segmentation/plane_segmentation_FOV<n>_channel1` | the ROIs of field n, as pixel masks |
| `processing/ophys/fluorescence/fluorescence_FOV<n>_channel1` | fluorescence of the ROIs of field n, (frames, ROIs) |
| `processing/ophys/df_over_f/df_over_f_FOV<n>_channel1` | dF/F of the ROIs of field n from the deposit of Moss et al. (2026), in six block-protocol sessions |
| `processing/ophys/average_images`, `correlation_images` | the average and correlation image of each field, (columns, rows) |
| `processing/ophys/motion_correction_shifts_FOV<n>` | rigid motion correction shift of each frame of field n, (frames, 2) pixels, x then y |
| `processing/behavior/treadmill_velocity` | wheel velocity, on the times of the position |
| `trials` | one row per odor presentation |
| `intervals/odor_valve_openings` | one row per opening of one olfactometer channel |
| `general/optophysiology/imaging_plane_FOV<n>` | the imaging plane of field n: position, pixel size, indicator, optical channel |
| `general/devices` | the mesoscope, and the cameras and PID when present |
| `general/subject` | subject ID, species, sex, date of birth and genotype |
| `general/hed_schema` | the version of the HED schema of the `HED` column of `trials` |
| `general/external_resources` | the HERD: links of the odorants, the species and the imaging plane location to PubChem (ChEBI for mineral oil), NCBI Taxonomy and the Allen Mouse Brain Atlas |

With the optional streams (see [Data streams](data_streams.md#streams)):

| Path in the file | Content |
| --- | --- |
| `acquisition/behavior_rig_Photodiode`, `behavior_rig_LaserPower`, `behavior_rig_AudioStimWindow` | analog inputs of the behavior rig, volts, about 10 kHz |
| `acquisition/behavior_rig_temperature` | temperature reading of the behavior rig, unit not recorded |
| `acquisition/video_pupil_camera`, `video_posture_camera` | the camera videos, as links to the `.avi` files, with their frame times |
| `processing/behavior/pupil_tracking` | DeepLabCut eyelid and pupil keypoints, one series per keypoint |
| `processing/behavior/Skeletons` | the keypoints of the pupil tracking |
| `acquisition/raw_respiration` | the odor rig's respiration sensor signal, volts |

![The parts of the conversion and the NWB objects they write, from the first version of the conversion](../tutorial/conversion_outline_diagram.png)

The diagram shows the layout of the first published version. Since then the trials table holds presentations, the
valve openings have their own table, and the optional streams can be added.

## Raw imaging and segmentation

Each field has its own `TwoPhotonSeries` and imaging plane. The imaging plane gives the corner of the field in the
ScanImage scan coordinates (`origin_coords`), its pixel size (`grid_spacing`) and, through the series, its field of
view. The pixel masks of the ROIs give each pixel as (x, y, weight), with x the column and y the row of the field, in the
(columns, rows) order of the frames and the summary images.

The raw imaging is not motion corrected; the ROIs and summary images come from the lab's pipeline. Over a session
the raw frames can move against the ROIs by a pixel or two (see
[Data streams](data_streams.md#segmentation-and-fluorescence)). The shifts the pipeline computed for each frame are
in `motion_correction_shifts_FOV<n>`.

The fluorescence traces are those of the lab's pipeline, not dF/F. Their timestamps link to those of the raw imaging
of their field when both have the same number of samples. In the block-protocol sessions whose dF/F is in the code and
data deposit of Moss et al. (2026), `df_over_f` holds it, with the timestamps of the fluorescence (see
[Data streams](data_streams.md#dff)).

## Trials

`trials` has one row per odor presentation with `start_time`, `stop_time`, `channel`, `odorant`, `concentration`,
`solution_date`, `num_valve_openings` and `HED`, the HED annotation of the presentation (see
[Data streams](data_streams.md#annotations)). Presentations of channels open at the same time overlap. In the block
protocol the rows of the empty channel are the intervals between odor presentations; in the random-order protocol
mineral oil is presented as the control (see [Data streams](data_streams.md#odor-delivery)). The openings
that make them up are in `intervals/odor_valve_openings`, with the columns from `channel` to `solution_date`.

## External resources

`nwbfile.external_resources.to_dataframe()` lists the links of the HERD: for each linked term (`key`), the object
and column or attribute it is in, and the entity it is linked to (`entity_id`, `entity_uri`), for example
`methyl salicylate` in the `odorant` column of `trials`, linked to `pubchem.compound:4133`.


## Reading a file

```python
from pynwb import NWBHDF5IO

with NWBHDF5IO("sub-134_ses-22.nwb", "r") as io:
    nwbfile = io.read()

    frames = nwbfile.acquisition["two_photon_series_FOV1_channel1"]
    first_frames, frame_times = frames.data[:100], frames.timestamps[:100]

    ophys = nwbfile.processing["ophys"]
    traces = ophys["fluorescence"]["fluorescence_FOV1_channel1"]
    fluorescence, trace_times = traces.data[:], traces.get_timestamps()[:]
    rois = ophys["image_segmentation"]["plane_segmentation_FOV1_channel1"].to_dataframe()
    average_image = ophys["average_images"]["average_image_FOV1_channel1"].data[:]

    trials = nwbfile.trials.to_dataframe()  # with the HED annotation of each presentation in trials["HED"]
    external_resources = nwbfile.external_resources.to_dataframe()
    wheel = nwbfile.acquisition["treadmill_position"]
```

The [example notebook](../tutorial/tutorial.ipynb) streams a file from DANDI and shows each stream. Files on DANDI can
also be opened in the browser with [Neurosift](https://neurosift.app).
