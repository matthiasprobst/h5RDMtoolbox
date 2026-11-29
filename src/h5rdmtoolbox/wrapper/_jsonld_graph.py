"""Build RDF graphs from HDF5 objects for JSON-LD export."""

import json
import logging
import pathlib
import warnings
from itertools import count
from typing import Dict, List, Optional, Tuple, Union

import h5py
import numpy as np
import rdflib
from ontolutils.classes.utils import split_uri
from ontolutils.namespacelib.hdf5 import HDF5
from pydantic import HttpUrl
from rdflib import Graph, URIRef, BNode, XSD, RDF, SKOS
from rdflib.plugins.shared.jsonld.context import Context

from h5rdmtoolbox.ld.hdf.datatypes import get_datatype
from h5rdmtoolbox.ld.rdf import RDF_TYPE_ATTR_NAME
from ._jsonld_context import _get_iri_from_prefix, process_rdf_key, resolve_iri


_bnode_counter = count()
logger = logging.getLogger('h5rdmtoolbox')


def _build_bnode(simple, blank_node_iri_base: str):
    if blank_node_iri_base:
        if simple:
            return rdflib.URIRef(f'{blank_node_iri_base}N{next(_bnode_counter)}')
        return rdflib.URIRef(rdflib.BNode().n3().replace('_:', f"{blank_node_iri_base}"))
    return rdflib.BNode(value=f'N{next(_bnode_counter)}') if simple else rdflib.BNode()


