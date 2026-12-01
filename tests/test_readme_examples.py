"""Verify the entry-point examples using the code as published."""

from pathlib import Path
import re
import shlex
from textwrap import dedent

import h5py
import pytest
import rdflib
import xarray as xr
from typer.testing import CliRunner

from h5rdmtoolbox_cli import h5tbx


ROOT = Path(__file__).parents[1]
README = (ROOT / 'README.md').read_text(encoding='utf-8')
PYTHON_EXAMPLES = re.findall(r'```python\n(.*?)```', README, re.S)
DESCRIPTION = rdflib.URIRef('https://schema.org/description')


@pytest.fixture
def quickstart(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    namespace = {}
    exec(compile(PYTHON_EXAMPLES[0], 'README quick start', 'exec'), namespace)
    return namespace


def test_quickstart_measurements(quickstart):
    temperature = quickstart['temperature']
    assert isinstance(temperature, xr.DataArray)
    assert temperature.attrs['units'] == 'degree_Celsius'
    assert temperature.mean().item() == 20.5
    with h5py.File('example.h5') as handle:
        assert handle['temperature'][:].tolist() == [20, 21, 19, 22]


def test_metadata_export_example(quickstart):
    exec(compile(PYTHON_EXAMPLES[1], 'README semantic metadata', 'exec'), quickstart)
    command, = re.findall(r'^h5tbx ld dump .+$', README, re.M)
    result = CliRunner().invoke(h5tbx, shlex.split(command)[1:])
    assert result.exit_code == 0, result.output
    graph = rdflib.Graph().parse('example.jsonld', format='json-ld')
    assert set(graph.objects(predicate=DESCRIPTION)) == {
        rdflib.Literal('Room temperature readings')
    }


def test_validation_guide_example(quickstart):
    guide = (ROOT / 'docs/userguide/ld/index.rst').read_text(encoding='utf-8')
    shapes, = re.findall(r'\.\. code-block:: turtle\n\n((?: +[^\n]*\n|\n)+)', guide)
    example, = re.findall(r'\.\. code-block:: python\n\n((?: +[^\n]*\n|\n)+)', guide)

    Path('shapes.ttl').write_text(dedent(shapes), encoding='utf-8')
    code = compile(dedent(example), 'metadata and validation guide', 'exec')
    exec(code, quickstart)
    assert quickstart['report'].conforms
    with h5py.File('example.h5', 'r+') as handle:
        del handle['temperature'].attrs['units']
    exec(code, quickstart)
    assert not quickstart['report'].conforms
    assert quickstart['report'].violations[0].hdf_path == '/temperature'
