"""Resolve JSON-LD context terms and imports."""

from typing import Dict, List, Optional, Tuple, Union

import rdflib
from ontolutils.classes.utils import split_uri
from ontolutils.namespacelib.hdf5 import HDF5
from rdflib import URIRef
from rdflib.plugins.shared.jsonld.context import Context

from h5rdmtoolbox.utils.download import M4I_CONTEXT_FALLBACK, M4I_CONTEXT_URLS


CONTEXT_PREFIXES = {
    'schema': 'https://schema.org/',
    'prov': 'http://www.w3.org/ns/prov#',
    'foaf': 'http://xmlns.com/foaf/0.1/',
    'rdfs': 'http://www.w3.org/2000/01/rdf-schema#',
    'hdf5': str(HDF5),
    "brick": "https://brickschema.org/schema/Brick#",
    "csvw": "http://www.w3.org/ns/csvw#",
    "dc": "http://purl.org/dc/elements/1.1/",
    "dcat": "http://www.w3.org/ns/dcat#",
    "dcmitype": "http://purl.org/dc/dcmitype/",
    "dcterms": "http://purl.org/dc/terms/",
    "dcam": "http://purl.org/dc/dcam/",
    "doap": "http://usefulinc.com/ns/doap#",
    "geo": "http://www.opengis.net/ont/geosparql#",
    "odrl": "http://www.w3.org/ns/odrl/2/",
    "org": "http://www.w3.org/ns/org#",
    "prof": "http://www.w3.org/ns/dx/prof/",
    "qb": "http://purl.org/linked-data/cube#",
    "sh": "http://www.w3.org/ns/shacl#",
    "skos": "http://www.w3.org/2004/02/skos/core#",
    "sosa": "http://www.w3.org/ns/sosa/",
    "ssn": "http://www.w3.org/ns/ssn/",
    "ssno": "https://matthiasprobst.github.io/ssno#",
    "time": "http://www.w3.org/2006/time#",
    "vann": "http://purl.org/vocab/vann/",
    "void": "http://rdfs.org/ns/void#",
    "wgs": "https://www.w3.org/2003/01/geo/wgs84_pos#",
    "owl": "http://www.w3.org/2002/07/owl#",
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
    "xml": "http://www.w3.org/XML/1998/namespace",
    "m4i": "http://w3id.org/nfdi4ing/metadata4ing#",
    "bibo": "http://purl.org/ontology/bibo/",
    "biro": "http://purl.org/spar/biro/",
    "dcc": "https://ptb.de/dcc/",
    "emmo": "http://emmo.info/emmo#",
    "obo": "http://purl.obolibrary.org/obo/",
    "pims-ii": "http://www.molmod.info/semantics/pims-ii.ttl#",
    "qudt": "http://qudt.org/schema/qudt/",
    "si": "https://ptb.de/si/",
}

CONTEXT_PREFIXES_INV = {v: k for k, v in CONTEXT_PREFIXES.items()}


def resolve_iri(key_or_iri: str, context: Context) -> str:
    """Resolve a key or IRI to a full IRI using the context."""
    assert isinstance(context, Context), f'Expecting Context, got {type(context)}'
    if key_or_iri.startswith('http'):
        return str(key_or_iri)
    if ':' in key_or_iri:
        return context.resolve(key_or_iri)
    try:
        return context.terms.get(key_or_iri).id
    except AttributeError:
        if key_or_iri == 'label':
            return 'http://www.w3.org/2000/01/rdf-schema#label'


def _get_iri_from_prefix(ns: str, context: Union[Dict, Tuple[Dict]]) -> Tuple[Optional[str], Optional[str]]:
    """searches for the IRI of a certain prefix in a context dictionary"""
    if isinstance(context, dict):
        context = [context, ]
    for ctx in context:
        assert isinstance(ctx, dict), f'Expecting dict, got {type(ctx)}'
        if ns.startswith('http'):
            for p, iri in ctx.items():
                if iri == ns:
                    return p, iri
        else:
            iri = ctx.get(ns, None)
            if iri is not None:
                return ns, iri

    # check in known prefix dict:
    if ns.startswith('http'):
        prefix = CONTEXT_PREFIXES_INV.get(ns, None)
    else:
        nsiri = CONTEXT_PREFIXES.get(ns, None)
        if nsiri is None:
            return None, None
        else:
            return ns, nsiri

    if prefix is None:
        return None, None
    return prefix, ns