def _to_native(value):
    """Convert NumPy scalars/arrays to plain Python values."""
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return [_to_native(item) for item in value.tolist()]
    if isinstance(value, list):
        return [_to_native(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_to_native(item) for item in value)
    if isinstance(value, dict):
        return {key: _to_native(item) for key, item in value.items()}
    return value


def build_node_list(g: Graph, data: List, use_simple_bnode_value: bool, blank_node_iri_base: Optional[str]) -> BNode:
    """Build an RDF List from a list of data"""
    # Create an RDF List for flag values
    # initial_node = rdflib.BNode()
    n = len(data)
    # assert n > 1, 'Expecting at least two element in the list'

    initial_node = _build_bnode(use_simple_bnode_value, blank_node_iri_base)

    flag_list = initial_node

    g.add((flag_list, RDF.type, RDF.List))

    # Add flag values to the RDF List
    for i in range(0, n):
        value = _to_native(data[i])
        if isinstance(value, bool):
            flag_node = rdflib.Literal(value, datatype=XSD.boolean)
        elif isinstance(value, int):
            flag_node = rdflib.Literal(int(value), datatype=XSD.integer)
        elif isinstance(value, str):
            flag_node = rdflib.Literal(str(value))
        elif isinstance(value, float):
            flag_node = rdflib.Literal(float(value), datatype=XSD.float)
        else:
            raise TypeError(f'Unsupported type: {type(data[i])}')

        g.add((flag_list, RDF.first, flag_node))
        if i == n - 1:
            flag_list_rest = RDF.nil
        else:
            flag_list_rest = rdflib.BNode(
                value=f'N{next(_bnode_counter)}') if use_simple_bnode_value else rdflib.BNode()
        g.add((flag_list, RDF.rest, flag_list_rest))
        flag_list = flag_list_rest

    # Add type information
    return initial_node


def _get_id(_node, use_simple_bnode_value: bool, blank_node_iri_base: Optional[Dict]) -> Union[URIRef, BNode]:
    """if an attribute in the node is called "@id", use that, otherwise use the node name"""
    _id = _node.rdf.subject  # _node.attrs.get('@id', None)
    # if local is not None:
    #     local = rf'file://{_node.hdf_filename.resolve().absolute()}'
    #     return URIRef(local + _node.name[1:])
    if _id is None:
        return _build_bnode(use_simple_bnode_value, blank_node_iri_base)
        # _id = _node.attrs.get(get_config('uuid_name'),
        #                       local + _node.name[1:])  # [1:] because the name starts with a "/"
    return URIRef(_id)


def get_rdflib_graph(source: Union[str, pathlib.Path, h5py.File],
                     iri_only=False,
                     recursive: bool = True,
                     compact: bool = True,
                     context: Dict = None,
                     structural: bool = True,
                     resolve_keys: bool = True,
                     use_simple_bnode_value: bool = False,
                     blank_node_iri_base: Optional[str] = None,
                     skipND: int = None) -> Tuple[Graph, Dict]:
    """using rdflib graph. This will not write HDF5 dataset data to the graph. Impossible and
     not reasonable as potentially multidimensional"""
    warnings.warn("This function is deprecated. Use `h5tbx.get_ld()` instead", DeprecationWarning)
    if blank_node_iri_base is not None:
        blank_node_iri_base = str(HttpUrl(blank_node_iri_base))
        if not blank_node_iri_base.endswith(("/", "#")):
            raise ValueError("The blank node IRI base must end with a '/' or '#'")
    if skipND is None:
        skipND = 10000
    if isinstance(source, (str, pathlib.Path)):
        from .core import File
        with File(source) as h5:
            return get_rdflib_graph(h5,
                                    iri_only,
                                    recursive=recursive,
                                    compact=compact,
                                    context=context,
                                    resolve_keys=resolve_keys,
                                    blank_node_iri_base=blank_node_iri_base,
                                    skipND=skipND)

    grp = source

    _context = {}
    # if structural:
    _context['hdf5'] = str(HDF5)
    _context.update(context or {})  # = context or {}

    assert isinstance(_context, dict)

    # download jsonld files provided via "@import" in the context:
    at_import = _context.get("@import", None)
    _import_context_data = {}  # here, context data from "@import" entries is stored
    if at_import is not None:
        from ..utils import download_context
        if isinstance(at_import, str):
            at_import = [at_import]
        for c in at_import:
            for k, v in download_context(c)._context_cache.items():
                _import_context_data[c] = v['@context']
                # for _k, _v in v['@context'].items():
                #     if isinstance(_v, str) and _v.startswith("http"):
                #         _context[_k] = _v
                # elif isinstance(_v, dict):
                #     _context[_k] = _v["@id"]
                # _context.update(v['@context'])
            # with open(context_filename, 'r') as f:
            #     data_context.update(json.load(f)['@context'])
            # _context.pop("@import", None)
            # for k, v in _import_context_data[c].items():
            #     if k!="@vocab":
            #         _context.update({k: v})
        _context["@import"] = _import_context_data

    iri_dict = {}

    def _add_node(graph: rdflib.Graph, triple) -> rdflib.Graph:
        logger.debug(f'Add node: {triple}')
        graph.add(triple)
        return graph

    def _add_hdf_node(name, obj, ctx) -> Dict:
        # node = rdflib.URIRef(f'_:{obj.name}')
        if isinstance(obj, h5py.File):
            file_node = _build_bnode(simple=use_simple_bnode_value, blank_node_iri_base=blank_node_iri_base)
            if structural:
                iri_dict['.'] = file_node
                _add_node(g, (file_node, RDF.type, HDF5.File))
                root_group = _build_bnode(simple=use_simple_bnode_value, blank_node_iri_base=blank_node_iri_base)
                iri_dict[name] = root_group
                _add_node(g, (file_node, HDF5.rootGroup, root_group))
                # _add_node(g, (root_group, RDF.type, HDF5.Group))
                # _add_node(g, (root_group, HDF5.name, rdflib.Literal(name)))
                obj_node = root_group
                iri_dict["/"] = root_group

            file_rdf = obj.frdf.type
            if isinstance(file_rdf, list):
                for _type in file_rdf:
                    try:
                        nsp, key = split_uri(_type)
                    except ValueError:
                        nsp, key = None, _type
                    ns_prefix, ns_iri = _get_iri_from_prefix(nsp, _context.get('@import', {}).values())
                    if ns_iri is not None:
                        _context.update({ns_prefix: ns_iri})
                    _add_node(g, (file_node, RDF.type, rdflib.URIRef(_type)))

            # now go through all predicates
            for ak, av in obj.attrs.items():
                attr_predicate = obj.frdf.predicate.get(ak, None)
                if attr_predicate is not None:
                    try:
                        _namespace, _predicate_name = split_uri(attr_predicate)
                    except ValueError:
                        _namespace, _predicate_name = None, attr_predicate
                    if resolve_keys:
                        _rdf_name = _predicate_name
                    else:
                        _rdf_name = ak
                    predicate_uri, ctx = process_rdf_key(
                        rdf_name=_rdf_name,
                        rdf_value=attr_predicate,
                        resolve_keys=resolve_keys,
                        context=ctx)

                    assert isinstance(ctx, dict)

                    _add_node(g, (file_node, predicate_uri, rdflib.URIRef(av)))

                    file_rdf_object = obj.frdf.object.get(ak, None)
                    if file_rdf_object is not None:
                        try:
                            _namespace, _object_name = split_uri(file_rdf_object)
                        except ValueError:
                            _namespace, _object_name = None, file_rdf_object
                        if resolve_keys:
                            _rdf_name = _object_name
                        else:
                            _rdf_name = ak
                        object_uri, ctx = process_rdf_key(
                            rdf_name=_rdf_name,
                            rdf_value=file_rdf_object,
                            resolve_keys=resolve_keys,
                            context=ctx)

                        assert isinstance(ctx, dict)

                        _add_node(g, (rdflib.URIRef(av), RDF.type, object_uri))

            if not structural:
                obj_node = file_node

        else:
            obj_node = iri_dict.get(obj.name, None)
            if obj_node is None:
                obj_node = _get_id(obj, use_simple_bnode_value=use_simple_bnode_value,
                                   blank_node_iri_base=blank_node_iri_base)
                iri_dict[obj.name] = obj_node

        if structural and name != '/':
            parent_name = obj.parent.name
            parent_node = iri_dict.get(parent_name, None)
            if parent_node is not None:
                _add_node(g, (parent_node, HDF5.member, obj_node))

        if isinstance(obj, h5py.Group):
            if structural:
                _add_node(g, (obj_node, RDF.type, HDF5.Group))
                _add_node(g, (obj_node, HDF5.name, rdflib.Literal(obj.name)))

            if obj.name == "/":
                obj = obj[obj.name]

            group_type = obj.rdf.type
            if isinstance(group_type, list):
                for gs in group_type:
                    try:
                        nsp, key = split_uri(gs)
                    except ValueError:
                        nsp, key = None, gs
                    ns_prefix, ns_iri = _get_iri_from_prefix(nsp, _context.get('@import', {}).values())
                    if ns_iri is not None:
                        _context.update({ns_prefix: ns_iri})
                    _add_node(g, (obj_node, RDF.type, rdflib.URIRef(gs)))
            elif group_type is not None:
                try:
                    nsp, key = split_uri(group_type)
                except ValueError:
                    nsp, key = None, group_type
                ns_prefix, ns_iri = _get_iri_from_prefix(nsp, _context.get('@import', {}).values())
                if ns_iri is not None:
                    _context.update({ns_prefix: ns_iri})
                _add_node(g, (obj_node, RDF.type, rdflib.URIRef(group_type)))

        elif isinstance(obj, h5py.Dataset):
            if structural:
                _ndim = obj.ndim
                _add_node(g, (obj_node, RDF.type, HDF5.Dataset))
                _add_node(g, (obj_node, HDF5.name, rdflib.Literal(obj.name)))
                if obj.chunks:
                    chunk_dimension_node = _build_bnode(use_simple_bnode_value, blank_node_iri_base)
                    _add_node(g, (chunk_dimension_node, RDF.type, HDF5.ChunkDimension))
                    _add_node(g, (obj_node, HDF5.chunk, chunk_dimension_node))

                    for ichunk, chunk in enumerate(obj.chunks):
                        dimension_index_node = _build_bnode(use_simple_bnode_value, blank_node_iri_base)
                        _add_node(g, (dimension_index_node, RDF.type, HDF5.DataspaceDimension))
                        _add_node(g, (chunk_dimension_node, HDF5.dimension, dimension_index_node))
                        _add_node(g, (dimension_index_node, HDF5.size,
                                      rdflib.Literal(int(chunk), datatype=XSD.integer)))
                        _add_node(g, (dimension_index_node, HDF5.dimensionIndex,
                                      rdflib.Literal(int(ichunk), datatype=XSD.integer)))

                _add_node(g, (obj_node, HDF5.rank, rdflib.Literal(int(obj.ndim), datatype=XSD.integer)))
                _add_node(g, (obj_node, HDF5.size, rdflib.Literal(int(obj.size), datatype=XSD.integer)))

                if obj.ndim > 0:
                    dataspace_node = _build_bnode(use_simple_bnode_value, blank_node_iri_base)
                    _add_node(g, (dataspace_node, RDF.type, HDF5.SimpleDataspace))
                    for idim, dim in enumerate(obj.shape):
                        dataspace_dimension_node = _build_bnode(use_simple_bnode_value, blank_node_iri_base)
                        _add_node(g, (dataspace_dimension_node, RDF.type, HDF5.DataspaceDimension))
                        _add_node(g, (dataspace_node, HDF5.dimension, dataspace_dimension_node))
                        _add_node(g, (dataspace_dimension_node, HDF5.size,
                                      rdflib.Literal(int(dim), datatype=XSD.integer)))
                        _add_node(g, (dataspace_dimension_node, HDF5.dimensionIndex,
                                      rdflib.Literal(int(idim), datatype=XSD.integer)))
                else:
                    dataspace_node = HDF5.scalarDataspace
                    _add_node(g, (dataspace_node, RDF.type, HDF5.scalarDataspace))
                _add_node(g, (obj_node, HDF5.dataspace, dataspace_node))

                datatype = get_datatype(obj)

                if datatype:
                    _add_node(g, (datatype, RDF.type, HDF5.Datatype))
                    _add_node(g, (obj_node, HDF5.datatype, datatype))

                if obj.dtype.kind == 'S':
                    _add_node(g, (obj_node, HDF5.datatype, rdflib.Literal('H5T_STRING')))
                elif obj.dtype.kind in ('i', 'u'):
                    _add_node(g, (obj_node, HDF5.datatype, rdflib.Literal('H5T_INTEGER')))
                else:
                    _add_node(g, (obj_node, HDF5.datatype, rdflib.Literal('H5T_FLOAT')))

                if _ndim < skipND:
                    if _ndim > 0:
                        _add_node(g, (obj_node, HDF5.value, rdflib.Literal(_to_native(obj.values[()].tolist()))))
                    else:
                        _add_node(g, (obj_node, HDF5.value, rdflib.Literal(_to_native(obj.values[()]))))

            h5_rdf_type = obj.attrs.get(RDF_TYPE_ATTR_NAME, None)
            if h5_rdf_type:
                _add_node(g, (obj_node, RDF.type, rdflib.URIRef(h5_rdf_type)))

            obj_type = obj.rdf.subject
            if obj_type is not None:
                _add_node(g, (obj_node, RDF.type, rdflib.URIRef(obj_type)))

        for ak, av in obj.attrs.raw.items():
            logger.debug(f'Processing attribute "{ak}" with value "{av}"')
            if ak.isupper() or ak.startswith('@'):
                logger.debug(f'Skip attribute "{ak}" because it is upper or starts with "@"')
                continue

            # create a new node for the attribute
            attr_node = _build_bnode(use_simple_bnode_value, blank_node_iri_base)
            logger.debug(f'Create new node for attribute "{ak}": {attr_node}')

            if structural:  # add hdf type and name nodes
                if isinstance(av, str):
                    _add_node(g, (attr_node, RDF.type, HDF5.StringAttribute))
                elif isinstance(av, (int, np.integer)):
                    _add_node(g, (attr_node, RDF.type, HDF5.IntegerAttribute))
                elif isinstance(av, (float, np.floating)):
                    _add_node(g, (attr_node, RDF.type, HDF5.FloatAttribute))
                else:
                    _add_node(g, (attr_node, RDF.type, HDF5.Attribute))
                attr_def: str = obj.rdf[ak].definition
                if attr_def:
                    _add_node(g, (attr_node, HDF5.name, rdflib.Literal(ak)))
                    _add_node(g, (attr_node, SKOS.definition, rdflib.Literal(attr_def)))
                    if 'skos' not in ctx:
                        ctx['skos'] = 'http://www.w3.org/2004/02/skos/core#'
                else:
                    _add_node(g, (attr_node, HDF5.name, rdflib.Literal(ak)))

            list_node = None
            attr_literal = None
            # determine the attribute type and select respective RDF literal type
            if isinstance(av, str):
                if av.startswith('http'):
                    attr_literal = rdflib.Literal(av, datatype=XSD.anyURI)
                else:
                    attr_literal = rdflib.Literal(av)
            elif isinstance(av, (int, np.integer)):
                attr_literal = rdflib.Literal(int(av), datatype=XSD.integer)
            elif isinstance(av, (float, np.floating)):
                attr_literal = rdflib.Literal(float(av), datatype=XSD.float)
            elif isinstance(av, list) or isinstance(av, np.ndarray):
                if isinstance(av, np.ndarray):
                    list_node = build_node_list(g, av.tolist(),
                                                use_simple_bnode_value=use_simple_bnode_value,
                                                blank_node_iri_base=blank_node_iri_base)
                else:
                    list_node = build_node_list(g, av,
                                                use_simple_bnode_value=use_simple_bnode_value,
                                                blank_node_iri_base=blank_node_iri_base)
            elif isinstance(av, (h5py.Dataset, h5py.Group)):
                attr_literal = rdflib.Literal(av.name)
            else:
                try:
                    attr_literal = rdflib.Literal(json.dumps(_to_native(av)))
                except TypeError as e:
                    logger.debug(f'Could not serialize {av} to JSON. Will apply str(). Error: {e}')
                    attr_literal = rdflib.Literal(str(av))

            if attr_literal:
                logger.debug(f'Literal for attribute "{ak}": {attr_literal}')

            # add node for attr value
            if attr_literal and structural:
                _add_node(g, (attr_node, HDF5.value, attr_literal))

            # attr type:
            if structural:
                _add_node(g, (obj_node, HDF5.attribute, attr_node))

            # no process the predicate:
            attr_predicate = obj.rdf.predicate.get(ak, None)
            logger.debug(f'Predicate for attribute "{ak}": "{attr_predicate}"')

            if attr_predicate is not None:
                try:
                    _namespace, _predicate_name = split_uri(attr_predicate)
                except ValueError:
                    _namespace, _predicate_name = None, attr_predicate
                if resolve_keys:
                    _rdf_name = _predicate_name
                else:
                    _rdf_name = ak
                predicate_uri, ctx = process_rdf_key(
                    rdf_name=_rdf_name,
                    rdf_value=attr_predicate,
                    resolve_keys=resolve_keys,
                    context=ctx)

                assert isinstance(ctx, dict)

            attr_object = obj.rdf.object.get(ak, None)

            if isinstance(attr_object, dict):

                def _create_obj_node(_node, _pred, _val):
                    """RDF obj is a thing. create and assign nodes"""
                    _type = _val.pop('@type', None)
                    _id = _val.pop('@id', None)

                    # init new node:
                    if _id:
                        _sub_obj_node = rdflib.URIRef(resolve_iri(_id, context=attr_context))
                    else:
                        _sub_obj_node = rdflib.BNode(
                            value=f'N{next(_bnode_counter)}') if use_simple_bnode_value else rdflib.BNode()

                    _add_node(g, (_sub_obj_node, RDF.type, rdflib.URIRef(resolve_iri(_type, context=attr_context))))
                    # the new node is a member of the object node
                    _add_node(g, (_node, _pred, _sub_obj_node))

                    # there might be graph...better not... not covered at the moment...
                    def _parse_val(_k, _v):
                        if isinstance(_v, dict):
                            _create_obj_node(_sub_obj_node, rdflib.URIRef(resolve_iri(_k, context=attr_context)),
                                             _v)
                        else:
                            _k_pred = resolve_iri(_k, context=attr_context)
                            if _k_pred:
                                _add_node(g, (_sub_obj_node, rdflib.URIRef(_k_pred), rdflib.Literal(_to_native(_v))))

                    for k, v in _val.items():
                        if isinstance(v, list):
                            for __v in v:
                                _parse_val(k, __v)
                        else:
                            _parse_val(k, v)

                _attr_context: Optional[dict] = attr_object.pop('@context', None)
                attr_context: Context = Context(source=_attr_context)
                if _attr_context:
                    _context.update(_attr_context)

                _create_obj_node(obj_node, predicate_uri, attr_object)

                attr_object = None

            # attr_def = obj.attrsdef.get(ak, None)
            attr_def = obj.rdf[ak].definition  # .get(ak, None)
            if attr_def:
                _add_node(g, (attr_node, SKOS.definition, rdflib.Literal(attr_def)))

            if structural:
                if attr_object:
                    _add_node(g, (attr_node, HDF5.value, rdflib.URIRef(attr_object)))
                if isinstance(attr_object, str) and attr_object.startswith("http"):
                    _add_node(g, (rdflib.URIRef(attr_object), SKOS.prefLabel, rdflib.Literal(_to_native(av))))
                if list_node:
                    _add_node(g, (attr_node, HDF5.value, list_node))

            if attr_predicate is not None and attr_object is not None:
                # predicate and object given
                _add_node(g, (obj_node, predicate_uri, rdflib.URIRef(attr_object)))
            # elif attr_predicate is None and attr_object is not None and structural:
            #     # only object given
            #     _add_node(g, (obj_node, HDF5.value, rdflib.URIRef(attr_object)))
            elif attr_predicate is not None and attr_object is None:
                # only predicate given
                if attr_literal:
                    _add_node(g, (obj_node, predicate_uri, attr_literal))
                elif list_node:
                    _add_node(g, (obj_node, predicate_uri, list_node))

        return _context

    g = Graph()

    _add_hdf_node(grp.name, grp, _context)

    class HDFVisitor:

        def __init__(self, ctx):
            self.ctx = ctx

        def __call__(self, name, obj):
            logger.debug(f'Visiting {name} ({obj})')
            self.ctx = _add_hdf_node(name, obj, self.ctx)

    visitor = HDFVisitor(_context)

    if recursive:
        grp.visititems(visitor)

    _context = visitor.ctx
    _context.pop('@import', None)

    return g, _context
