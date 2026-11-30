"""Check a converted NWB file: frame counts, timestamps, the overlay of the ROIs on the raw imaging, the HED
annotations, the external resources and metadata."""

import sys

import numpy as np
from hed.errors import get_printable_issue_string
from ndx_hed.utils.hed_nwb_validator import HedNWBValidator
from pynwb import read_nwb


def get_best_row_offset(mean_frame: np.ndarray, image: np.ndarray, max_offset: int = 40) -> tuple[int, float]:
    """The shift along the rows of the field at which `image` correlates best with `mean_frame`.

    Both arrays are (columns, rows), the axis order of the TwoPhotonSeries. An offset of 0 means the summary image,
    and the ROI masks drawn on it, line up with the raw imaging.
    """
    num_rows = mean_frame.shape[1]
    correlations = {}
    for offset in range(-max_offset, max_offset + 1):
        frame_part = mean_frame[:, max(offset, 0) : num_rows + min(offset, 0)]
        image_part = image[:, max(-offset, 0) : num_rows + min(-offset, 0)]
        correlations[offset] = np.corrcoef(frame_part.ravel(), image_part.ravel())[0, 1]
    best_offset = max(correlations, key=correlations.get)
    return best_offset, correlations[best_offset]


def check_nwbfile(nwbfile_path: str, num_frames_for_mean: int = 100) -> None:
    nwbfile = read_nwb(nwbfile_path)
    print(f"{nwbfile_path}\n  session start: {nwbfile.session_start_time}")
    print(f"  subject: {nwbfile.subject.subject_id}, genotype: {nwbfile.subject.genotype}")
    print(f"  description: {nwbfile.session_description}")

    for photon_series_name, photon_series in nwbfile.acquisition.items():
        if not photon_series_name.startswith("two_photon_series"):
            continue
        field_name = photon_series_name.removeprefix("two_photon_series_")
        fluorescence = nwbfile.processing["ophys"]["fluorescence"][f"fluorescence_{field_name}"]
        average_image = nwbfile.processing["ophys"]["average_images"][f"average_image_{field_name}"].data[:]
        plane_segmentation = nwbfile.processing["ophys"]["image_segmentation"][f"plane_segmentation_{field_name}"]
        frame_shape = photon_series.data.shape[1:]

        timestamps_linked = fluorescence.timestamps is photon_series
        print(
            f"  {field_name}: {photon_series.data.shape[0]} frames of {frame_shape}, "
            f"{fluorescence.data.shape[0]} trace samples of {fluorescence.data.shape[1]} ROIs, "
            f"trace timestamps linked to the raw imaging: {timestamps_linked}"
        )
        print(
            f"    first frame intervals: raw {np.diff(photon_series.timestamps[:3])}, "
            f"traces {np.diff(fluorescence.get_timestamps()[:3])}"
        )
        if average_image.shape != frame_shape:
            print(f"    MISMATCH: average image {average_image.shape} and frames {frame_shape} differ in shape")
            continue
        pixel_masks = plane_segmentation["pixel_mask"][:]
        max_x = max(max(pixel[0] for pixel in mask) for mask in pixel_masks)
        max_y = max(max(pixel[1] for pixel in mask) for mask in pixel_masks)
        print(f"    ROI pixels up to x={max_x}, y={max_y} in frames of {frame_shape}")

        mean_frame = photon_series.data[:num_frames_for_mean].astype("float64").mean(axis=0)
        offset, correlation = get_best_row_offset(mean_frame, average_image)
        print(f"    average image best matches the raw frames at row offset {offset} (r = {correlation:.2f})")

    print(f"  trials: {len(nwbfile.trials)} presentations, columns {list(nwbfile.trials.colnames)}")
    print(f"  odor_valve_openings: {len(nwbfile.intervals['odor_valve_openings'])} rows")
    print(f"  odorants: {sorted(set(nwbfile.trials['odorant'][:]))}")
    for name in ("treadmill_position", "respiration"):
        if name in nwbfile.acquisition:
            print(f"  {name}: {nwbfile.acquisition[name].description}")
    print(f"  treadmill_velocity: {nwbfile.processing['behavior']['treadmill_velocity'].description}")

    hed_metadata = nwbfile.lab_meta_data.get("hed_schema")
    if hed_metadata is None:
        print("  HED: no HED schema in the file")
    else:
        issues = HedNWBValidator(hed_metadata).validate_file(nwbfile)
        print(f"  HED schema {hed_metadata.hed_schema_version}: {len(issues)} validation issues")
        if issues:
            print(get_printable_issue_string(issues))
    if nwbfile.external_resources is None:
        print("  external resources: none")
    else:
        references = nwbfile.external_resources.to_dataframe()
        links = sorted(set(zip(references["key"], references["entity_id"])))
        print(f"  external resources: {', '.join(f'{key} -> {entity_id}' for key, entity_id in links)}")


if __name__ == "__main__":
    for nwbfile_path in sys.argv[1:]:
        check_nwbfile(nwbfile_path)
