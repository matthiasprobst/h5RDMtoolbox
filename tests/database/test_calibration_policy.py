"""Lazy handles retain the scientific read policy of their originating file."""

import numpy as np
import pytest

import h5rdmtoolbox as h5tbx
from h5rdmtoolbox.database import FileDB, ObjDB, find, rdf_find
from h5rdmtoolbox.database.lazy import lazy


@pytest.fixture
def calibrated_file(tmp_path):
    filename = tmp_path / "calibration.h5"
    with h5tbx.File(filename, "w") as h5:
        scale = h5.create_dataset("scale", data=2., attrs={"units": ""})
        offset = h5.create_dataset("offset", data=3., attrs={"units": "m"})
        signal = h5.create_dataset("signal", data=[1., 2.], attrs={"units": "m"})
        signal.attach_data_scale_and_offset(scale, offset)
        signal.rdf.subject = "https://example.org/signal"
    return filename


def test_lazy_calibration_is_file_local(calibrated_file):
    filename = calibrated_file
    with h5tbx.File(filename, decode_calibration=True) as calibrated:
        with h5tbx.File(filename) as stored:
            decoded_handle = lazy(calibrated["signal"])
            stored_handle = lazy(stored["signal"])
    np.testing.assert_allclose(decoded_handle[()].values, [5., 7.])
    np.testing.assert_allclose(stored_handle[()].values, [1., 2.])
    with decoded_handle as signal:
        np.testing.assert_allclose(signal[()].values, [5., 7.])
        np.testing.assert_allclose(signal.values[()], [1., 2.])


@pytest.mark.parametrize("query", [
    lambda h5, filters: h5.find_one(filters),
    lambda h5, filters: h5.find(filters)[0],
    lambda h5, filters: find(h5, filters)[0],
    lambda h5, filters: FileDB.find(h5, filters)[0],
    lambda h5, filters: ObjDB(h5["signal"]).find_one(filters),
    lambda h5, _: rdf_find(h5, rdf_subject="https://example.org/signal")[0],
    lambda h5, _: h5.rdf.find(rdf_subject="https://example.org/signal")[0],
], ids=["find_one", "find", "database_find", "file_db", "dataset_db", "database_rdf", "file_rdf"])
def test_query_results_preserve_calibration(calibrated_file, query):
    with h5tbx.File(calibrated_file, decode_calibration=True) as calibrated:
        with h5tbx.File(calibrated_file) as stored:
            decoded_handle = query(calibrated, {"$name": "/signal"})
            stored_handle = query(stored, {"$name": "/signal"})

    np.testing.assert_allclose(decoded_handle[()].values, [5., 7.])
    np.testing.assert_allclose(stored_handle[()].values, [1., 2.])


def test_query_group_children_preserve_calibration(calibrated_file):
    with h5tbx.File(calibrated_file, decode_calibration=True) as handle:
        root = handle.find_one({"$name": "/"}, objfilter="group")

    np.testing.assert_allclose(root["signal"][()].values, [5., 7.])


def test_reopen_preserves_calibration(calibrated_file):
    handle = h5tbx.File(calibrated_file, decode_calibration=True)
    handle.close()
    handle.reopen("r")
    with handle:
        np.testing.assert_allclose(handle["signal"][()].values, [5., 7.])
        np.testing.assert_allclose(handle["signal"].values[()], [1., 2.])


def test_lazy_dimension_scale_inherits_calibration(calibrated_file):
    with h5tbx.File(calibrated_file, "r+", decode_calibration=True) as handle:
        coordinate = handle["signal"]
        coordinate.make_scale()
        samples = handle.create_dataset("samples", data=[10., 20.])
        samples.dims[0].attach_scale(coordinate)
        lazy_coordinate, = lazy(samples).coords

    np.testing.assert_allclose(lazy_coordinate[()].values, [5., 7.])
