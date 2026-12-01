HDF5 Research Data Management Toolbox
=====================================

h5RDMtoolbox helps scientists make data in HDF5 files Findable, Accessible,
Interoperable, and Reusable (FAIR). It keeps measurements together with their
units, coordinates, and descriptions so those details carry through from
collection to analysis and reuse.

Work through the research data lifecycle
----------------------------------------

* **Plan** what information to capture and agree on
  :ref:`checks for your metadata <validate-metadata>`.
* **Collect** measurements and document them in
  :doc:`self-describing HDF5 files <userguide/wrapper/index>`.
* **Analyze** labeled arrays with xarray and Pint, including coordinates,
  calibration, and units.
* **Share** machine-readable metadata and
  :doc:`deposit files on Zenodo <userguide/repository/index>`.
* **Reuse** data by :doc:`searching local files <userguide/database/index>`
  or :doc:`discovering datasets in a catalog <userguide/catalog/index>`.

The :doc:`quickstart` walks through saving and analyzing four temperature
readings, then shows how to share their metadata.

.. toctree::
   :maxdepth: 2

   installation
   quickstart
   userguide/index
   api

.. toctree::
   :caption: Project information
   :maxdepth: 1

   development
   migration-3
   references
