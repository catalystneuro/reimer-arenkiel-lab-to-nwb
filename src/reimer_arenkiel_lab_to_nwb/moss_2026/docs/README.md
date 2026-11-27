# Moss 2026 conversion

Documentation of the conversion of the Moss 2026 dataset (Reimer and Arenkiel labs, Baylor College of Medicine) to
NWB, for lab members who run and extend it. For the conversion pipeline in general, see the
[repository docs](../../../../docs/).

1. [Data organization](data_organization.md): the experiment, the DataJoint tables, the raw files of a scan and the
   sessions.
2. [Converting sessions](converting_sessions.md): the database connection, choosing the streams, converting and
   checking sessions, and the output files.
3. [Data streams](data_streams.md): each data stream, where it comes from, and how the clocks of the rigs are aligned.
4. [Metadata](metadata.md): the metadata file, how a session's metadata is built, adding a session or a subject.
5. [NWB file structure](nwb_file_structure.md): what is stored where, and how to read a file.
6. [DANDI staging](dandi_staging.md): organizing, validating and uploading the files.
7. [Troubleshooting](troubleshooting.md): conversion errors, warnings and known issues.
