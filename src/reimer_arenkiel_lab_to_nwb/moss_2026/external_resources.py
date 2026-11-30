"""Link terms of an NWB file to entries of ontologies and databases, in the HERD (external resources) of the file."""

import warnings

from pynwb import NWBFile

from .odor_trials import EMPTY_CHANNEL_ODORANT, UNLISTED_ODORANT

# The PubChem compound of each odorant, by the name normalize_odorant_name writes: the compound PubChem gives for the
# name. odor.OdorConfig records the isomer of neither anisaldehyde nor isoeugenol; PubChem gives 4-methoxybenzaldehyde
# and (E)-isoeugenol for these names.
ODORANT_PUBCHEM_CIDS = {
    "1,4-cineole": 10106,
    "2-ethylphenol": 6997,
    "2-methylpyrazine": 7976,
    "acetophenone": 7410,
    "allyl sulfide": 11617,
    "anisaldehyde": 31244,
    "anisole": 7519,
    "eugenol": 3314,
    "isoeugenol": 853433,
    "methyl salicylate": 4133,
    "trans-cinnamaldehyde": 637511,
}

# Entity ID (a CURIE with the prefix of bioregistry.io) and URI of the species and of the imaging plane location.
SPECIES_ENTITIES = {
    "Mus musculus": ("NCBITaxon:10090", "http://purl.obolibrary.org/obo/NCBITaxon_10090"),
}
LOCATION_ENTITIES = {
    # Allen Mouse Brain Atlas structure 507.
    "Main olfactory bulb": ("MBA:507", "http://api.brain-map.org/api/v2/data/Structure/507"),
}

ODOR_TABLE_NAMES = ("trials", "odor_valve_openings")


def add_external_resources(nwbfile: NWBFile) -> None:
    """Link the species of the subject, the location of the imaging planes and the odorants to external resources.

    The odorants of the `odorant` column of the trials and odor_valve_openings tables are linked to their PubChem
    compound. The empty channel and channels that odor.OdorConfig does not list have no compound. An odorant without
    an entry in ODORANT_PUBCHEM_CIDS is left unlinked, with a warning.
    """
    herd = nwbfile.get_external_resources()

    if nwbfile.subject is not None and nwbfile.subject.species in SPECIES_ENTITIES:
        entity_id, entity_uri = SPECIES_ENTITIES[nwbfile.subject.species]
        herd.add_ref(
            container=nwbfile.subject,
            attribute="species",
            key=nwbfile.subject.species,
            entity_id=entity_id,
            entity_uri=entity_uri,
        )

    for imaging_plane in nwbfile.imaging_planes.values():
        if imaging_plane.location in LOCATION_ENTITIES:
            entity_id, entity_uri = LOCATION_ENTITIES[imaging_plane.location]
            herd.add_ref(
                container=imaging_plane,
                attribute="location",
                key=imaging_plane.location,
                entity_id=entity_id,
                entity_uri=entity_uri,
            )

    unknown_odorants = set()
    for table_name in ODOR_TABLE_NAMES:
        table = nwbfile.trials if table_name == "trials" else nwbfile.intervals.get(table_name)
        if table is None or "odorant" not in table.colnames:
            continue
        for odorant in sorted(set(table["odorant"][:])):
            if odorant in (EMPTY_CHANNEL_ODORANT, UNLISTED_ODORANT):
                continue
            if odorant not in ODORANT_PUBCHEM_CIDS:
                unknown_odorants.add(odorant)
                continue
            compound_id = ODORANT_PUBCHEM_CIDS[odorant]
            herd.add_ref(
                container=table["odorant"],
                key=odorant,
                entity_id=f"pubchem.compound:{compound_id}",
                entity_uri=f"https://pubchem.ncbi.nlm.nih.gov/compound/{compound_id}",
            )
    if unknown_odorants:
        warnings.warn(
            f"Odorants without a PubChem compound in ODORANT_PUBCHEM_CIDS, left unlinked: {sorted(unknown_odorants)}."
        )
