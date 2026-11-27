"""Convert every session of the Moss et al. (2026) mesoscope dataset to NWB and inspect the files."""

import traceback
from pathlib import Path

from nwbinspector import format_messages, inspect_nwbfile, load_config, save_report
from tqdm import tqdm

from reimer_arenkiel_lab_to_nwb.moss_2026.datajoint_reader import get_session_keys
from reimer_arenkiel_lab_to_nwb.moss_2026.moss_2026_convert_session import session_to_nwb


def convert_all_sessions(
    output_dir_path: str | Path,
    streams: list[str] = (),
    stub_test: bool = False,
    overwrite: bool = False,
) -> list[Path]:
    """Convert every session of odor.MesoMatch, then inspect the files.

    A session that fails does not stop the others: its key and traceback are written to
    ``<output folder>/exceptions/ERROR_sub-<animal_id>_ses-<session>.txt``. A session whose file exists is skipped
    unless `overwrite` is True. The NWB Inspector report of the written files is ``inspector_report.txt`` in the folder
    of the files.

    Parameters
    ----------
    output_dir_path : str or Path
        The folder to write the NWB files to.
    streams : list of str, optional
        Names of ``optional_streams.OPTIONAL_STREAMS`` to convert. None by default.
    stub_test : bool, default: False
        Write small files to a ``nwb_stub`` subfolder.
    overwrite : bool, default: False
        Convert again the sessions whose file exists.

    Returns
    -------
    list of Path
        The NWB files written.
    """
    output_dir_path = Path(output_dir_path)
    nwb_dir_path = output_dir_path / ("nwb_stub" if stub_test else "")
    exceptions_dir_path = output_dir_path / "exceptions"
    nwbfile_paths = []
    for key in tqdm(get_session_keys(), desc="Converting sessions"):
        file_name = f"sub-{key['animal_id']}_ses-{key['session']}"
        if (nwb_dir_path / f"{file_name}.nwb").exists() and not overwrite:
            print(f"Skipping {file_name} (already exists). Pass overwrite=True to convert it again.")
            continue
        try:
            nwbfile_paths.append(
                session_to_nwb(
                    key=key, output_dir_path=output_dir_path, streams=streams, stub_test=stub_test, overwrite=overwrite
                )
            )
        except Exception:
            exceptions_dir_path.mkdir(parents=True, exist_ok=True)
            (exceptions_dir_path / f"ERROR_{file_name}.txt").write_text(f"key: {key}\n\n{traceback.format_exc()}")

    messages = [
        message
        for nwbfile_path in nwbfile_paths
        for message in inspect_nwbfile(nwbfile_path=nwbfile_path, config=load_config("dandi"))
    ]
    if nwbfile_paths:
        save_report(
            report_file_path=nwb_dir_path / "inspector_report.txt",
            formatted_messages=format_messages(messages, levels=["importance", "file_path"]),
            overwrite=True,
        )
    return nwbfile_paths


if __name__ == "__main__":
    convert_all_sessions(
        output_dir_path=Path("<output folder>"),
        streams=[],  # names of optional_streams.OPTIONAL_STREAMS to convert as well
        stub_test=False,
        overwrite=False,
    )
