# HDF5 Research Data Management Toolbox

h5RDMtoolbox is a Python package that helps scientists make their HDF5 data
**Findable, Accessible, Interoperable, and Reusable (FAIR)**. It supports the
research data lifecycle from planning and collecting measurements to analyzing,
sharing, and reusing them. Keep values, units, coordinates, and descriptions
together so that you and your collaborators can understand the data later.

## Installation

This README describes the 3.0 beta. Use Python 3.11 through 3.14 and follow the
[installation guide](docs/installation.md) to set up the beta checkout.
For the published release, run `python -m pip install h5RDMtoolbox` and use the
[versioned documentation](https://h5rdmtoolbox.readthedocs.io/).

## Quick start

Save four room temperature readings with their units and a short description.
Run this example in a fresh directory, since opening `example.h5` in write mode
replaces any file of that name.

```python
import h5rdmtoolbox as h5tbx

with h5tbx.File("example.h5", "w") as h5:
    h5.create_dataset(
        "temperature",
        data=[20, 21, 19, 22],
        attrs={"units": "degree_Celsius", "description": "Room temperature readings"},
    )

with h5tbx.File("example.h5") as h5:
    temperature = h5["temperature"][:]
    print(f"Mean temperature: {temperature.mean().item():.1f} °C")
```

This prints `Mean temperature: 20.5 °C`. The slice is an xarray
`DataArray`, so the readings and their metadata are available together for
further analysis.

## Make your metadata easier to share

When you're ready to share, you can give an existing attribute a standard
meaning. Here, `https://schema.org/description` tells other tools what the
description represents.

```python
with h5tbx.File("example.h5", "r+") as h5:
    h5["temperature"].rdf["description"].predicate = "https://schema.org/description"
```

Export a JSON-LD metadata file to share alongside the measurements. The example
uses a placeholder URL to identify the file. For your own data, use a stable
URL you control.

```bash
h5tbx ld dump example.h5 -o example.jsonld --file-uri https://example.org/room-temperature/
```

## From planning to reuse

For a file another researcher can interpret offline, follow the [calibrated pressure example with a plain h5py reader](docs/userguide/wrapper/index.rst).

| Stage | How h5RDMtoolbox helps |
| --- | --- |
| **Plan** | Decide which metadata, units, and coordinates to record. Express shared requirements as SHACL rules. [Metadata and validation](docs/userguide/ld/index.rst) |
| **Collect** | Store measurements and the context in which they were taken in HDF5. [Scientific HDF5 I/O](docs/userguide/wrapper/index.rst) |
| **Analyze** | Slice labeled arrays, apply calibration, and convert units with xarray and Pint. [Scientific HDF5 I/O](docs/userguide/wrapper/index.rst) |
| **Share** | Validate metadata, export machine-readable descriptions, and deposit files on Zenodo for citation by DOI. [Zenodo publication](docs/userguide/repository/index.rst) |
| **Reuse** | Search existing files by their metadata or discover datasets through RDF catalogs. [Local queries](docs/userguide/database/index.rst), [Catalogs](docs/userguide/catalog/index.rst) |

[Documentation](docs/index.rst) / [API reference](docs/api.rst) /
[Development](docs/development.md) / [Upgrading from 2.x](docs/migration-3.md)

## Citing the package

If you use the package in your work, cite the software using its version-specific
[reserved Zenodo DOI for version 3.0.0b1](https://doi.org/10.5281/zenodo.24625901).

The 2024 paper describes an earlier version of h5RDMtoolbox. It presents the
core ideas that still guide the project, including how HDF5 and metadata
support FAIR research data management throughout the data lifecycle.
[Read the paper in ing.grid](https://www.inggrid.org/article/id/4028/).

Alternatively or additionally, you can consult the `CITATION.cff` file.

Here is the BibTeX entry:

```
@article{probst2024h5rdmtoolbox,
	author = {Matthias Probst, Balazs Pritz},
	title = {h5RDMtoolbox - A Python Toolbox for FAIR Data Management around HDF5},
	volume = {2},
	year = {2024},
	url = {https://www.inggrid.org/article/id/4028/},
	issue = {1},
	doi = {10.48694/inggrid.4028},
	month = {8},
	keywords = {Data management,HDF5,metadata,data lifecycle,Python,database},
	issn = {2941-1300},
	publisher={Universitäts- und Landesbibliothek Darmstadt},
	journal = {ing.grid}
}
```

