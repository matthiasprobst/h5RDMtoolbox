# Migrating to the 3.0 API

Existing HDF5 data and RDF annotations stay readable. Python APIs deliberately
change in the unreleased 3.0 API.

## Metadata and validation

Remove `use(...)`, `Convention`, standard-attribute registration and dynamically
injected creation keywords. Supply metadata through `attrs={"units": "m"}` or
`dataset.attrs["units"] = "m"`. Units are interpreted during scientific operations;
writing metadata no longer invokes a convention validator.

Replace `Layout` specifications with SHACL files. Use
`validation.validate(path, shapes_path)` explicitly after preparing data.
Required names/counts, ranks/dimensions, datatypes, compression and metadata map
to structural RDF constraints. Arbitrary Python validation callbacks need manual
migration; numerical array analysis belongs in scientific analysis code.
Validation does not modify files or enforce checks during writes or publication.

## Repository uploads

`record.upload_file(path)` now uploads only the selected file. To retain the
previous automatic JSON-LD upload for HDF5 files, pass `auto_map_hdf=True`.
An explicit `metamapper` still generates and uploads its companion.

## Scientific reads

`dataset[...]` returns xarray values with coordinates and metadata.
`dataset.values[...]` returns stored NumPy values. Replace convention-selected
scale/offset decoding with `File(path, decode_calibration=True)`; default is False.
The option is local to the open file, including its child objects and lazy results.
Custom data transformations can operate directly on the returned xarray object.

## Removed features

The HTTP server, Qt GUI, MongoDB adapter, graph metrics/visualization, custom
plotting, vector/magnitude/normalization accessors and CSV/YAML constructors are
removed. Use pandas for CSV, ordinary HDF5 creation calls for construction,
xarray/Pint for analysis, and matplotlib/RDFLib for visualization and metrics.
Local HDF5 queries, SPARQL, catalogs and Zenodo publication remain available.
Old releases remain accessible at the v2.9.0 tag.

## Catalog SQL adapter

The incomplete `HDF5SqlDB` adapter and the `SQLQuery`, `DataStoreQuery` and
`DatabaseResource` types are removed, including their `catalog.core` exports.
There is no built-in SQL replacement or automatic SQLite database migration.
Existing HDF5 files and RDF metadata are unaffected.

Use `catalog.HDF5FileStore` for file registration and access, `catalog.SparqlQuery`
for RDF metadata discovery, and `database.FileDB` or `database.FilesDB` for local
HDF5 queries. These APIs do not accept SQL syntax. Register catalog stores
explicitly with `add_main_rdf_store` and `add_hdf_store`; `CatalogManager` does not
create a default data store. Applications that depend on a SQLite index must
manage it separately.

## Initialization and installation

Use `h5rdmtoolbox.models` in place of `ontolutils.ex` when constructing DCAT,
FOAF or PROV models for Toolbox integrations. The Toolbox requires ontolutils 1.x.
The model package covers the catalog and Zenodo workflows. Use Ontolutils
`Thing` models or IRIs for references to other ontology resources.

Python 3.11 is now the minimum supported version. Upgrade Python 3.10
environments before installing the 3.0 development checkout; Python 3.10 reached
[end of life on October 1, 2026](https://devguide.python.org/versions/).

Imports no longer create application directories or clean caches. Directory
creation and cache cleanup happen explicitly. Notebook display uses the optional
`notebook` extra; catalog dependencies use `catalog`. Global plotting options and
convention configuration keys are removed. The source package lives under src;
install the editable project before running examples or tests.
