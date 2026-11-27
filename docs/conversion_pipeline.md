# The conversion pipeline

This page explains how a conversion in this repository turns a lab's recordings into NWB files and shares them on
DANDI. Each conversion project has its own documentation next to its code; for the Moss 2026 dataset, see
[moss_2026/docs](../src/reimer_arenkiel_lab_to_nwb/moss_2026/docs/).

## NWB and NeuroConv

[NWB](https://nwb-overview.readthedocs.io/) (Neurodata Without Borders) is a standard file format for neurophysiology
data. One NWB file holds the data of a session together with its metadata: subject, devices, imaging planes, and the
meaning and units of each signal. Files that follow the standard can be read by the same tools and shared on
[DANDI](https://dandiarchive.org), the archive for NWB data.

The conversions are built on [NeuroConv](https://neuroconv.readthedocs.io/), which reads acquisition formats and
writes them to NWB, on [roiextractors](https://roiextractors.readthedocs.io/) for the ScanImage files, and on NWB
extensions for the data types the core standard does not cover (here ndx-pose for the pupil tracking).

## Where the data come from

The labs process their recordings in a [DataJoint](https://docs.datajoint.com/) pipeline: a MySQL database whose
tables hold the results of each processing step (frame times, segmentation, fluorescence traces, odor trials,
treadmill), keyed by animal, session and scan. A conversion reads two kinds of sources:

- the raw files of each scan, such as the ScanImage TIFF files and the files of the behavior and odor rigs, which
  NeuroConv interfaces read directly;
- the DataJoint tables, for everything the lab computed from them.

Reading the tables needs an account on the lab's database.

## Parts of a conversion

A conversion project is a folder under `src/reimer_arenkiel_lab_to_nwb/`, named after the first author and year of
the dataset it converts:

| Part | Role |
| --- | --- |
| data interfaces (`interfaces/`) | Each adds one data stream to an NWB file: from its raw file (for example one field of the mesoscope, or the analog inputs of the behavior rig), or from the data a reader gathered. NeuroConv provides interfaces for common formats (here ScanImage, external videos and DeepLabCut); the project adds its own for lab-specific files. |
| reader (`datajoint_reader.py`) | Reads what the lab's pipeline computed for a session from the DataJoint tables, into plain arrays (`session_data.py`). |
| metadata file (`*_metadata.yaml`) | The metadata that is not in the data files or the database, such as the experiment description, devices, imaging planes and subject genotypes. |
| session conversion (`*_convert_session.py`) | Reads a session, finds the raw files of its scan, builds its metadata, runs the interfaces and writes the file. |
| batch conversion (`*_convert_all_sessions.py`) | Converts every session and inspects the files. |
| checks (`*_check_nwbfile.py`) | Dataset-specific checks of a written file. |
| `docs/` and `tutorial/` | How to run the conversion, and a notebook that reads the files. |

## From recordings to DANDI

A conversion runs in these steps:

1. Convert: write one NWB file per session. Converting one session with `stub_test=True` first writes a small file
   that is quick to check.
2. Inspect: run [NWB Inspector](https://nwbinspector.readthedocs.io/) on each file, which checks it against the
   standard and its best practices.
3. Review: look at the files, and fix the metadata or the code where needed.
4. Stage: organize the files as DANDI expects, validate them, and upload them to the draft of the dandiset.
   Publishing a version freezes the draft and gives it a DOI.

## Keeping a conversion correct

- Metadata lives in a YAML file, so that it can be corrected and reviewed without changing code.
- Tests cover the parts that need neither the database nor the raw files, such as the clock conversions and the
  handling of ROI masks, so that they run anywhere.
- NWB Inspector runs after converting and DANDI validation before uploading, so that problems in the files are found
  before they are shared.

To convert a new experiment, see [Building a new conversion pipeline](new_conversion_pipeline.md).
