"""Cross-entry-point contracts for RDF serialization without remote resources."""

import json

import h5py
import pytest
import rdflib
from rdflib.compare import isomorphic

import h5rdmtoolbox as h5tbx
from h5rdmtoolbox.ld import get_ld, hdf2jsonld, hdf2ttl
from h5rdmtoolbox.ld.hdf.groups import HDF
from h5rdmtoolbox.ld.utils import get_obj_bnode


@pytest.mark.parametrize("file_type", [h5py.File, h5tbx.File])
def test_rdf_traversal_handles_cycles_aliases_and_dangling_links(tmp_path, file_type):
    with file_type(tmp_path / "links.h5", "w") as file:
        group = file.create_group("measurement")
        group.attrs["description"] = "Calibration run"
        group.attrs["RDF_PREDICATE"] = '{"description": "https://example.org/description"}'
        group["back"] = group
        group["missing"] = h5py.SoftLink("/absent")
        file["alias"] = group
        file["root_again"] = file["/"]

        structural = get_ld(file, contextual=False)
        contextual = get_ld(file, structural=False)
        root_node = get_obj_bnode(file["/"], None)
        group_node = get_obj_bnode(file["measurement"], None)
        alias_node = get_obj_bnode(file["alias"], None)
        predicate = rdflib.URIRef("https://example.org/description")
        description = rdflib.Literal("Calibration run")

        for node in (group_node, alias_node):
            assert set(structural.objects(node, HDF.member)) == {node}
            assert (node, predicate, description) in contextual
        assert set(structural.objects(root_node, HDF.member)) == {root_node, group_node, alias_node}
        assert set(contextual.subjects(predicate, description)) == {group_node, alias_node}


@pytest.mark.parametrize("structural,contextual", [(True, True), (True, False), (False, True)])
@pytest.mark.parametrize("fmt", ["ttl", "json-ld"])
def test_serialization_entry_points_preserve_graph(tmp_path, structural, contextual, fmt):
    filename = tmp_path / "measurement.hdf"
    predicate = rdflib.URIRef("https://example.org/vocab/description")
    with h5tbx.File(filename, "w") as h5:
        dataset = h5.create_dataset("temperature", data=[20, 21])
        dataset.attrs["description", predicate] = "Room temperature"

    options = dict(structural=structural, contextual=contextual, file_uri="https://example.org/data#")
    context = {"measurement": "https://example.org/vocab/"}
    expected = get_ld(filename, **options)
    with h5tbx.File(filename) as h5:
        outputs = [h5.serialize(fmt, context=context, **options)]
        if fmt == "json-ld":
            outputs.append(h5.dump_jsonld(context=context, **options))
    outputs.append(h5tbx.serialize(filename, fmt=fmt, **options))
    export = hdf2ttl if fmt == "ttl" else hdf2jsonld
    outputs.append(export(filename, context=context, **options).read_text(encoding="utf-8"))
    if fmt == "json-ld":
        outputs.append(h5tbx.dump_jsonld(filename, context=context, **options))
        assert json.loads(outputs[0])["@context"]["measurement"] == context["measurement"]
    for output in outputs:
        assert isomorphic(expected, rdflib.Graph().parse(data=output, format=fmt))
    assert context == {"measurement": "https://example.org/vocab/"}


def test_jsonld_entry_points_keep_distinct_uri_validation(tmp_h5_file):
    uri = "https://example.org/data/"
    with pytest.raises(ValueError, match="must end with '#'"):
        tmp_h5_file.dump_jsonld(file_uri=uri)
    assert h5tbx.dump_jsonld(tmp_h5_file.hdf_filename, file_uri=uri)