def process_rdf_key(rdf_name, rdf_value, context, resolve_keys) -> Tuple[URIRef, Dict]:
    """

    Parameters
    ----------
    rdf_name: str
        The name of the object
    rdf_value: str
        subject, predicate or object key
    context: Dict
        The context
    """
    # if there is @import in the context, the key might be defined in there, which make resolving the
    # key unnecessary.
    import_context = context.get('@import', None)
    if import_context is not None:
        import_context = {}

    def _process_attr_predicate(_attr_predicate) -> Tuple[URIRef, Dict]:
        try:
            ns, _key = split_uri(_attr_predicate)
        except ValueError:
            ns, _key = None, _attr_predicate
        known_prefix = CONTEXT_PREFIXES_INV.get(ns, None)
        if known_prefix:
            context[known_prefix] = ns

        if rdf_name != _key:
            if resolve_keys:
                _prefix, _prefix_iri = _get_iri_from_prefix(ns, context)
                if _prefix:
                    context[_prefix] = _prefix_iri
                    predicate_uri = rdflib.URIRef(f'{_prefix_iri}{_key}')
                else:
                    # maybe the implemented context prefix dict can help
                    known_prefix = CONTEXT_PREFIXES_INV.get(ns, None)
                    if known_prefix:
                        context[known_prefix] = ns
                        predicate_uri = rdflib.URIRef(f'{ns}{_key}')
                    else:
                        context[rdf_name] = _attr_predicate
                        predicate_uri = rdflib.URIRef(rdf_name)
            else:
                # use the attr name as jsonld key and put its key with the uri
                # in the context
                context[rdf_name] = _attr_predicate
                predicate_uri = rdflib.URIRef(rdf_name)
        else:
            predicate_uri = rdflib.URIRef(_attr_predicate)
        return predicate_uri, context

    if not import_context:
        return _process_attr_predicate(rdf_value)

    for idata in import_context.values():
        # check if the attribute name is defined in the import context
        iri_candidate = idata.get(rdf_name, None)
        if iri_candidate is None:
            break  # check the next import dict

        # the attr name IS DEFINED in the external import file
        # now, resolve the iri:

        if isinstance(iri_candidate, dict):
            iri_candidate = iri_candidate['@id']
        else:
            assert isinstance(iri_candidate, str), f'Expecting str, got {type(iri_candidate)}'

        # the candidate may already be a full IRI
        # we need to guess the prefix:
        ns_prefix, key = split_uri(iri_candidate)
        # search for ns_prefix in context
        # attr_predicate_uri = _get_iri_from_prefix(ns_prefix, context)  # prefix, prefix_iri
        prefix, prefix_iri = _get_iri_from_prefix(ns_prefix, context)  # prefix, prefix_iri

        if prefix is None:
            attr_predicate_uri = rdflib.URIRef(rdf_value)
        else:
            if resolve_keys:
                context[prefix] = prefix_iri
                attr_predicate_uri = rdflib.URIRef(f'{prefix_iri}{key}')
            else:
                context[rdf_name] = f'{prefix_iri}{key}'
                attr_predicate_uri = rdflib.URIRef(rdf_name)

        return attr_predicate_uri, context

    # the attr name is not defined in the external import file
    return _process_attr_predicate(rdf_value)


def _context_cache_to_dict(context_cache: Dict) -> Dict:
    """Extract a plain JSON-LD context dictionary from an RDFLib context cache."""
    context_data = {}
    for cached_context in context_cache.values():
        if isinstance(cached_context, dict):
            imported_context = cached_context.get('@context', cached_context)
            if isinstance(imported_context, dict):
                context_data.update(imported_context)
    return context_data


def _fallback_import_context(import_source: str) -> Optional[Dict]:
    if str(import_source) in M4I_CONTEXT_URLS:
        return dict(M4I_CONTEXT_FALLBACK)
    return None


def _prepare_jsonld_context(context: Optional[Union[Dict, List]], _seen_imports: Optional[set] = None) -> Dict:
    """Resolve JSON-LD @import entries through the toolbox cache before RDFLib sees them."""
    if _seen_imports is None:
        _seen_imports = set()
    if context is None:
        return {}
    if isinstance(context, list):
        prepared = {}
        for item in context:
            prepared.update(_prepare_jsonld_context(item, _seen_imports))
        return prepared
    if not isinstance(context, dict):
        raise TypeError(f'Expecting dict, list or None for JSON-LD context, got {type(context)}')

    context = dict(context)
    at_import = context.pop('@import', None)
    imported_context = {}
    if at_import is not None:
        from ..utils import download_context
        if isinstance(at_import, str):
            at_import = [at_import]
        for import_source in at_import:
            if import_source in _seen_imports:
                continue
            _seen_imports.add(import_source)
            try:
                downloaded_context = download_context(import_source, timeout=10, max_retries=1)
                imported_context.update(_context_cache_to_dict(downloaded_context._context_cache))
            except Exception:
                fallback_context = _fallback_import_context(import_source)
                if fallback_context is None:
                    raise
                imported_context.update(fallback_context)

    prepared_context = {}
    if imported_context:
        if '@import' in imported_context or '@context' in imported_context:
            prepared_context.update(_prepare_jsonld_context(imported_context, _seen_imports))
        else:
            prepared_context.update(imported_context)
    for key, value in context.items():
        if key == '@context':
            prepared_context.update(_prepare_jsonld_context(value, _seen_imports))
        else:
            prepared_context[key] = value
    return prepared_context
