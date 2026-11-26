# reimer-arenkiel-lab-to-nwb

NWB conversion scripts for Reimer-Arenkiel lab data to the [Neurodata Without Borders](https://nwb-overview.readthedocs.io/) data format.

The converted data are published as [DANDI:001170](https://dandiarchive.org/dandiset/001170).

## Installation

The package is not on PyPI. Install it from GitHub, preferably in a conda environment:

```bash
git clone https://github.com/catalystneuro/reimer-arenkiel-lab-to-nwb
cd reimer-arenkiel-lab-to-nwb
conda env create --file make_env.yml
conda activate reimer_arenkiel_lab_to_nwb_env
```

Or with pip only:

```bash
git clone https://github.com/catalystneuro/reimer-arenkiel-lab-to-nwb
cd reimer-arenkiel-lab-to-nwb
pip install -e ".[test]"
```

Both install the package in [editable mode](https://pip.pypa.io/en/stable/cli/pip_install/#editable-installs) with the pinned versions of `requirements.txt`. Run the tests with `pytest tests`.

## The moss_2026 conversion

This conversion produces DANDI:001170: mesoscale two-photon calcium imaging of olfactory bulb glomeruli in awake mice presented with odors, from Moss et al. (2026), [Conserved post-odor dynamics in the olfactory systems of mice and locusts](https://doi.org/10.1016/j.isci.2026.115373), iScience, and Pirhayatifard et al. (2023), [Dense Odor Coding in the Mouse Olfactory Bulb](https://icml-compbio.github.io/2023/papers/WCBICML2023_paper122.pdf), ICML Workshop on Computational Biology.

The raw imaging comes from the ScanImage TIFF files. Everything else comes from the lab's DataJoint pipeline, which the conversion reads directly, so it needs access to the lab's database (see the [DataJoint documentation](https://docs.datajoint.com/) for the connection settings).

Convert one session, or the sessions downloaded for a stub test:

```bash
python src/reimer_arenkiel_lab_to_nwb/moss_2026/moss_2026_convert_session.py
```

Convert all sessions and write an NWB Inspector report:

```bash
python src/reimer_arenkiel_lab_to_nwb/moss_2026/moss_2026_convert_all_sessions.py
```

Check converted files (frame counts, timestamps, the overlay of the ROIs on the raw imaging, metadata):

```bash
python src/reimer_arenkiel_lab_to_nwb/moss_2026/moss_2026_check_nwbfile.py path/to/file.nwb
```

## Repository structure

```text
reimer-arenkiel-lab-to-nwb/
├── make_env.yml
├── requirements.txt
├── setup.py
├── tests/
│   └── test_moss_2026.py
└── src/reimer_arenkiel_lab_to_nwb/moss_2026/
    ├── interfaces/moss_2026_imaging_interface.py
    ├── notes/moss_2026_notes.md
    ├── tutorial/tutorial.ipynb
    ├── datajoint_utils.py
    ├── odor_trials.py
    ├── moss_2026_check_nwbfile.py
    ├── moss_2026_convert_all_sessions.py
    ├── moss_2026_convert_session.py
    └── moss_2026_metadata.yaml
```

* `moss_2026_convert_session.py`: converts one session.
* `moss_2026_convert_all_sessions.py`: converts every session and runs NWB Inspector.
* `moss_2026_check_nwbfile.py`: checks a converted file.
* `moss_2026_metadata.yaml`: file, device, imaging and subject metadata, and one entry per session with its source folder, protocol and the dataset of the paper it matches.
* `interfaces/moss_2026_imaging_interface.py`: reads one field of view of the ScanImage mesoscope acquisition.
* `datajoint_utils.py`: reads the subject, treadmill, respiration, odor trials, summary images, ROIs and fluorescence traces from DataJoint.
* `odor_trials.py`: merges the single valve openings of the source into odor presentations.
* `notes/moss_2026_notes.md`: notes on the source data.
* `tutorial/tutorial.ipynb`: how to stream and read the published files.
