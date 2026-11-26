"""Primary NWBConverter class for this dataset."""
from neuroconv import NWBConverter
from .interfaces.moss_2026_imaging_interface import Moss2026ImagingInterface
from reimer_arenkiel_lab_to_nwb.moss_2026.datajoint_utils import get_imaging_start_time, get_ophys_keys

class Moss2026NWBConverter(NWBConverter):
    """Primary conversion class for my extracellular electrophysiology dataset."""

    data_interface_classes = dict(
        ImagingFOV1Channel1=Moss2026ImagingInterface,
        ImagingFOV2Channel1=Moss2026ImagingInterface,
        ImagingFOV3Channel1=Moss2026ImagingInterface,
        ImagingFOV1Channel2=Moss2026ImagingInterface,
        ImagingFOV2Channel2=Moss2026ImagingInterface,
        ImagingFOV3Channel2=Moss2026ImagingInterface,
    )

    def temporally_align_data_interfaces(self, key: dict = None):
        ophys_keys = get_ophys_keys(key=key)
        for ophys_key in ophys_keys:
            imaging_start_time = get_imaging_start_time(key=ophys_key)
            imaging_interface = self.data_interface_objects[f"ImagingFOV{ophys_key['field']}Channel{ophys_key['channel']}"]
            imaging_interface.set_aligned_starting_time(imaging_start_time)
