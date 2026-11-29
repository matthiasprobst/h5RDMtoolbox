"""Public catalog, store and query interfaces."""

from ._initialization import DownloadStatus, database_initialization
from .abstracts import DataStore, MetadataStore, RDFStore, Store
from .manager import (
    CatalogManager,
    _download_catalog_datasets,
    _parse_catalog,
    _query_catalog_from_rdf_store,
    _validate_catalog,
)
from .profiles import IS_VALID_CATALOG_SHACL
from .queries import (
    FederatedQueryResult,
    MetadataStoreQuery,
    Query,
    QueryResult,
    RemoteSparqlQuery,
    SparqlQuery,
)
from .query_templates import GET_ALL_METADATA_CATALOG_DATASETS
from .store_manager import StoreManager
from .stores.hdf5 import HDF5FileStore, HDF5Store
from .stores.memory import InMemoryRDFStore
from .stores.sparql import GraphDB, RemoteSparqlStore
from .utils import WebResource, download


__all__ = (
    "CatalogManager",
    "RemoteSparqlStore",
    "GraphDB",
    "InMemoryRDFStore",
    "QueryResult",
    "MetadataStore",
    "HDF5FileStore",
    "DataStore",
    "RDFStore",
    "SparqlQuery",
    "Store",
    "StoreManager",
    "HDF5Store",
    "Query",
    "RemoteSparqlQuery",
    "FederatedQueryResult",
)
