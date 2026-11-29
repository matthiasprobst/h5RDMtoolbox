"""Write JSON-LD resources and metadata into HDF5."""

import json
import pathlib
import warnings
from typing import Dict, Optional, Union

import ontolutils
import rdflib
from ontolutils.classes.utils import split_uri
from rdflib.plugins.shared.jsonld.context import Context

from ..protocols import H5TbxGroup
from ._jsonld_context import _prepare_jsonld_context, resolve_iri


def is_list_of_dict(data) -> bool:
    """Check if a list is a list of dictionaries."""
    return all([isinstance(i, dict) for i in data])


def to_hdf(grp: H5TbxGroup,
           *,
           data: Union[Dict, str] = None,
           source: Union[str, pathlib.Path, ontolutils.Thing] = None,
           predicate: Optional[str] = None,
           context: Dict = None,
           resolve_keys: bool = True) -> None:
    """write json-ld data to group

    .. note::

        Either data (as dict or json string) or source (as filename or ontolutils.Thing) must be given.

    Parameters
    ----------
    grp : H5TbxGroup
        The group to write to
    data : Union[Dict, str] = None
        The data to write either as dictionary or json string
    source : Union[str, pathlib.Path, ontolutils.Thing] = None
        The source file to read from or a Thing object from ontolutils.
    predicate : None
        The predicate to use for the group
    context : Dict = None
        The context to use. It may be given in the data or source file.
        The context dictionary translate the keys in the data to IRIs.
    resolve_keys : bool = False
        If True, the keys in the data are resolved to IRIs using the context.

    Returns
    -------
    None
    """
    if data is None and source is None:
        raise ValueError('Either data or source must be given')

    if data is None:
        if isinstance(source, ontolutils.Thing):
            data = json.loads(source.model_dump_jsonld(resolve_keys=resolve_keys))
        else:
            with open(source, 'r') as f:
                data = json.load(f)
    else:
        if isinstance(data, str):
            data = json.loads(data)
        else:
            assert isinstance(data, dict), f'Expecting dict, got {type(data)}'

    if predicate:
        grp.rdf.predicate = predicate

    data_context = data.pop('@context', None)
    if data_context is None:
        data_context = {}
    if context is not None:
        data_context.update(context)
    data_context['rdfs'] = 'http://www.w3.org/2000/01/rdf-schema#'
    data_context = _prepare_jsonld_context(data_context)
    # data_context['schema'] = 'https://schema.org/'

    ctx = Context(source=data_context)

    if '@graph' in data:
        for graph_entry in data.pop('@graph'):
            # figure out if there's a label:
            label = graph_entry.get('label', None)
            if label is None:
                for k in graph_entry:
                    if k.endswith(':label'):
                        label = graph_entry[k]
                        break

                if label is None:  # still None...
                    _type = graph_entry.get('@type', None)
                    ns, label = split_uri(_type)

            i = 1
            while label in grp:
                i += 1
                label = f'{label}{i}'

            _grp = grp.create_group(label)

            to_hdf(_grp, data=graph_entry, context=data_context)

    for k, v in data.items():
        rdf_predicate = None

        if k in ('@id', 'id'):
            if v.startswith('http'):  # blank nodes should not be written to an HDF5 file!
                grp.rdf.subject = resolve_iri(v, ctx)
            else:
                split_id = v.split(':')
                if len(split_id) == 2:
                    if split_id[0] in ctx.terms:
                        grp.rdf.subject = resolve_iri(v, ctx)
            continue
        elif k == '@type':
            grp.rdf.type = resolve_iri(v, ctx)
            continue
        else:
            # spit predicate:#
            try:
                ns_predicate, value_predicate = split_uri(k)
            except ValueError as _:
                ns_predicate, value_predicate = None, k
            # ns_predicate can be something like None, "schema" or "https://schema.org/"
            if ns_predicate is None:
                _iri = ctx.expand(k)
                if _iri and _iri.startswith('http'):
                    rdf_predicate = _iri
                # rdf_predicate = resolve_iri(k, data_context)  # data_context.get(k, None)
            elif ns_predicate.startswith('http'):
                rdf_predicate = k
            else:
                _iri = ctx.expand(k)
                if _iri and _iri.startswith('http'):
                    rdf_predicate = _iri
                else:
                    rdf_predicate = value_predicate

        if isinstance(v, dict):
            if k not in grp:
                to_hdf(grp.create_group(value_predicate), data=v, predicate=rdf_predicate, context=data_context)

        elif isinstance(v, list):
            if is_list_of_dict(v):
                for i, entry in enumerate(v):
                    # figure out how to name the subgroup
                    # best would be to take the label, if it exists
                    for label_identifier in ('rdfs:label', 'label', 'http://www.w3.org/2000/01/rdf-schema#'):
                        _label = entry.get(label_identifier, None)
                        break

                    if _label is None:
                        if len(v) > 1:
                            label = f'{k}{i + 1}'
                        else:
                            label = k
                    else:
                        try:
                            ns, label = split_uri(_label)
                        except ValueError:
                            ns, label = None, _label
                    if label in grp:
                        sub_h5obj = grp[label]
                    else:
                        try:
                            ns_predicate, rdf_predicate = split_uri(k)
                        except ValueError:
                            ns_predicate, rdf_predicate = None, k
                        if ns_predicate is None:
                            rdf_predicate = data_context.get(k, None)
                        elif ns_predicate.startswith('http'):
                            rdf_predicate = k
                        else:
                            _ns = data_context.get(ns_predicate, None)
                            if _ns is not None:
                                rdf_predicate = f'{_ns}{value_predicate}'
                            else:
                                rdf_predicate = value_predicate

                        # create a group for non-numeric data or if it cannot be identified as such
                        sub_h5obj_type = entry.get('@type', None)

                        def _is_m4i_num_var(_type: str) -> bool:
                            try:
                                ns, key = split_uri(_type)
                            except ValueError:
                                ns, key = None, _type
                            if ns is None:
                                return False
                            return 'm4i' in ns and key == 'NumericalVariable'

                        if sub_h5obj_type is None:
                            sub_h5obj = grp.create_group(label)
                        else:
                            if _is_m4i_num_var(sub_h5obj_type):
                                # get value with sparql query
                                g = rdflib.Graph().parse(data={'@context': data_context, **entry},
                                                         format='json-ld')
                                q = f"""
                                PREFIX m4i: <http://w3id.org/nfdi4ing/metadata4ing#>
                                SELECT ?value
                                WHERE {{
                                    ?s m4i:hasNumericalValue ?value
                                }}
                                """
                                entry.pop('@context', None)
                                qres = g.query(q)
                                assert len(qres) == 1, f'Expecting one result, got {len(qres)}'
                                value_key: str = str(list(qres.bindings[0])[0])
                                value = qres.bindings[0][value_key].value
                                entry.pop(value_key, None)

                                if isinstance(value, str):
                                    warnings.warn(
                                        'Found 4i:NumericalVariable with string value. '
                                        'Converting it to float by default. Better check the creation of you '
                                        'JSON-LD data',
                                        UserWarning)
                                    value = float(value)
                                sub_h5obj = grp.create_dataset(label, data=value)
                            else:
                                sub_h5obj = grp.create_group(label)

                    # sub_h5obj.rdf.predicate = rdf_predicate

                    to_hdf(sub_h5obj, data=entry, context=data_context, predicate=rdf_predicate)
            else:
                grp.attrs[k, data_context.get(k, None)] = v
        else:
            # maybe value_object is a IRI?!
            rdf_object = None
            if isinstance(v, str):
                if v.startswith('http'):
                    value_object = v
                else:
                    try:
                        ns_object, value_object = split_uri(v)
                    except ValueError:
                        ns_object, value_object = None, v
                    if ns_object is None:
                        term = ctx.find_term(ctx.expand(v))
                        if term:
                            rdf_object = term.id
                        # rdf_object = data_context.get(k, None)
                    elif value_object.startswith('http'):
                        rdf_object = k
                    else:
                        _ns = data_context.get(ns_object, None)
                        if _ns is not None:
                            rdf_object = f'{_ns}{value_object}'
                        else:
                            rdf_object = None

            else:
                value_object = v

            if k == '@type' and rdf_object is not None:
                grp.rdf.type = rdf_object
                # grp.attrs.create(name=k, data=rdf_object)
            elif k == '@id':
                grp.rdf.subject = v
                # grp.attrs.create(name=k, data=v)
            else:
                grp.attrs.create(name=value_predicate, data=value_object, rdf_predicate=rdf_predicate,
                                 rdf_object=rdf_object)
