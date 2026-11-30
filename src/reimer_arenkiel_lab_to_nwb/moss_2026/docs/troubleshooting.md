# Troubleshooting

This page lists the errors and warnings of the conversion, with what to do. A session that fails in
`moss_2026_convert_all_sessions.py` writes its traceback to `<output folder>/exceptions/`; the other sessions are
still converted.

## Conversion errors

| Message | Meaning | What to do |
| --- | --- | --- |
| "Access denied for user ..." or "Can't connect to MySQL server ..." | the DataJoint connection is not set, or the database is not reachable from this computer | set `DJ_HOST`, `DJ_USER` and `DJ_PASS`; check the network access to the database |
| "No module named 'pipeline'" | the lab's `pipeline` package, which locates the raw files of a scan, is not installed | install it, or pass `scan_folder_path` to `session_to_nwb` |
| "Session ... has no entry under Sessions in moss_2026_metadata.yaml" | a new session of `odor.MesoMatch` | add it (see [Metadata](metadata.md#adding-a-session)) |
| `No TIFF files matching '<scan>*.tif' in ...` | the scan folder has no ScanImage files of the scan | check the folder, or `scan_folder_path` |
| "... exists. Pass overwrite=True to replace it." | the NWB file of the session exists | pass `overwrite=True` to convert it again |
| `FOV<n> of ... has N frames but only M frame times.` | the TIFF files hold more frames than `odor.OdorSync` | check the scan and `odor.OdorSync` of the session with the lab |
| "... has N trace samples but only M frame times." | `meso.Fluorescence.Trace` is longer than `odor.OdorSync` | as above |
| "The clocks record N and M frames, too different to match." | the behavior and odor rigs recorded different numbers of frame triggers | check `stimulus.BehaviorSync` and the behavior file of the session |
| "The frame times of the two clocks do not lie on a line: ..." | the frame triggers of the two rigs do not correspond | as above |
| `Expected the first part of a split HDF5 file, named '<stem>_0.h5' ...` | a rig file was passed by another part | pass the `_0.h5` part |
| "... has no frame times in 'videotimestamps'." | a camera has a video but no frame times in the behavior file | leave `behavior_videos` out for the session, or remove the video from the folder |
| "Unknown streams [...]" | a name in `streams` is not one of `OPTIONAL_STREAMS` | use the names of [Converting sessions](converting_sessions.md#choosing-the-streams) |

## Warnings

| Message | Meaning | What to do |
| --- | --- | --- |
| `Streams left out of <scan>, their files are not in ...: ...` | a requested optional stream has no file in the scan folder | nothing, if the session has no such recording (only sub-134 ses-22 has pupil tracking in the shared data) |
| "odor.OdorConfig does not list channels [...]; their openings have no odorant." | `odor.OdorTrials` has openings of a channel without configuration | the openings are written with the odorant "unconfigured channel", or "empty" for channel 1 of a block-protocol session; for another channel, check what it delivered |
| "Skipping ... (already exists). Pass overwrite=True to convert it again." | `convert_all_sessions` found the NWB file | set `overwrite=True` to convert it again |
| "Odorants in neither ODORANT_PUBCHEM_CIDS nor OTHER_ODORANT_ENTITIES, left unlinked: [...]" | the session has an odorant that `external_resources.py` does not list | add it (see [Metadata](metadata.md#adding-an-odorant)) |

## NWB Inspector messages

- `check_data_orientation` on the raw imaging of a stub file: a stub has 100 frames, fewer than the columns of a
  field. Full files have tens of thousands of frames.
- `check_image_series_external_file_relative`: the output folder is on another drive than the videos, so their paths
  are absolute. Convert again to a folder on the same drive.
- `check_doi_publications` on the link to Pirhayatifard et al. (2023): the workshop paper has no DOI.
- `check_single_row` on a plane segmentation: a field with one ROI.

## Known issues

- The unit of the wheel velocity and of the respiration trace is not known; their descriptions quote the comments of
  their columns in the table definitions.
- The odorant and concentration differences between the database and the Methods of the paper are listed in
  [Data streams](data_streams.md#odor-delivery).
