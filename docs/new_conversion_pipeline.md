# Building a new conversion pipeline

This page outlines how to convert a new experiment to NWB, using this repository as an example. It builds on
[The conversion pipeline](conversion_pipeline.md), which describes the parts of a conversion. It is a starting point;
the linked documentation covers each step in detail.

## 1. List the data and metadata

Write down, for one session:

- the files and DataJoint tables of each data stream (for example raw imaging, segmentation, odor delivery, wheel,
  cameras) and how they are organized;
- how the streams are synchronized, and which clock is the reference;
- the metadata: subject, devices, imaging planes, indicator, the task, and where each value comes from (the database,
  the paper, the lab's notes).

[Data organization](../src/reimer_arenkiel_lab_to_nwb/moss_2026/docs/data_organization.md) is this list for the Moss
2026 conversion.

## 2. Find NeuroConv interfaces for each stream

[NeuroConv](https://neuroconv.readthedocs.io/) reads many acquisition formats and writes them to NWB. Each format has
a data interface; the [conversion gallery](https://neuroconv.readthedocs.io/en/main/conversion_examples_gallery/index.html)
shows a short example for each one.

For data no interface reads, such as the LabVIEW files of the behavior and odor rigs here, write a small interface
that subclasses `BaseDataInterface` (see `src/reimer_arenkiel_lab_to_nwb/moss_2026/interfaces/`). For a stream that
only exists in the lab's DataJoint pipeline, read its table and add its content to the file.

## 3. Combine them in a session conversion

A `ConverterPipe` or an `NWBConverter` combines the interfaces of a session into one file. Put the times of every
stream on one clock before writing; here the odor clock, with the ScanImage frame trigger that both rigs record as the
link (see [Data streams](../src/reimer_arenkiel_lab_to_nwb/moss_2026/docs/data_streams.md#clocks-and-alignment)).
Write a function that converts one session, then one that converts all sessions.

In this repository, a new conversion is a new folder next to `moss_2026/`, named `<first author>_<year>`. Copying
`moss_2026/` is a quick start: keep the interfaces the new dataset needs, and rewrite the session list, the metadata
file and the conversion of a session.

## 4. Keep the metadata in a YAML file

Put the metadata that does not come from the data files or the database in a YAML file and merge it into the
converter's metadata.

## 5. Check and share

- Convert one session with `stub_test=True` and open it with PyNWB or [Neurosift](https://neurosift.app).
- Run [NWB Inspector](https://nwbinspector.readthedocs.io/) on the files and fix its critical messages.
- Write an example notebook that loads a file and shows each stream (see `moss_2026/tutorial/`).
- Upload to [DANDI](https://docs.dandiarchive.org/user-guide-sharing/uploading-data/), trying the sandbox first.

## Starting a new repository

[cookiecutter-my-lab-to-nwb-template](https://github.com/catalystneuro/cookiecutter-my-lab-to-nwb-template) creates a
conversion repository with the same layout as this one. The
[nwb-convert](https://github.com/catalystneuro/claude-skills/tree/main/nwb-convert) skill for Claude Code walks
through the steps above in a conversation: it inspects the data, asks for the metadata, and writes a conversion
repository on NeuroConv and PyNWB with an example notebook. For conversions without code,
[NWB GUIDE](https://nwb-guide.readthedocs.io/) is a desktop application that walks through the same steps for the
formats NeuroConv supports.
