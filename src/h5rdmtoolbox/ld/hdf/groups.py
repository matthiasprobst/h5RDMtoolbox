from typing import Optional

import h5py
import rdflib
from ontolutils.namespacelib.hdf5 import HDF5
from rdflib import Namespace
from rdflib import RDF

from h5rdmtoolbox.ld._traversal import walk_links
from h5rdmtoolbox.ld.hdf.attributes import process_attribute
from h5rdmtoolbox.ld.hdf.datasets import process_dataset
from h5rdmtoolbox.ld.utils import get_obj_bnode

HDF = Namespace(str(HDF5))


def process_group(
        group,
        graph,
        blank_node_iri_base: Optional[str] = None,
        skipND: int = 1,
):
    """Recursively process HDF5 groups and datasets, adding them to the RDF graph."""
    for visit in walk_links(group):
        item = visit.target
        item_uri = get_obj_bnode(item, blank_node_iri_base=blank_node_iri_base)
        if visit.parent is not None:
            parent_uri = get_obj_bnode(visit.parent, blank_node_iri_base=blank_node_iri_base)
            graph.add((parent_uri, HDF.member, item_uri))
        if visit.is_cycle:
            continue
        if isinstance(item, h5py.Group):
            graph.add((item_uri, RDF.type, HDF.Group))
            graph.add((item_uri, HDF.name, rdflib.Literal(item.name)))
            for attr, value in item.attrs.items():
                process_attribute(name=attr, value=value, graph=graph, parent=item,
                                  parent_uri=item_uri, blank_node_iri_base=blank_node_iri_base)
        elif isinstance(item, h5py.Dataset):
            process_dataset(item, graph, parent_uri=parent_uri, dataset_uri=item_uri,
                            blank_node_iri_base=blank_node_iri_base, skipND=skipND)
