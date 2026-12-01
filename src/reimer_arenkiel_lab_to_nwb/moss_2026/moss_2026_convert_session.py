"""Convert one session of the Moss et al. (2026) mesoscope dataset to NWB."""

import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
from neuroconv import BaseDataInterface, ConverterPipe
from neuroconv.tools.nwb_helpers import (
    HDF5BackendConfiguration,
    configure_and_write_nwbfile,
    get_default_backend_configuration,
)
from neuroconv.utils import dict_deep_update, load_dict_from_file
from pynwb import NWBFile

from reimer_arenkiel_lab_to_nwb.moss_2026.external_resources import add_external_resources
from reimer_arenkiel_lab_to_nwb.moss_2026.figshare_reader import PID_DESCRIPTION, read_figshare_dff, read_figshare_pid
from reimer_arenkiel_lab_to_nwb.moss_2026.interfaces import (
    Moss2026BehaviorCameraInterface,
    Moss2026DfOverFInterface,
    Moss2026MesoscopeImagingInterface,
    Moss2026OdorTrialsInterface,
    Moss2026PIDInterface,
    Moss2026PupilTrackingInterface,
    Moss2026RespirationInterface,
    Moss2026SegmentationInterface,
    Moss2026TreadmillInterface,
)
from reimer_arenkiel_lab_to_nwb.moss_2026.optional_streams import (
    align_behavior_streams,
    get_optional_stream_interfaces,
)
from reimer_arenkiel_lab_to_nwb.moss_2026.session_data import SessionData

METADATA_FILE_PATH = Path(__file__).parent / "moss_2026_metadata.yaml"
TIME_ZONE = ZoneInfo("America/Chicago")


def get_session_description(session_info: dict, session_descriptions: dict) -> str:
    """The description of the session's protocol, followed by where the session is analysed, if it is."""
    description = session_descriptions[session_info["protocol"]]
    if "analysis" in session_info:
        description += " " + session_info["analysis"]
    return description


def get_conversion_options(
    data_interfaces: dict[str, BaseDataInterface], stub_test: bool, nwbfile_path: Path
) -> dict[str, dict]:
    """The options each interface takes when it is added to the file."""
    conversion_options = dict()
    for name, interface in data_interfaces.items():
        if isinstance(interface, Moss2026MesoscopeImagingInterface):
            options = dict(stub_test=stub_test, photon_series_type="TwoPhotonSeries", always_write_timestamps=True)
        elif isinstance(interface, Moss2026BehaviorCameraInterface):
            options = dict(nwbfile_path=nwbfile_path)
        elif isinstance(interface, (Moss2026PupilTrackingInterface, Moss2026OdorTrialsInterface, Moss2026DfOverFInterface)):
            options = dict()
        else:
            options = dict(stub_test=stub_test)
        conversion_options[name] = options
    return conversion_options


