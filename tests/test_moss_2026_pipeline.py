"""Tests of the session data interfaces and the session conversion of Moss et al. (2026), without the database."""

import datetime

import numpy as np
import pytest
from ndx_hed.utils.hed_nwb_validator import HedNWBValidator
from pynwb import NWBHDF5IO, NWBFile, TimeSeries
from pynwb.device import Device
from pynwb.file import Subject
from pynwb.ophys import OpticalChannel

from reimer_arenkiel_lab_to_nwb.moss_2026.datajoint_reader import get_valve_openings
from reimer_arenkiel_lab_to_nwb.moss_2026.external_resources import add_external_resources
from reimer_arenkiel_lab_to_nwb.moss_2026.interfaces import (
    Moss2026OdorTrialsInterface,
    Moss2026SegmentationInterface,
    Moss2026TreadmillInterface,
)
from reimer_arenkiel_lab_to_nwb.moss_2026.moss_2026_convert_session import get_subject_metadata, write_session
from reimer_arenkiel_lab_to_nwb.moss_2026.odor_trials import HED_SCHEMA_VERSION, UNLISTED_ODORANT, get_hed_annotation
from reimer_arenkiel_lab_to_nwb.moss_2026.session_data import FieldData, SessionData, TreadmillData


def make_nwbfile() -> NWBFile:
    nwbfile = NWBFile(
        session_description="test",
        identifier="test",
        session_start_time=datetime.datetime(2022, 7, 21, tzinfo=datetime.timezone.utc),
    )
    device = nwbfile.create_device(name="microscope")
    nwbfile.create_imaging_plane(
        name="imaging_plane_FOV1",
        optical_channel=OpticalChannel(name="green", description="green", emission_lambda=525.0),
        description="plane",
        device=device,
        excitation_lambda=920.0,
        indicator="GCaMP6f",
        location="Main olfactory bulb",
    )
    return nwbfile


def make_session_data(**overrides) -> SessionData:
    values = dict(
        animal_id=134,
        session=22,
        scan_idx=2,
        odor_session=32,
        frame_times=np.arange(10) / 15.0 + 40.0,
        sex="M",
        date_of_birth=datetime.date(2021, 7, 15),
        valve_openings=[],
        fields=[],
    )
    values.update(overrides)
    return SessionData(**values)


def valve_row(start, channel, odorant):
    return dict(
        trial_start_time=start,
        trial_end_time=start + 1.0,
        channel=channel,
        odorant=odorant,
        concentration=None if odorant is None else 0.1,
        solution_date=None if odorant is None else datetime.date(2022, 5, 17),
    )


def test_get_valve_openings_keeps_channels_that_odor_config_does_not_list():
    rows = [valve_row(10.0, channel=1, odorant=None), valve_row(20.0, channel=2, odorant="Eugenol")]
    with pytest.warns(UserWarning, match=r"does not list channels \[1\]"):
        openings = get_valve_openings(rows)
    assert [opening["channel"] for opening in openings] == [1, 2]
    assert openings[0]["odorant"] is None


def test_odor_trials_interface_writes_unlisted_channels_and_presentations():
    openings = get_valve_openings([valve_row(10.0 + 1.004 * index, channel=2, odorant="Eugenol") for index in range(5)])
    with pytest.warns(UserWarning):
        openings += get_valve_openings([valve_row(30.0, channel=1, odorant=None)])
    nwbfile = make_nwbfile()
    Moss2026OdorTrialsInterface(openings).add_to_nwbfile(nwbfile=nwbfile, metadata={})

    valve_table = nwbfile.intervals["odor_valve_openings"].to_dataframe()
    assert len(valve_table) == 6
    unlisted = valve_table[valve_table["channel"] == 1].iloc[0]
    assert unlisted["odorant"] == UNLISTED_ODORANT and np.isnan(unlisted["concentration"])
    trials = nwbfile.trials.to_dataframe()
    assert list(trials["odorant"]) == ["eugenol", UNLISTED_ODORANT]
    assert list(trials["num_valve_openings"]) == [5, 1]
    assert list(trials["HED"]) == [get_hed_annotation("eugenol"), get_hed_annotation(UNLISTED_ODORANT)]
    assert nwbfile.lab_meta_data["hed_schema"].hed_schema_version == HED_SCHEMA_VERSION


