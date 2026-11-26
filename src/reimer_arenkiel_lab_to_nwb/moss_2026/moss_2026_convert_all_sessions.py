"""Convert every session of the Moss et al. (2026) mesoscope dataset to NWB and inspect the files."""

from pathlib import Path

from nwbinspector import format_messages, inspect_all, save_report
from tqdm import tqdm

from reimer_arenkiel_lab_to_nwb.moss_2026.datajoint_utils import get_session_keys
from reimer_arenkiel_lab_to_nwb.moss_2026.moss_2026_convert_session import session_to_nwb


def convert_all_sessions(data_dir_path: str | Path, output_dir_path: str | Path, stub_test: bool = False) -> None:
    """Convert every session of odor.MesoMatch and write an NWB Inspector report next to the files.

    Parameters
    ----------
    data_dir_path : str or Path
        The folder holding one folder of TIFF files per session.
    output_dir_path : str or Path
        The folder to write the NWB files to.
    stub_test : bool, default: False
        Write only the first frames of the raw imaging of each session, in a `nwb_stub` subfolder.
    """
    nwb_dir_path = None
    for key in tqdm(get_session_keys(), desc="Converting sessions"):
        nwbfile_path = session_to_nwb(
            data_dir_path=data_dir_path, output_dir_path=output_dir_path, key=key, stub_test=stub_test
        )
        nwb_dir_path = nwbfile_path.parent

    messages = list(inspect_all(path=nwb_dir_path))
    save_report(
        report_file_path=nwb_dir_path / "inspector_report.txt",
        formatted_messages=format_messages(messages, levels=["importance", "file_path"]),
        overwrite=True,
    )


if __name__ == "__main__":
    convert_all_sessions(
        data_dir_path=Path("E:/Reimer-Arenkiel-CN-data-share"),
        output_dir_path=Path("E:/Reimer-Arenkiel-conversion_nwb"),
        stub_test=False,
    )
