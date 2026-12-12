Share data on Zenodo
====================

Deposit the HDF5 file and its metadata together so others can find, cite,
and reuse the measurements. The :doc:`quickstart <../../quickstart>` produces
``example.h5`` and a JSON-LD description, ``example.jsonld``. Before uploading,
check the files and choose a title, creator list, license, and access settings
for the deposit.

Use ``ZenodoRecord`` to create or open a draft, set its metadata, and upload the
files. The example creates a draft in the Zenodo Sandbox. Set
``ZENODO_SANDBOX_API_TOKEN`` to your Sandbox token and replace the example
creator with your own details.

.. code-block:: python

   from h5rdmtoolbox.repository.zenodo import ZenodoRecord

   record = ZenodoRecord(sandbox=True)
   record.set_metadata({
       "title": "Room temperature readings",
       "version": "1.0.0",
       "description": "Four room temperature readings in degrees Celsius.",
       "creators": [{"name": "Example, Alex"}],
       "upload_type": "dataset",
   })
   record.upload_file("example.h5")
   record.upload_file("example.jsonld")
   print(record.uploads_url)

Each call uploads the selected file. To generate and upload a JSON-LD companion
in one call, use ``record.upload_file("example.h5", auto_map_hdf=True)``.
Review the draft in Zenodo before publishing. A published deposit provides a DOI
for citing the data. To retrieve an existing deposit, open ``ZenodoRecord`` with
its record ID or DOI URL and call ``download_file(filename)``.