def write_session(
    session_data: SessionData,
    scan_folder_path: str | Path,
    output_dir_path: str | Path,
    streams: list[str] = (),
    df_over_f: np.ndarray | None = None,
    pid_interface: Moss2026PIDInterface | None = None,
    stub_test: bool = False,
    overwrite: bool = False,
    verbose: bool = False,
) -> Path:
    """Write the NWB file of a session from its data and the raw files of its scan.

    Parameters
    ----------
    session_data : SessionData
        The data of the session that the lab's pipeline computed, from a reader such as
        ``datajoint_reader.read_session``.
    scan_folder_path : str or Path
        The folder of the raw files of the scan: the ScanImage TIFF files and, for the optional streams, the behavior
        and odor rig files (see the documentation, Data organization).
    output_dir_path : str or Path
        The folder to write the NWB file to.
    streams : list of str, optional
        Names of ``optional_streams.OPTIONAL_STREAMS`` to convert. None by default.
    df_over_f : np.ndarray, optional
        The dF/F of the session, (frames, ROIs), the ROIs of all fields in order, for example from
        ``figshare_reader.read_figshare_dff``. Written next to the fluorescence when given.
    pid_interface : Moss2026PIDInterface, optional
        The PID signal of the session, written to acquisition when given.
    stub_test : bool, default: False
        Write the first frames of the raw imaging and the first samples of the other series, in a ``nwb_stub``
        subfolder.
    overwrite : bool, default: False
        Replace an existing file. Otherwise an existing file is an error.
    verbose : bool, default: False

    Returns
    -------
    Path
        The path of the NWB file.
    """
    metadata_from_file = load_dict_from_file(METADATA_FILE_PATH)
    session_name = session_data.session_name
    if session_name not in metadata_from_file["Sessions"]:
        raise KeyError(f"Session {session_name} has no entry under Sessions in {METADATA_FILE_PATH.name}.")
    session_info = metadata_from_file["Sessions"][session_name]

    scan_folder_path = Path(scan_folder_path)
    file_paths = sorted(scan_folder_path.glob(f"{session_data.scan_name}*.tif"))
    if not file_paths:
        raise FileNotFoundError(f"No TIFF files matching '{session_data.scan_name}*.tif' in {scan_folder_path}.")

    output_dir_path = Path(output_dir_path) / ("nwb_stub" if stub_test else "")
    output_dir_path.mkdir(parents=True, exist_ok=True)
    nwbfile_path = output_dir_path / f"sub-{session_data.animal_id}_ses-{session_data.session}.nwb"
    if nwbfile_path.exists():
        if not overwrite:
            raise FileExistsError(f"{nwbfile_path} exists. Pass overwrite=True to replace it.")
        nwbfile_path.unlink()

    frame_times = session_data.frame_times
    data_interfaces = dict()
    for field_data in session_data.fields:
        field = field_data.field
        # Field n of the database is the n-th ScanImage ROI from the top of the page.
        imaging_interface = Moss2026MesoscopeImagingInterface(
            file_paths=file_paths,
            roi_index=field - 1,
            metadata_key=f"fov{field}",
            channel_name=f"Channel {field_data.channel}",  # the channel the lab's pipeline segmented
            verbose=verbose,
        )
        num_frames = imaging_interface.imaging_extractor.get_num_samples()
        if num_frames > len(frame_times):
            raise ValueError(
                f"FOV{field} of {session_name} has {num_frames} frames but only {len(frame_times)} frame times."
            )
        # Every series of the file is on the odor clock, so the frames take the frame times of the session.
        imaging_interface.set_aligned_timestamps(frame_times[:num_frames])
        data_interfaces[f"ImagingFOV{field}"] = imaging_interface
        data_interfaces[f"SegmentationFOV{field}"] = Moss2026SegmentationInterface(
            field_data=field_data, frame_times=frame_times, verbose=verbose
        )
    if df_over_f is not None:
        data_interfaces["DfOverF"] = Moss2026DfOverFInterface(df_over_f, verbose=verbose)
    if pid_interface is not None:
        data_interfaces["PID"] = pid_interface
    data_interfaces["OdorTrials"] = Moss2026OdorTrialsInterface(
        session_data.valve_openings, protocol=session_info["protocol"], verbose=verbose
    )
    if session_data.treadmill is not None:
        data_interfaces["Treadmill"] = Moss2026TreadmillInterface(session_data.treadmill, verbose=verbose)
    if session_data.respiration is not None:
        data_interfaces["Respiration"] = Moss2026RespirationInterface(session_data.respiration, verbose=verbose)

    optional_interfaces = get_optional_stream_interfaces(
        folder_path=scan_folder_path,
        scan_name=session_data.scan_name,
        odor_recording_name=session_data.odor_recording_name,
        streams=list(streams),
        verbose=verbose,
    )
    align_behavior_streams(
        optional_interfaces,
        behavior_file_path=scan_folder_path / f"{session_data.scan_name}_beh_0.h5",
        odor_frame_times=frame_times,
    )
    data_interfaces.update(optional_interfaces)

    converter = ConverterPipe(data_interfaces=data_interfaces, verbose=verbose)
    metadata = converter.get_metadata()

    # The ScanImage epoch is the wall-clock time of the first frame, which is at frame_times[0] on the odor clock.
    first_frame_wall_clock = metadata["NWBFile"]["session_start_time"]
    session_start_time = (first_frame_wall_clock - datetime.timedelta(seconds=float(frame_times[0]))).replace(
        tzinfo=TIME_ZONE
    )
    for section in ("NWBFile", "Devices", "DeviceModels", "Ophys"):
        # The lists of the metadata file replace those of the interfaces instead of being appended to them.
        metadata = dict_deep_update(metadata, {section: metadata_from_file[section]}, append_list=False)
    metadata["NWBFile"].update(
        session_start_time=session_start_time,
        session_id=str(session_data.session),
        session_description=get_session_description(session_info, metadata_from_file["SessionDescriptions"]),
    )
    if session_data.source_notes:
        metadata["NWBFile"]["notes"] = session_data.source_notes
    metadata["Subject"] = get_subject_metadata(
        session_data, subject_metadata=metadata_from_file["Subjects"].get(str(session_data.animal_id))
    )

    nwbfile = converter.create_nwbfile(
        metadata=metadata,
        conversion_options=get_conversion_options(data_interfaces, stub_test=stub_test, nwbfile_path=nwbfile_path),
    )
    add_external_resources(nwbfile)
    configure_and_write_nwbfile(
        nwbfile=nwbfile, nwbfile_path=nwbfile_path, backend_configuration=get_backend_configuration(nwbfile)
    )
    return nwbfile_path


