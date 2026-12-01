# Moss 2026 example notebooks

These notebooks show how to read the NWB files of [DANDI:001170](https://dandiarchive.org/dandiset/001170):
mesoscale two-photon imaging of olfactory bulb glomeruli in awake mice presented with odors (Reimer and Arenkiel
labs, Baylor College of Medicine). Each file is one session.

## `001170_demo.ipynb`

A walk through the dandiset with simple versions of the panels of its two papers, Moss et al. (2026),
[doi:10.1016/j.isci.2026.115373](https://doi.org/10.1016/j.isci.2026.115373), and Pirhayati, Smith et al. (2024),
[doi:10.1523/JNEUROSCI.0116-24.2024](https://doi.org/10.1523/JNEUROSCI.0116-24.2024). It opens with the two
protocols of the dandiset, which sessions each paper analyses, and the functions that read a session (a local copy
of the file, or streaming from DANDI with `remfile`). Then one part per protocol, each on one session.

Random-order protocol, sub-1716 ses-1 (480 presentations of 11 odorants and mineral oil, 403 ROIs):

- A map of every data object in the file, and the session and subject metadata
- The average images of the three fields with the glomerular ROIs (2024, Figure 1B)
- The odor presentations (`trials`) and the valve openings, and the wheel
- An activity raster of all ROIs, dF/F traces of glomeruli responding to trans-cinnamaldehyde, and the correlation
  of ROI pairs against their distance (2024, Figure 1C to 1E)
- Lifetime and population sparseness (2024, Figure 1F and 1G)
- Decoding the odor from single presentations with one-versus-rest logistic regression, and its confusion matrix
  (2024, Figure 2)
- Adding and removing glomeruli ranked by response magnitude or at random (2024, Figure 3)
- Random forest Gini importance of the glomeruli (2024, Figure 5)
- Decoding along the presentation and after the odor offset (2024, Figure 6)
- k-nearest-neighbour decoding through the interval between presentations (2026, Figure 6G to 6I)
- The HED annotations of the presentations and the HERD links of the odorants

The 2024 paper analysed traces deconvolved with CaImAn; the notebook uses dF/F and z-scores computed from the raw
fluorescence of the file, and says where it departs from the papers' methods. It reads each session from
`001170/sub-<subject>/sub-<subject>_ses-<session>_behavior+ophys.nwb` (the layout of `dandi download`) when it
exists, and otherwise streams the asset from the draft of the dandiset.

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
pip install dandi remfile plotly jupyter scikit-learn
```

## Running a notebook

```bash
jupyter notebook src/reimer_arenkiel_lab_to_nwb/moss_2026/tutorial/001170_demo.ipynb
```
