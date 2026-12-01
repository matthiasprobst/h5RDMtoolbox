Local HDF5 queries
==================

Query one file with ``FileDB``, several files with ``FilesDB``, or an open
object with ``ObjDB``. Results provide lazy access without retaining an open
file. Results from attribute, property, and RDF queries on a file opened with
``decode_calibration=True`` apply the same calibration when you read them.

For indexing and discovery across collections, use :doc:`../catalog/index`.

Find datasets stored in degrees Celsius in the file from the
:doc:`quickstart <../../quickstart>` and read each match:

.. code-block:: python

   from h5rdmtoolbox.database import FileDB

   for dataset in FileDB("example.h5").find({"units": "degree_Celsius"}, objfilter="dataset"):
       print(dataset.name, dataset[:].values)
