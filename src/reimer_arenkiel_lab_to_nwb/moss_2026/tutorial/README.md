# Moss 2026 example notebook

`tutorial.ipynb` shows how to stream and read the NWB files of
[DANDI:001170](https://dandiarchive.org/dandiset/001170): mesoscale two-photon imaging of olfactory bulb glomeruli
in awake mice presented with odors (Reimer and Arenkiel labs, Baylor College of Medicine). Each file is one session.

## What the notebook covers

- Streaming a file from DANDI with `remfile`, without downloading it
- The session start time, the experiment and session descriptions, and the subject
- The raw imaging of the three fields of view, the microscope and the imaging planes
- The segmentation: correlation and average images of each field, and the ROI masks drawn on them
- The fluorescence traces of the ROIs
- The odor presentations of the trials table
- The wheel position and velocity

## Choosing a session

Set `subject_id` and `session_id` in the first code cell. The notebook opens
`sub-<subject_id>/sub-<subject_id>_ses-<session_id>_behavior+ophys.nwb` in the draft of the dandiset; the
[Data organization](../docs/data_organization.md#sessions) page lists the sessions.

## Installing the dependencies

The notebook needs the DANDI client, remfile, plotly and Jupyter in addition to the package:

```bash
conda activate reimer_arenkiel_lab_to_nwb_env
pip install dandi remfile plotly jupyter
```

## Running the notebook

```bash
jupyter notebook src/reimer_arenkiel_lab_to_nwb/moss_2026/tutorial/tutorial.ipynb
```
