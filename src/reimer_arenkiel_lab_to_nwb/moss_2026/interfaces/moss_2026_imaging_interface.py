"""Interface for one field of view of a ScanImage mesoscope (multi-ROI) acquisition."""

from pydantic import FilePath
from neuroconv.datainterfaces import ScanImageImagingInterface
from neuroconv.utils import DeepDict


class Moss2026MesoscopeImagingInterface(ScanImageImagingInterface):
    """One field of view (ScanImage ROI) of a mesoscope acquisition, read with ScanImageMultiROIImagingExtractor.

    ScanImage stacks the fields of a multi-ROI acquisition from top to bottom in each page, with fly-back rows
    between them. The extractor crops the rows of one field using the ROI metadata in the TIFF header. The imaging
    plane gets the pixel size, the field of view and the position of the field from the same metadata.
    """

    display_name = "ScanImage Mesoscope Field Imaging"
    info = "Interface for one field of view of a ScanImage multi-ROI (mesoscope) acquisition."

    def __init__(
        self,
        file_paths: list[FilePath],
        roi_index: int,
        metadata_key: str,
        channel_name: str = "Channel 1",
        verbose: bool = False,
    ):
        """
        Parameters
        ----------
        file_paths : list of FilePath
            The TIFF files of the acquisition, in temporal order.
        roi_index : int
            Position of the field on the page, counted from the top and starting at 0.
        metadata_key : str
            Key of this field in the Ophys metadata.
        channel_name : str, default: "Channel 1"
            The saved ScanImage channel to read. Most sessions save one channel; sub-1716 ses-1 saves two, and
            ScanImage names them "Channel 1" and "Channel 2".
        verbose : bool, default: False
        """
        self._roi_index = roi_index
        super().__init__(file_paths=file_paths, channel_name=channel_name, metadata_key=metadata_key, verbose=verbose)

    @classmethod
    def get_extractor_class(cls):
        from roiextractors import ScanImageMultiROIImagingExtractor

        return ScanImageMultiROIImagingExtractor

    def _initialize_extractor(self, interface_kwargs: dict):
        self.extractor_kwargs = dict(
            file_paths=interface_kwargs["file_paths"],
            channel_name=interface_kwargs["channel_name"],
            roi_index=self._roi_index,
        )
        return self.get_extractor_class()(**self.extractor_kwargs)

    def get_metadata(self) -> DeepDict:
        metadata = super().get_metadata()
        # The device is described in the metadata file, shared by the three fields.
        metadata.pop("Devices", None)

        roi = self.get_extractor_class().get_available_rois(self.source_data["file_paths"][0])[self._roi_index]
        num_rows, num_columns = self.imaging_extractor.get_frame_shape()
        imaging_plane_geometry, photon_series_geometry = get_field_geometry(
            size_xy_um=roi["size_xy_um"], center_xy_um=roi["center_xy_um"], num_rows=num_rows, num_columns=num_columns
        )
        metadata["Ophys"]["ImagingPlanes"][self.metadata_key].update(imaging_plane_geometry)
        metadata["Ophys"]["MicroscopySeries"][self.metadata_key].update(photon_series_geometry)
        return metadata


def get_field_geometry(
    size_xy_um: tuple[float, float], center_xy_um: tuple[float, float], num_rows: int, num_columns: int
) -> tuple[dict, dict]:
    """The pixel size, corner position and field of view of a field, in meters, from its ScanImage scanfield.

    The values are tuples: the converter merges the metadata of its interfaces with `dict_deep_update`, which drops
    repeated values from lists, so a list of equal pixel sizes such as [5e-6, 5e-6] would lose one of them.
    """
    width_um, height_um = size_xy_um
    center_x_um, center_y_um = center_xy_um
    imaging_plane_geometry = dict(
        grid_spacing=(width_um / num_columns * 1e-6, height_um / num_rows * 1e-6),
        grid_spacing_unit="meters",
        origin_coords=((center_x_um - width_um / 2) * 1e-6, (center_y_um - height_um / 2) * 1e-6),
        origin_coords_unit="meters",
        reference_frame=(
            "Corner of the field in the ScanImage scan coordinates, relative to the center of the scan, from the "
            "centerXY and sizeXY of the ROI scanfield converted with SI.objectiveResolution."
        ),
    )
    photon_series_geometry = dict(field_of_view=(width_um * 1e-6, height_um * 1e-6))
    return imaging_plane_geometry, photon_series_geometry
