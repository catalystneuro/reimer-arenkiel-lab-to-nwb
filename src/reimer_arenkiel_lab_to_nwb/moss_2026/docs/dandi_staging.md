# DANDI staging

The converted files are shared in [DANDI:001170](https://dandiarchive.org/dandiset/001170). Uploads go to the draft of
the dandiset; a published version is a fixed snapshot of the draft. Upload by hand, after reviewing the NWB files and
the NWB Inspector report.

The steps use the [DANDI client](https://dandi.readthedocs.io/), which is not a dependency of this package. Install it
in the environment of the conversion:

```bash
pip install dandi
```

Uploading needs a DANDI API key, from your account page on the archive or on the
[sandbox](https://sandbox.dandiarchive.org), a separate test server where a copy of the dandiset can be tried first.
Set it in the environment: `DANDI_API_KEY` for the archive, `DANDI_SANDBOX_API_KEY` for the sandbox. The commands below
use the archive. For the sandbox, download the metadata from the sandbox dandiset's URL and upload with
`dandi upload -i dandi-sandbox`.

## 1. Review the converted files

Before staging, check in the output folder:

- `inspector_report.txt`, written by `moss_2026_convert_all_sessions.py`: no `CRITICAL` or `ERROR` messages.
- `moss_2026_check_nwbfile.py` on a few files: frame counts, timestamps, and an average-image row offset of 0 for
  every field.
- No stub files: `session_to_nwb` writes them to `<output folder>/nwb_stub/`, which must not be organized.

## 2. Organize

Download the dandiset metadata, then copy the NWB files into the dandiset folder with the names DANDI expects:

```bash
dandi download --download dandiset.yaml https://dandiarchive.org/dandiset/001170/draft
cd 001170
dandi organize <output folder> --files-mode copy
```

`dandi organize` names each file `sub-<subject>/sub-<subject>_ses-<session>_<data types>.nwb` from its metadata. The
files of the output folder are not changed.

When the files link videos (the optional `behavior_videos` stream, see [Data streams](data_streams.md#streams)), copy
the videos with them and update the links in the files:

```bash
dandi organize <output folder> --files-mode copy --update-external-file-paths --media-files-mode copy
```

The videos are copied to a folder named like the NWB file, and the external file paths in the file are rewritten to
point to them.

## 3. Validate and upload

```bash
dandi validate .
dandi upload
```

`dandi validate` checks the files against the NWB schema, the DANDI requirements and the critical checks of NWB
Inspector, and the dandiset metadata. `dandi upload` validates again and uploads the files of the dandiset folder to
the draft. An asset at the same path is replaced when the local file is newer (the default `--existing refresh`). A
file whose path changed, for example because its name now lists more data types, is added next to the old asset,
which stays on the draft until it is removed on the dandiset page or with `dandi delete`.
