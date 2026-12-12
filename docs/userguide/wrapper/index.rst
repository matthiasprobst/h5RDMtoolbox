Scientific HDF5 I/O
===================

``File``, ``Group`` and ``Dataset`` extend h5py with metadata-aware xarray reads.
The :doc:`quickstart <../../quickstart>` shows how to store measurements with
ordinary HDF5 attributes and work with those measurements as labeled arrays.
Add dimension scales to record where or when samples were taken.

Read a calibrated pressure measurement offline
----------------------------------------------

Run this example in a fresh directory. Store the sensor output in counts, the
sampling times in seconds, and the gain in kilopascals per count. The time
dimension scale and gain reference travel with the samples.

.. code-block:: python

   import h5rdmtoolbox as h5tbx

   with h5tbx.File("measurement.h5", "w") as h5:
       time = h5.create_dataset("time", data=[0, 5], attrs={"units": "s"}, make_scale=True)
       signal = h5.create_dataset(
           "pressure", data=[0, 1000], attach_scales=(time,),
           attrs={"units": "count", "description": "Chamber air pressure"},
       )
       gain = h5.create_dataset("gain", data=0.01, attrs={"units": "kPa/count"})
       signal.attach_data_scale_and_offset(gain, None)

   with h5tbx.File("measurement.h5", decode_calibration=True) as h5:
       pressure = h5["pressure"][:]
       assert pressure.pint.quantify().pint.to("kPa").pint.magnitude.tolist() == [0, 10]

A colleague with only the file and h5py can inspect the same measurement.
Here the stored gain converts counts directly to kPa, with no offset.

.. code-block:: python

   import h5py

   with h5py.File("measurement.h5", "r") as h5:
       signal = h5["pressure"]
       assert signal.attrs["description"] == "Chamber air pressure"
       assert signal.attrs["units"] == "count"
       assert signal[:].tolist() == [0, 1000]
       time = signal.dims[0][0]
       assert time.name == "/time" and time.attrs["units"] == "s"
       assert time[:].tolist() == [0, 5]
       gain = h5[signal.attrs["DATA_SCALE"]]
       assert gain.attrs["units"] == "kPa/count"
       assert (signal[:] * gain[()]).tolist() == [0, 10]

Calibration is disabled by default, scoped to each open file, and preserved by
child objects and lazy query handles. Missing references or incompatible units
raise errors during decoded reads. A missing calibration target is reported with
the measurement path and the referenced path. Existing files need no conversion.

Dimension scales become xarray coordinates. Use ``sel`` and ``isel`` for
coordinate/index selection; unit conversion uses the package Pint registry.
For plotting, normalization and vector operations, operate on the returned xarray
objects directly. Notebook HTML display requires the ``notebook`` extra.
