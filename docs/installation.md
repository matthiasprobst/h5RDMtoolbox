# Installation

Python 3.11 through 3.14 is supported. This guide describes the 3.0 beta.
With the beta dependency available, install from the root of the 3.0 checkout:

```bash
python -m pip install -e .
```

The toolbox requires `ontolutils==1.0.0b1`. If that version is unavailable from
your package index, place a matching checkout of `ontology-utils` alongside
`h5RDMtoolbox` and install both together from the toolbox root:

```bash
python -m pip install -e ../ontology-utils -e .
```

Optional dependencies can be installed with the following extras:

| Extra | Purpose | Development installation |
| --- | --- | --- |
| `catalog` | Catalog stores and SPARQL clients | `python -m pip install -e ".[catalog]"` |
| `notebook` | Rich notebook display | `python -m pip install -e ".[notebook]"` |
| `test` | Test and analysis dependencies | `python -m pip install -e ".[test]"` |
| `docs` | Sphinx documentation tools | `python -m pip install -e ".[docs]"` |

Try the [quick start](quickstart.md) after installing the beta.

To install the published release, run `python -m pip install h5RDMtoolbox` and
use the [documentation for that release](https://h5rdmtoolbox.readthedocs.io/).
