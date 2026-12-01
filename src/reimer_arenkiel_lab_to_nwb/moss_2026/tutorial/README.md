# Moss 2026 example notebooks

Two notebooks show how to read the NWB files of [DANDI:001170](https://dandiarchive.org/dandiset/001170): mesoscale
two-photon imaging of olfactory bulb glomeruli in awake mice presented with odors (Reimer and Arenkiel labs, Baylor
College of Medicine). Each file is one session.

## `001170_demo.ipynb`

A walk through one session, sub-134 ses-6 (random-order protocol), with simple versions of the mouse panels of
Moss et al. (2026):

- Opening a local copy of the file, or streaming it from DANDI with `remfile`
- A map of every data object in the file, and the session and subject metadata
- The three fields of view at their position, with the ROIs (Figure 1D), and raw frames against the summary images
- The odor presentations (`trials`) and the valve openings (`intervals/odor_valve_openings`)
- The wheel position in encoder counts and its velocity
- dF/F computed from the raw fluorescence, traces of responsive glomeruli (Figure 1E), trial-averaged responses
  per odorant, the tuning of the 306 ROIs and a response map
- ON and OFF responses: heatmap, time-bin by time-bin correlation and population trajectory (Figure 2F to 2H)
- Decoding the odor over time with k-nearest neighbours (Figure 6)
- The HED annotations of the presentations and the HERD links of the odorants, species and location

The notebook reads `001170/sub-134/sub-134_ses-6_behavior+ophys.nwb` (the layout of `dandi download`) when it
exists, and otherwise streams the asset from the draft of the dandiset. It needs `remfile` and `requests` for
streaming, and Jupyter, in addition to the package.

## `tutorial.ipynb`

A shorter tour of the objects of a file, streamed from DANDI:

- The session start time, the experiment and session descriptions, and the subject
- The raw imaging of the three fields of view, the microscope and the imaging planes
- The segmentation: correlation and average images of each field, and the ROI masks drawn on them
- The fluorescence traces of the ROIs
- The odor presentations of the trials table
- The wheel position and velocity

Set `subject_id` and `session_id` in the first code cell. The notebook opens
`sub-<subject_id>/sub-<subject_id>_ses-<session_id>_behavior+ophys.nwb` in the draft of the dandiset; the
[Data organization](../docs/data_organization.md#sessions) page lists the sessions. It needs the DANDI client,
remfile, plotly and Jupyter in addition to the package.

## Installing the dependencies

```bash
conda activate reimer_arenkiel_lab_to_nwb_env
pip install dandi remfile plotly jupyter
```

## Running a notebook

```bash
jupyter notebook src/reimer_arenkiel_lab_to_nwb/moss_2026/tutorial/001170_demo.ipynb
```
