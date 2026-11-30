"""Tests of the parts of the Moss et al. (2026) conversion that need neither the DataJoint database nor the TIFFs."""

import datetime

import numpy as np
from neuroconv.utils import load_dict_from_file
from pynwb import NWBFile
from pynwb.device import Device
from pynwb.ophys import OpticalChannel, TwoPhotonSeries

from neuroconv.utils import dict_deep_update

from reimer_arenkiel_lab_to_nwb.moss_2026.datajoint_reader import get_pixel_mask
from reimer_arenkiel_lab_to_nwb.moss_2026.interfaces.moss_2026_imaging_interface import get_field_geometry
from reimer_arenkiel_lab_to_nwb.moss_2026.moss_2026_check_nwbfile import get_best_row_offset
from reimer_arenkiel_lab_to_nwb.moss_2026.moss_2026_convert_session import (
    METADATA_FILE_PATH,
    get_backend_configuration,
    get_session_description,
)
from reimer_arenkiel_lab_to_nwb.moss_2026.odor_trials import (
    EMPTY_CHANNEL_ODORANT,
    HED_SCHEMA_VERSION,
    UNLISTED_ODORANT,
    get_hed_annotation,
    group_valve_openings,
    normalize_odorant_name,
)


# The odorants of the published DANDI:001170, as normalize_odorant_name writes them.
PUBLISHED_ODORANTS = [
    "1,4-cineole",
    "2-ethylphenol",
    "2-methylpyrazine",
    "acetophenone",
    "allyl sulfide",
    "anisaldehyde",
    "anisole",
    "eugenol",
    "isoeugenol",
    "methyl salicylate",
    "trans-cinnamaldehyde",
]


def make_opening(start_time, channel, odorant="eugenol"):
    return dict(start_time=start_time, stop_time=start_time + 1.0, channel=channel, odorant=odorant)


def test_group_valve_openings_merges_consecutive_openings_of_one_channel():
    # A 5 s presentation is five 1 s openings separated by a few milliseconds.
    openings = [make_opening(10.0 + 1.004 * index, channel=2) for index in range(5)]
    presentations = group_valve_openings(openings)
    assert len(presentations) == 1
    assert presentations[0]["start_time"] == 10.0
    assert presentations[0]["stop_time"] == openings[-1]["stop_time"]
    assert presentations[0]["num_valve_openings"] == 5
    assert presentations[0]["odorant"] == "eugenol"


def test_group_valve_openings_keeps_separate_presentations_apart():
    openings = [
        make_opening(10.0, channel=2),
        make_opening(12.0, channel=3, odorant="acetophenone"),  # a second odor after a 1 s gap
        make_opening(30.0, channel=2),  # the next presentation of the first odor
    ]
    presentations = group_valve_openings(openings)
    assert [presentation["start_time"] for presentation in presentations] == [10.0, 12.0, 30.0]
    assert all(presentation["num_valve_openings"] == 1 for presentation in presentations)


def test_group_valve_openings_handles_channels_open_at_the_same_time():
    openings = [make_opening(10.0, channel=2), make_opening(10.5, channel=3), make_opening(11.003, channel=2)]
    presentations = group_valve_openings(openings)
    assert [(p["channel"], p["num_valve_openings"]) for p in presentations] == [(2, 2), (3, 1)]


def test_normalize_odorant_name():
    assert normalize_odorant_name("2-methypyrazine") == "2-methylpyrazine"
    assert normalize_odorant_name("Anisole") == normalize_odorant_name("anisole") == "anisole"
    assert normalize_odorant_name("Methyl Salicylate") == "methyl salicylate"


def test_get_hed_annotation_is_valid_hed_for_every_odorant():
    from hed.errors import get_printable_issue_string
    from hed.models import HedString
    from hed.schema import load_schema_version

    hed_schema = load_schema_version(HED_SCHEMA_VERSION)
    for odorant in [*PUBLISHED_ODORANTS, EMPTY_CHANNEL_ODORANT, UNLISTED_ODORANT]:
        annotation = get_hed_annotation(odorant)
        issues = HedString(annotation, hed_schema).validate()
        assert not issues, get_printable_issue_string(issues)
    assert get_hed_annotation("1,4-cineole").endswith("Label/1-4-cineole")
    assert "Experimental-stimulus" in get_hed_annotation("methyl salicylate")
    assert "Experimental-stimulus" not in get_hed_annotation(EMPTY_CHANNEL_ODORANT)
    assert get_hed_annotation(UNLISTED_ODORANT).endswith("Label/not-listed-in-odor-OdorConfig")


