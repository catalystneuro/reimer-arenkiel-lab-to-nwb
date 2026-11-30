# reimer-arenkiel-lab-to-nwb

Conversion of the Reimer and Arenkiel labs' olfactory bulb imaging recordings to the
[Neurodata Without Borders](https://nwb-overview.readthedocs.io/) (NWB) format, built on
[NeuroConv](https://neuroconv.readthedocs.io/).

The `moss_2026` conversion covers mesoscale two-photon calcium imaging of olfactory bulb glomeruli in awake,
head-fixed Thy1-GCaMP6f mice presented with odors (Baylor College of Medicine). The mice stand on a running wheel in
front of a multi-channel olfactometer while a two-photon mesoscope images the dorsal surface of both olfactory bulbs
in three tiled fields of view. Each NWB file holds one session: the raw imaging of the three fields, the glomerular
ROIs with their fluorescence traces and summary images, the odor presentations, the running wheel, and the subject and
device metadata. The sessions come from Moss et al. (2026),
[Conserved post-odor dynamics in the olfactory systems of mice and locusts](https://doi.org/10.1016/j.isci.2026.115373),
iScience, and Pirhayatifard et al. (2023),
[Dense Odor Coding in the Mouse Olfactory Bulb](https://icml-compbio.github.io/2023/papers/WCBICML2023_paper122.pdf),
ICML Workshop on Computational Biology. The files are shared in
[DANDI:001170](https://dandiarchive.org/dandiset/001170).

## Installation

Install [git](https://github.com/git-guides/install-git) and [conda](https://docs.conda.io/en/latest/miniconda.html),
then, from a terminal:

```bash
git clone https://github.com/catalystneuro/reimer-arenkiel-lab-to-nwb
cd reimer-arenkiel-lab-to-nwb
conda env create --file make_env.yml
conda activate reimer_arenkiel_lab_to_nwb_env
```

This creates a conda environment with the package installed in editable mode, with the pinned versions of
`requirements.txt` and the test dependencies, so that changes to the code and metadata files apply without installing
again. Without conda, use Python 3.10 or later and run `pip install --editable ".[test]"` in the cloned folder. Run
the tests with `pytest tests`.

The lab's pipeline uses the DataJoint 0.x API, so `datajoint` is pinned to 0.14.9. Do not upgrade it to 2.x.

## Quick start

The conversion reads the lab's DataJoint database and the raw files of each scan. Set the database connection in the
environment before running it (see the [DataJoint documentation](https://docs.datajoint.com/)):

```bash
export DJ_HOST=<database host>
export DJ_USER=<user>
export DJ_PASS=<password>
```

Keep the credentials out of the repository: set them in the environment, or in a `dj_local_conf.json` outside the
cloned folder. The raw files of each scan are found with the lab's `pipeline` package, as on the lab's analysis
computers.

Then set the output folder, and the optional streams to convert, in the `if __name__ == "__main__":` block of the
script, and run:

```bash
python src/reimer_arenkiel_lab_to_nwb/moss_2026/moss_2026_convert_all_sessions.py
python src/reimer_arenkiel_lab_to_nwb/moss_2026/moss_2026_check_nwbfile.py <output folder>/sub-134_ses-22.nwb
```

The first writes one NWB file per session to the output folder and an NWB Inspector report next to them; the second
checks a converted file: frame counts, timestamps, and the overlay of the ROIs on the raw imaging. See
[Converting sessions](src/reimer_arenkiel_lab_to_nwb/moss_2026/docs/converting_sessions.md).

## Documentation

The conversion pipeline in general, in [docs/](docs/):

- [The conversion pipeline](docs/conversion_pipeline.md): NWB, NeuroConv, the parts of a conversion and the steps
  from recordings to DANDI.
- [Building a new conversion pipeline](docs/new_conversion_pipeline.md): converting another experiment to NWB.

The Moss 2026 conversion, in [moss_2026/docs/](src/reimer_arenkiel_lab_to_nwb/moss_2026/docs/):

- [Data organization](src/reimer_arenkiel_lab_to_nwb/moss_2026/docs/data_organization.md): the experiment, the
  DataJoint tables, the raw files of a scan and the sessions.
- [Converting sessions](src/reimer_arenkiel_lab_to_nwb/moss_2026/docs/converting_sessions.md): the database
  connection, choosing the streams, converting and checking sessions, and the output files.
- [Data streams](src/reimer_arenkiel_lab_to_nwb/moss_2026/docs/data_streams.md): each data stream, where it comes
  from, and how the clocks of the rigs are aligned.
- [Metadata](src/reimer_arenkiel_lab_to_nwb/moss_2026/docs/metadata.md): the metadata file, adding a session or a
  subject.
- [NWB file structure](src/reimer_arenkiel_lab_to_nwb/moss_2026/docs/nwb_file_structure.md): what is stored where,
  and how to read a file.
- [DANDI staging](src/reimer_arenkiel_lab_to_nwb/moss_2026/docs/dandi_staging.md): organizing, validating and
  uploading the files.
- [Troubleshooting](src/reimer_arenkiel_lab_to_nwb/moss_2026/docs/troubleshooting.md): conversion errors, warnings
  and known issues.

The notebook [tutorial.ipynb](src/reimer_arenkiel_lab_to_nwb/moss_2026/tutorial/tutorial.ipynb) streams a session
from DANDI and shows each data stream (see [tutorial/README.md](src/reimer_arenkiel_lab_to_nwb/moss_2026/tutorial/README.md)).

## Repository layout

```text
src/reimer_arenkiel_lab_to_nwb/moss_2026/
├── moss_2026_convert_session.py        conversion of one session: session_to_nwb and write_session
├── moss_2026_convert_all_sessions.py   conversion of all sessions, with the NWB Inspector report
├── moss_2026_check_nwbfile.py          checks of a converted file
├── datajoint_reader.py                 reads a session from the lab's DataJoint database
├── session_data.py                     the data of a session that the lab's pipeline computed
├── odor_trials.py                      merges valve openings into odor presentations, and their HED annotation
├── external_resources.py               links odorants, species and brain region to PubChem, NCBI Taxonomy, Allen
├── optional_streams.py                 the recorded streams that the paper does not use, switchable one by one
├── interfaces/                         data interfaces (mesoscope fields, pipeline data, behavior and odor rigs)
│                                       and the rig clocks
├── moss_2026_metadata.yaml             experiment, devices, imaging planes, subjects and sessions
├── docs/                               documentation of this conversion
└── tutorial/                           example notebook
docs/                                   documentation of the conversion pipeline in general
tests/                                  tests that need neither the database nor the raw files
```

## Citation

If you use these files, please cite the papers above, and [NeuroConv](https://github.com/catalystneuro/neuroconv) and
[NWB](https://www.nwb.org/) for the conversion.

## License

See [LICENSE](LICENSE).