def get_subject_metadata(session_data: SessionData, subject_metadata: dict | None = None) -> dict:
    """The subject: its ID, sex and date of birth from the source, and the fields of the metadata file."""
    subject = dict(
        subject_id=str(session_data.animal_id),
        species="Mus musculus",
        sex=session_data.sex,
        **(subject_metadata or {}),
    )
    if session_data.date_of_birth is not None:
        subject["date_of_birth"] = datetime.datetime.combine(session_data.date_of_birth, datetime.time()).replace(
            tzinfo=TIME_ZONE
        )
    return subject


def session_to_nwb(
    key: dict,
    output_dir_path: str | Path,
    scan_folder_path: str | Path | None = None,
    figshare_dataset_folder_path: str | Path | None = None,
    streams: list[str] = (),
    stub_test: bool = False,
    overwrite: bool = False,
    verbose: bool = False,
) -> Path:
    """Convert the session of a key of odor.MesoMatch, reading the lab's DataJoint database.

    Parameters
    ----------
    key : dict
        A key of odor.MesoMatch, from ``datajoint_reader.get_session_keys``.
    output_dir_path : str or Path
        The folder to write the NWB file to.
    scan_folder_path : str or Path, optional
        The folder of the raw files of the scan. By default, the folder that the lab's ``pipeline`` package gives
        for the scan (``datajoint_reader.get_scan_folder``).
    figshare_dataset_folder_path : str or Path, optional
        The folder of the session in the code and data deposit of Moss et al. (2026), for example
        ``Figure 6/m141_8_1_dataset``, to write its dF/F and, where the deposit has it (mouse 141), its PID signal
        (see ``figshare_reader``). The deposit has these for the block-protocol sessions only.
    streams, stub_test, overwrite, verbose
        See ``write_session``.
    """
    from reimer_arenkiel_lab_to_nwb.moss_2026.datajoint_reader import get_scan_folder, read_session

    session_data = read_session(key)
    if scan_folder_path is None:
        scan_folder_path = get_scan_folder(key)
    df_over_f, pid_interface = None, None
    if figshare_dataset_folder_path is not None:
        key = dict(animal_id=session_data.animal_id, session=session_data.session, scan_idx=session_data.scan_idx)
        df_over_f = read_figshare_dff(
            dataset_folder_path=figshare_dataset_folder_path,
            **key,
            frame_times=session_data.frame_times,
            num_rois=sum(len(field_data.pixel_masks) for field_data in session_data.fields),
        )
        pid = read_figshare_pid(figshare_dataset_folder_path, **key, frame_times=session_data.frame_times)
        if pid is not None:
            pid_interface = Moss2026PIDInterface(
                data=pid[0], timestamps=pid[1], unit="n.a.", description=PID_DESCRIPTION, verbose=verbose
            )
    return write_session(
        session_data=session_data,
        scan_folder_path=scan_folder_path,
        output_dir_path=output_dir_path,
        streams=streams,
        df_over_f=df_over_f,
        pid_interface=pid_interface,
        stub_test=stub_test,
        overwrite=overwrite,
        verbose=verbose,
    )


def get_backend_configuration(nwbfile: NWBFile) -> HDF5BackendConfiguration:
    """The default HDF5 configuration, with the shuffle filter before gzip on the integer data of the raw imaging.

    On the raw imaging of this dataset the shuffle filter makes gzip output about 8% smaller.
    """
    backend_configuration = get_default_backend_configuration(nwbfile=nwbfile, backend="hdf5")
    for dataset_configuration in backend_configuration.dataset_configurations.values():
        if dataset_configuration.dataset_name == "data" and np.dtype(dataset_configuration.dtype).kind in "iu":
            dataset_configuration.compressors = ["shuffle", "gzip"]
            dataset_configuration.compressor_options = None
    return backend_configuration


if __name__ == "__main__":
    from reimer_arenkiel_lab_to_nwb.moss_2026.datajoint_reader import get_session_keys

    output_dir_path = Path("<output folder>")
    session = dict(animal_id=134, session=22)  # the session to convert
    streams = []  # names of optional_streams.OPTIONAL_STREAMS to convert as well

    key = next(key for key in get_session_keys() if all(key[name] == value for name, value in session.items()))
    nwbfile_path = session_to_nwb(
        key=key, output_dir_path=output_dir_path, streams=streams, stub_test=True, overwrite=True, verbose=True
    )
    print(f"Wrote {nwbfile_path}")