def test_external_resources_link_species_location_and_odorants_and_survive_writing(tmp_path):
    openings = get_valve_openings(
        [
            valve_row(10.0, channel=2, odorant="Methyl Salicylate"),
            valve_row(20.0, channel=3, odorant="Empty"),
            valve_row(30.0, channel=4, odorant="Unknown Odorant"),
        ]
    )
    nwbfile = make_nwbfile()
    nwbfile.subject = Subject(subject_id="134", species="Mus musculus", sex="M")
    Moss2026OdorTrialsInterface(openings).add_to_nwbfile(nwbfile=nwbfile, metadata={})
    with pytest.warns(UserWarning, match=r"left unlinked: \['unknown odorant'\]"):
        add_external_resources(nwbfile)

    nwbfile_path = tmp_path / "external_resources.nwb"
    with NWBHDF5IO(nwbfile_path, "w") as io:
        io.write(nwbfile)
    with NWBHDF5IO(nwbfile_path, "r") as io:
        read_nwbfile = io.read()
        references = read_nwbfile.external_resources.to_dataframe()
        hed_issues = HedNWBValidator(read_nwbfile.lab_meta_data["hed_schema"]).validate_file(read_nwbfile)

    linked = sorted(zip(references["key"], references["entity_id"], references["relative_path"]))
    assert linked == [
        ("Main olfactory bulb", "MBA:507", "location"),
        ("Mus musculus", "NCBITaxon:10090", "species"),
        ("methyl salicylate", "pubchem.compound:4133", ""),  # the odorant column of odor_valve_openings
        ("methyl salicylate", "pubchem.compound:4133", ""),  # and of trials
    ]
    assert hed_issues == []


def test_segmentation_interface_writes_masks_images_and_traces_on_the_frame_times():
    field_data = FieldData(
        field=1,
        channel=1,
        pixel_masks=[[(2, 1, 1.0), (3, 1, 1.0)], [(0, 0, 0.5)]],
        traces=np.ones((10, 2)),
        average_image=np.zeros((4, 3)),
        correlation_image=np.zeros((4, 3)),
    )
    frame_times = np.arange(12) / 15.0 + 40.0
    nwbfile = make_nwbfile()
    Moss2026SegmentationInterface(field_data=field_data, frame_times=frame_times).add_to_nwbfile(nwbfile, metadata={})

    ophys = nwbfile.processing["ophys"]
    assert len(ophys["image_segmentation"]["plane_segmentation_FOV1_channel1"]) == 2
    assert ophys["average_images"]["average_image_FOV1_channel1"].data.shape == (4, 3)
    traces = ophys["fluorescence"]["fluorescence_FOV1_channel1"]
    assert traces.data.shape == (10, 2)
    assert np.array_equal(traces.timestamps, frame_times[:10])


def test_segmentation_interface_rejects_traces_longer_than_the_frame_times():
    field_data = FieldData(1, 1, [[(0, 0, 1.0)]], np.ones((10, 1)), np.zeros((2, 2)), np.zeros((2, 2)))
    interface = Moss2026SegmentationInterface(field_data=field_data, frame_times=np.arange(5.0))
    with pytest.raises(ValueError, match="10 trace samples but only 5 frame times"):
        interface.add_to_nwbfile(make_nwbfile(), metadata={})


def test_treadmill_interface_shares_the_behavior_module():
    # The pupil tracking creates the behavior module first; the wheel used to fail creating it again.
    nwbfile = make_nwbfile()
    nwbfile.create_processing_module(name="behavior", description="Processed behavioral data.")
    treadmill_data = TreadmillData(
        position=np.arange(5.0),
        velocity=np.ones(5),
        timestamps=np.arange(5) / 100.0,
        position_description="position",
        velocity_description="velocity",
    )
    Moss2026TreadmillInterface(treadmill_data).add_to_nwbfile(nwbfile=nwbfile, metadata={})
    assert nwbfile.acquisition["treadmill_position"].unit == "counts"
    velocity = nwbfile.processing["behavior"]["treadmill_velocity"]
    assert velocity in nwbfile.acquisition["treadmill_position"].timestamp_link


def test_get_subject_metadata_combines_the_source_and_the_metadata_file():
    subject = get_subject_metadata(make_session_data(), subject_metadata=dict(genotype="Thy1-GCaMP6f (line GP5.11)"))
    assert subject["subject_id"] == "134" and subject["sex"] == "M"
    assert subject["genotype"] == "Thy1-GCaMP6f (line GP5.11)"
    assert subject["date_of_birth"].date() == datetime.date(2021, 7, 15)
    assert subject["date_of_birth"].tzinfo is not None
    assert "date_of_birth" not in get_subject_metadata(make_session_data(date_of_birth=None))


def test_write_session_needs_a_metadata_entry_and_the_tiff_files(tmp_path):
    with pytest.raises(KeyError, match="has no entry under Sessions"):
        write_session(make_session_data(animal_id=999), scan_folder_path=tmp_path, output_dir_path=tmp_path)
    with pytest.raises(FileNotFoundError, match="134_22_00002"):
        write_session(make_session_data(), scan_folder_path=tmp_path, output_dir_path=tmp_path)
