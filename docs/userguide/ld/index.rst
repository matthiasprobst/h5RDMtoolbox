Metadata and validation
=======================

An HDF5 attribute such as ``description`` gives people context for your data.
Linking it to a term such as ``https://schema.org/description`` gives other tools
a shared way to interpret it. The :doc:`quickstart <../../quickstart>` shows how
to annotate an attribute and export it as JSON-LD.

With RDF, you can describe files, groups, datasets, and attributes using
vocabularies relevant to your field. The structural graph describes the HDF5
hierarchy, dimensions, and datatypes. The contextual graph captures the meaning
you add through annotations. Use ``ld.get_ld`` to work with either graph in Python.
Pass a file path or an open file. If you request dataset values for RDF export
or validation, the graph uses the stored values in HDF5.

.. _validate-metadata:

Plan and check your metadata
----------------------------

Agree with your collaborators on which information every dataset should
carry. For example, if every measurement in the quick start must have units,
save the following as ``shapes.ttl`` alongside ``example.h5``.

.. code-block:: turtle

   @prefix sh: <http://www.w3.org/ns/shacl#> .
   @prefix hdf: <http://purl.allotrope.org/ontologies/hdf5/1.8#> .
   @prefix ex: <https://example.org/> .

   ex:DatasetUnits a sh:NodeShape ;
       sh:targetClass hdf:Dataset ;
       sh:property [
           sh:path (hdf:attribute hdf:name) ;
           sh:hasValue "units" ;
           sh:message "Record the units of this dataset." ;
       ] .

Run the check before sharing the file. The report tells you whether the
requirements are met and identifies any HDF5 paths that need attention.

.. code-block:: python

   from h5rdmtoolbox.validation import validate

   report = validate("example.h5", "shapes.ttl")
   print(report.conforms)
   for violation in report.violations:
       print(violation.hdf_path, violation.messages)

Metadata-only validation reads no dataset payloads, including nested datasets
with contextual data predicates. Opt in to scalar values with
``include_scalar_values=True``. Array contents remain in scientific analysis.
Invalid input and engine failures raise exceptions; a failed constraint returns
a nonconforming report. Open file handles stay open and caller graphs are not
modified. Ontology inference defaults to ``none`` and can be enabled explicitly.
