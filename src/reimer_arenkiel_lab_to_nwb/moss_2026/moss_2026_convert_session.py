"""Convert one session of the Moss et al. (2026) mesoscope dataset to NWB."""

import datetime
from pathlib import Path

import numpy as np
from neuroconv import ConverterPipe
from neuroconv.tools.nwb_helpers import (
    HDF5BackendConfiguration,
    configure_and_write_nwbfile,
    get_default_backend_configuration,
)
from neuroconv.utils import dict_deep_update, load_dict_from_file
from pynwb import NWBFile

from reimer_arenkiel_lab_to_nwb.moss_2026.datajoint_utils import (
    TIME_ZONE,
    add_fluorescence,
    add_odor_trials,
    add_plane_segmentation,
    add_respiration,
    add_subject,
    add_summary_images,
    add_treadmill,
    get_frame_times,
    get_ophys_keys,
    get_session_keys,
)
from reimer_arenkiel_lab_to_nwb.moss_2026.interfaces import Moss2026MesoscopeImagingInterface

METADATA_FILE_PATH = Path(__file__).parent / "moss_2026_metadata.yaml"


def get_session_description(session_info: dict, session_descriptions: dict) -> str:
    """The description of the session's protocol, with the dataset of the paper it matches, if any."""
    description = session_descriptions[session_info["protocol"]]
    if "paper_dataset" in session_info:
        description += (
            f" This session matches dataset {session_info['paper_dataset']} in Table 1 of Moss et al. (2026) by its "
            f"number of ROIs ({session_info['num_rois']})."
        )
    return description


def session_to_nwb(
    data_dir_path: str | Path,
    output_dir_path: str | Path,
    key: dict,
    stub_test: bool = False,
    verbose: bool = False,
) -> Path:
    """Convert the session of a DataJoint odor.MesoMatch key and return the path of the NWB file."""
    metadata_from_file = load_dict_from_file(METADATA_FILE_PATH)
    session_name = f"{key['animal_id']}_{key['session']}"
    session_info = metadata_from_file["Sessions"][session_name]

    folder_path = Path(data_dir_path) / session_info["source_folder"]
    file_paths = sorted(folder_path.glob(f"{session_name}_*.tif"))
    if not file_paths:
        raise FileNotFoundError(f"No TIFF files matching '{session_name}_*.tif' in {folder_path}.")

    output_dir_path = Path(output_dir_path) / ("nwb_stub" if stub_test else "")
    output_dir_path.mkdir(parents=True, exist_ok=True)
    nwbfile_path = output_dir_path / f"sub-{key['animal_id']}_ses-{key['session']}.nwb"

    # Only channel 1 was segmented. Field n of the database is the n-th ScanImage ROI from the top of the page.
    ophys_keys = [ophys_key for ophys_key in get_ophys_keys(key) if ophys_key["channel"] == 1]
    frame_times = get_frame_times(key)

    data_interfaces = dict()
    for ophys_key in ophys_keys:
        field = ophys_key["field"]
        interface = Moss2026MesoscopeImagingInterface(
            file_paths=file_paths, roi_index=field - 1, metadata_key=f"fov{field}", verbose=verbose
        )
        num_frames = interface.imaging_extractor.get_num_samples()
        if num_frames > len(frame_times):
            raise ValueError(
                f"FOV{field} of {session_name} has {num_frames} frames but odor.OdorSync has {len(frame_times)} "
                "frame times."
            )
        # Every series of the file is on the odor clock, so the frames take the times of odor.OdorSync.
        interface.set_aligned_timestamps(frame_times[:num_frames])
        data_interfaces[f"ImagingFOV{field}"] = interface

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
        session_id=str(key["session"]),
        session_description=get_session_description(session_info, metadata_from_file["SessionDescriptions"]),
        notes="DataJoint key of this session: " + ", ".join(f"{name}={value}" for name, value in key.items()),
    )

    conversion_options = {
        name: dict(stub_test=stub_test, photon_series_type="TwoPhotonSeries", always_write_timestamps=True)
        for name in data_interfaces
    }
    nwbfile = converter.create_nwbfile(metadata=metadata, conversion_options=conversion_options)

    add_subject(nwbfile, key=key, subject_metadata=metadata_from_file["Subjects"].get(str(key["animal_id"])))
    add_treadmill(nwbfile, key=key)
    add_respiration(nwbfile, key=key)
    add_odor_trials(nwbfile, key=key)
    add_summary_images(nwbfile, ophys_keys=ophys_keys)

    num_rois = 0
    for ophys_key in ophys_keys:
        imaging_plane = nwbfile.imaging_planes[f"imaging_plane_FOV{ophys_key['field']}"]
        plane_segmentation = add_plane_segmentation(nwbfile, imaging_plane=imaging_plane, ophys_key=ophys_key)
        add_fluorescence(nwbfile, plane_segmentation=plane_segmentation, ophys_key=ophys_key, frame_times=frame_times)
        num_rois += len(plane_segmentation)
    if "num_rois" in session_info and num_rois != session_info["num_rois"]:
        raise ValueError(f"{session_name} has {num_rois} ROIs, but the metadata file gives {session_info['num_rois']}.")

    configure_and_write_nwbfile(
        nwbfile=nwbfile, nwbfile_path=nwbfile_path, backend_configuration=get_backend_configuration(nwbfile)
    )
    return nwbfile_path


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
    data_dir_path = Path("E:/Reimer-Arenkiel-CN-data-share")
    output_dir_path = Path("E:/Reimer-Arenkiel-conversion_nwb")
    stub_test = True
    # The sessions with the TIFF files downloaded for the stub test.
    stub_sessions = {(134, 22), (148, 3), (126, 1)}

    for key in get_session_keys():
        if (key["animal_id"], key["session"]) in stub_sessions:
            nwbfile_path = session_to_nwb(
                data_dir_path=data_dir_path,
                output_dir_path=output_dir_path,
                key=key,
                stub_test=stub_test,
                verbose=True,
            )
            print(f"Wrote {nwbfile_path}")
