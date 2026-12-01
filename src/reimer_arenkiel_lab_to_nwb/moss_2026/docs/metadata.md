# Metadata

The metadata of the NWB files that is neither in the raw files nor in the database (experiment description,
experimenter, devices, imaging planes, genotypes, the protocol of each session) is kept in `moss_2026_metadata.yaml`,
so that it can be corrected without changing code. After editing it, convert the sessions again (see
[Converting sessions](converting_sessions.md)).

## The metadata file

| Section | Content |
| --- | --- |
| `NWBFile` | related publications, keywords, experiment description, institution, lab, experimenters |
| `DeviceModels`, `Devices` | the 2p-RAM mesoscope |
| `Ophys: ImagingPlanes` | one imaging plane per field (`fov1` to `fov3`): description, excitation wavelength, indicator, location, optical channel |
| `Ophys: MicroscopySeries` | the name, description and unit of the raw imaging series of each field |
| `Subjects` | fields of the subject that the database does not hold, by `animal_id` |
| `Sessions` | one entry per session, by `<animal_id>_<session>`: its protocol and the dataset of the paper it matches |
| `SessionDescriptions` | the session description of each protocol |

- The three imaging planes share their values through a YAML anchor (`&imaging_plane`); each overrides its name and
  description. The location is "Main olfactory bulb", the Allen Mouse Brain Atlas term, and the descriptions say the
  fields lie on the glomerular layer of the dorsal surface.
- Quote the keys of `Subjects` and `Sessions` (`"134_22"`): YAML reads an unquoted `134_22` as the integer 13422.

## How a session's metadata is built

For each session, `write_session` merges, in this order:

1. The metadata of the interfaces: the session start and the position, pixel size and field of view of each field
   from the ScanImage header, and the names and descriptions of the optional streams.
2. The sections `NWBFile`, `Devices`, `DeviceModels` and `Ophys` of the metadata file. Its lists replace those of the
   interfaces.
3. Values set by the code: the session start time on the odor clock, the session ID, the session description of the
   session's protocol (with its paper dataset), and the subject: ID, sex and date of
   birth from `common_mice.Mice`, the species, and the fields of `Subjects`.

The names and descriptions of the optional streams are set in their interfaces (`interfaces/`), and those of the
segmentation, trials, wheel and respiration in `interfaces/pipeline_data_interfaces.py`.

## Adding a session

`write_session` stops with "Session ... has no entry under Sessions" for a session of `odor.MesoMatch` that the
metadata file does not list. Add it:

```yaml
Sessions:
  "150_2": {protocol: block}
```

`protocol` is `block` or `random`, a key of `SessionDescriptions`. When the session is a dataset of Table 1 of Moss
et al. (2026), add `paper_dataset` (for example `m5 s1`) and `num_rois`, the number of ROIs it was matched by; the
session description then names it.

## Adding an odorant

`add_external_resources` links each odorant to its PubChem compound through `ODORANT_PUBCHEM_CIDS` in
`external_resources.py`, keyed by the name as the file writes it (lower case). An odorant without an entry is
written, but not linked, and the conversion warns. Add the compound ID that PubChem gives for the name, or, for an
odorant that PubChem has no compound for (such as mineral oil, a mixture), its entity ID and URI to
`OTHER_ODORANT_ENTITIES`:

```python
ODORANT_PUBCHEM_CIDS = {
    ...
    "geraniol": 637566,
}
```

## Adding a subject

Every mouse of the dataset has the genotype of the Key Resources Table and the Methods of Moss et al. (2026)
(Thy1-GCaMP6f, line GP5.11), the mice of the random-order sessions included, and the same description, taken from the
Methods. To add one:

```yaml
Subjects:
  "150": *moss_2026_mouse
```

for a mouse of the same line, or a mapping of the fields of `pynwb.file.Subject` (for example `genotype`, `strain`,
`description`) for another.