def test_get_pixel_mask_uses_columns_as_x():
    # The DataJoint masks index a (rows, columns) image in column-major order.
    image_shape = (4, 3)
    image = np.zeros(image_shape)
    image[1, 2] = 1.0
    flat_index = np.ravel_multi_index((1, 2), image_shape, order="F")
    pixel_mask = get_pixel_mask(pixels=np.array([[flat_index]]), weights=np.array([[0.5]]), image_shape=image_shape)
    assert pixel_mask == [(2, 1, 0.5)]
    # The images and frames are stored as (columns, rows), so x indexes the first axis.
    x, y, _ = pixel_mask[0]
    assert image.T[x, y] == 1.0


def test_get_best_row_offset_finds_a_shifted_image():
    rng = np.random.default_rng(0)
    image = rng.random((20, 120))
    assert get_best_row_offset(image, image)[0] == 0
    shifted_frame = np.roll(image, 17, axis=1)
    assert get_best_row_offset(shifted_frame, image)[0] == 17


def test_metadata_file_covers_every_session():
    metadata = load_dict_from_file(METADATA_FILE_PATH)
    assert len(metadata["Sessions"]) == 12
    for session_name, session_info in metadata["Sessions"].items():
        # YAML reads an unquoted key such as 134_22 as the integer 13422.
        assert isinstance(session_name, str), session_name
        assert session_info["protocol"] in metadata["SessionDescriptions"], session_name
        assert ("paper_dataset" in session_info) == ("num_rois" in session_info), session_name
        assert get_session_description(session_info, metadata["SessionDescriptions"])
    # The YAML anchors give the three fields the same plane metadata, each with its own name.
    planes = metadata["Ophys"]["ImagingPlanes"]
    assert [plane["name"] for plane in planes.values()] == [f"imaging_plane_FOV{field}" for field in (1, 2, 3)]
    assert all(plane["indicator"] == "GCaMP6f" for plane in planes.values())


def test_get_backend_configuration_shuffles_integer_imaging_data():
    nwbfile = NWBFile(
        session_description="test",
        identifier="test",
        session_start_time=datetime.datetime(2022, 7, 21, tzinfo=datetime.timezone.utc),
    )
    device = Device(name="microscope")
    nwbfile.add_device(device)
    imaging_plane = nwbfile.create_imaging_plane(
        name="plane",
        optical_channel=OpticalChannel(name="green", description="green", emission_lambda=525.0),
        description="plane",
        device=device,
        excitation_lambda=920.0,
        indicator="GCaMP6f",
        location="olfactory bulb",
    )
    nwbfile.add_acquisition(
        TwoPhotonSeries(
            name="two_photon_series",
            data=np.zeros((10, 12, 40), dtype="int16"),
            imaging_plane=imaging_plane,
            rate=15.0,
            unit="n.a.",
        )
    )
    backend_configuration = get_backend_configuration(nwbfile)
    configuration = backend_configuration.dataset_configurations["acquisition/two_photon_series/data"]
    assert configuration.compressors == ["shuffle", "gzip"]


def test_field_geometry_survives_the_converter_metadata_merge():
    # sub-148 ses-3, FOV1: 600 x 2300 um over 120 columns and 460 rows, square pixels of 5 um.
    imaging_plane_geometry, photon_series_geometry = get_field_geometry(
        size_xy_um=(600.0, 2300.0), center_xy_um=(250.0, -50.0), num_rows=460, num_columns=120
    )
    # ConverterPipe.get_metadata merges the metadata of each interface into an empty dict this way.
    merged = dict_deep_update({}, dict(plane=imaging_plane_geometry, series=photon_series_geometry))
    assert np.allclose(merged["plane"]["grid_spacing"], (5e-6, 5e-6))
    assert np.allclose(merged["plane"]["origin_coords"], (-50e-6, -1200e-6))
    assert np.allclose(merged["series"]["field_of_view"], (600e-6, 2300e-6))
