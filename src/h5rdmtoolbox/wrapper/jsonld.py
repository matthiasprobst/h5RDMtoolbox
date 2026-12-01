"""JSON-LD import and export entry points."""

import json
import pathlib
from typing import Dict, List, Optional, Union

import h5py

from ._jsonld_context import (
    CONTEXT_PREFIXES,
    CONTEXT_PREFIXES_INV,
    _context_cache_to_dict,
    _fallback_import_context,
    _get_iri_from_prefix,
    _prepare_jsonld_context,
    process_rdf_key,
    resolve_iri,
)
from ._jsonld_graph import (
    _build_bnode,
    _get_id,
    _to_native,
    build_node_list,
    get_rdflib_graph,
)
from ._jsonld_import import is_list_of_dict, to_hdf


def serialize(source: Union[str, pathlib.Path, h5py.File],
              iri_only=False,
              recursive: bool = True,
              compact: bool = True,
              context: Dict = None,
              blank_node_iri_base: Optional[str] = None,
              structural: bool = True,
              resolve_keys: bool = True,
              skipND: Optional[int] = None) -> str:
    g, ctx = get_rdflib_graph(
        source=source,
        iri_only=iri_only,
        recursive=recursive,
        compact=compact,
        context=context,
        structural=structural,
        resolve_keys=resolve_keys,
        blank_node_iri_base=blank_node_iri_base,
        skipND=skipND)
    return g.serialize(
        format='json-ld',
        context=ctx,
        compact=compact
    )


def dumpd(grp,
          iri_only=False,
          recursive: bool = True,
          compact: bool = True,
          context: Dict = None,
          blank_node_iri_base: Optional[str] = None,
          structural: bool = True,
          resolve_keys: bool = True,
          skipND: Optional[int] = None
          ) -> Union[List, Dict]:
    """If context is missing, return will be a List"""
    s = serialize(grp,
                  iri_only,
                  recursive=recursive,
                  compact=compact,
                  context=context,
                  blank_node_iri_base=blank_node_iri_base,
                  structural=structural,
                  resolve_keys=resolve_keys,
                  skipND=skipND)
    if context:
        for k, v in context.items():
            CONTEXT_PREFIXES_INV[v] = k
    jsonld_dict = json.loads(s)

    if context:
        for k, v in context.items():
            CONTEXT_PREFIXES_INV.pop(v)

    if compact and '@graph' in jsonld_dict:
        compact_graph = make_graph_compact(jsonld_dict['@graph'])
        return {'@context': jsonld_dict.get('@context', {}), '@graph': compact_graph}

    return jsonld_dict


def dumps(grp,
          iri_only=False,
          recursive: bool = True,
          compact: bool = True,
          context: Optional[Dict] = None,
          blank_node_iri_base: Optional[str] = None,
          structural: bool = True,
          resolve_keys: bool = True,
          skipND: Optional[int] = None,
          **kwargs) -> str:
    """Dump a group or a dataset to string."""
    dd = dumpd(
        grp=grp,
        iri_only=iri_only,
        recursive=recursive,
        compact=compact,
        context=context,
        blank_node_iri_base=blank_node_iri_base,
        structural=structural,
        resolve_keys=resolve_keys,
        skipND=skipND
    )
    return json.dumps(dd, **kwargs)


h5dumps = dumps  # alias, use this in future


def dump(grp,
         fp,
         iri_only=False,
         recursive: bool = True,
         compact: bool = True,
         context: Optional[Dict] = None,
         blank_node_iri_base: Optional[str] = None,
         structural: bool = True,
         **kwargs):
    """Dump a group or a dataset to to file."""
    return json.dump(
        dumpd(
            grp, iri_only,
            recursive=recursive,
            compact=compact,
            context=context,
            blank_node_iri_base=blank_node_iri_base,
            structural=structural
        ),
        fp,
        **kwargs
    )


h5dump = dump  # alias, use this in future




def hdf2jsonld(*arge, **kwargs):
    from h5rdmtoolbox.ld import hdf2jsonld
    return hdf2jsonld(*arge, **kwargs)


def make_graph_compact(graph: List[Dict]) -> List[Dict]:
    """make a graph compact, which makes readability better"""

    def resolve_references(item):
        if isinstance(item, dict):
            for key, value in item.items():
                if isinstance(value, dict) and '@id' in value:
                    reference_id = value['@id']
                    for sub_item in graph:
                        if sub_item.get('@id') == reference_id:
                            item[key] = sub_item
                            graph.remove(sub_item)
                            resolve_references(sub_item)
                            break
                elif isinstance(value, list):
                    for i, v in enumerate(value):
                        if isinstance(v, dict) and '@id' in v:
                            reference_id = v['@id']
                            for sub_item in graph:
                                if sub_item.get('@id') == reference_id:
                                    value[i] = sub_item
                                    graph.remove(sub_item)
                                    resolve_references(sub_item)
                                    break
        elif isinstance(item, list):
            for i, value in enumerate(item):
                if isinstance(value, dict):
                    resolve_references(value)

    # Resolve references in each item of the graph
    for item in graph:
        resolve_references(item)
    return graph
