.. _catalog:

Discover data in catalogs
=========================

Use a catalog to search dataset descriptions across a collection. A catalog
record can describe what a dataset contains and point to where it is available.
Install the ``catalog`` extra to work with local RDF and remote SPARQL stores.

To search for room temperature records, load the JSON-LD export from the
:doc:`quickstart <../../quickstart>` into a local store and query its descriptions.

.. code-block:: python

   from h5rdmtoolbox.catalog import InMemoryRDFStore, SparqlQuery

   store = InMemoryRDFStore("metadata")
   store.upload_file("example.jsonld")
   query = SparqlQuery('''
       SELECT ?dataset ?description WHERE {
           ?dataset <https://schema.org/description> ?description .
           FILTER(CONTAINS(STR(?description), "Room temperature"))
       }
   ''')
   print(query.execute(store).data)

For workflows that combine several stores, register stores explicitly using ``CatalogManager.add_main_rdf_store`` and
``CatalogManager.add_hdf_store``. Use ``InMemoryRDFStore`` for local RDF metadata
and ``HDF5FileStore`` for file registration and access. Query metadata with
``SparqlQuery`` or a remote endpoint with ``RemoteSparqlQuery``.

Validation is explicit. ``CatalogManager.validate_catalog(path)`` returns the
shared SHACL ``ValidationResult`` with ``conforms``, report graph, report text,
and structured violations. Registering shapes on a store does not automatically
validate uploads: pass ``validate=True`` when calling ``upload_file`` to request
validation before insertion. Catalog initialization does not validate implicitly.
