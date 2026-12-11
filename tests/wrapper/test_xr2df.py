import unittest
import h5py
import numpy as np
import pytest
import xarray as xr

import h5rdmtoolbox as h5tbx
from h5rdmtoolbox.science.xarray_io import HDFArrayAccessor


def test_round_trip_auxiliary_and_shared_scalar_coordinates(tmp_h5_file):
    array = xr.DataArray(
        [[1, 2], [3, 4]], name="signal", dims=("x", "y"),
        coords={
            "x": [0, 1],
            "distance": ("x", [10, 20], {"units": "m"}),
            "altitude": 42,
            "latitude": (("x", "y"), [[45, 46], [47, 48]]),
        },
    )
    tmp_h5_file["signal"] = array
    tmp_h5_file["reference"] = array

    xr.testing.assert_identical(tmp_h5_file["signal"][()], array)
    xr.testing.assert_identical(
        tmp_h5_file["reference"][1, :1], array.isel(x=1, y=slice(1)).rename("reference")
    )


@pytest.mark.parametrize("entry_point", ["accessor", "create_dataset"])
def test_failed_xarray_overwrite_preserves_original(tmp_h5_file, entry_point):
    array = xr.DataArray([1, 2], name="signal", dims="x", coords={"x": [0, 1]})
    tmp_h5_file["signal"] = array
    replacement = array.assign_coords(x=[2, 3])

    with pytest.raises(ValueError, match="different values"):
        if entry_point == "accessor":
            replacement.hdf.to_group(tmp_h5_file, overwrite=True)
        else:
            tmp_h5_file.create_dataset("signal", data=replacement, overwrite=True)

    xr.testing.assert_identical(tmp_h5_file["signal"][()], array)
    assert set(tmp_h5_file) == {"signal", "x"}


def test_invalid_coordinate_write_removes_staged_dataset(tmp_h5_file):
    original = xr.DataArray([1, 2], name="signal", dims="x")
    tmp_h5_file["signal"] = original
    replacement = original.assign_coords(x=[0, 1], unsupported=object())

    with pytest.raises(TypeError):
        replacement.hdf.to_group(tmp_h5_file, overwrite=True)

    xr.testing.assert_identical(tmp_h5_file["signal"][()], original)
    assert set(tmp_h5_file) == {"signal"}


@pytest.mark.parametrize("fail_after_move", [False, True])
def test_install_failure_restores_links_and_coordinate_metadata(tmp_h5_file, monkeypatch, fail_after_move):
    group = tmp_h5_file
    original = group.create_dataset("signal", data=[7, 8])
    coord = group.create_dataset("x", data=[0, 1], attrs={"units": "s"})
    coord.attrs.raw.create("NAME", np.bytes_("time"), dtype="S16")
    original_coord_attrs = dict(coord.attrs.raw)
    replacement = xr.DataArray([4, 5], dims="x", coords={"x": [0, 1], "height": 42})
    move = h5py.Group.move

    def fail_install(self, source, dest):
        if source.startswith("_xarray_staged_") and dest == "signal":
            assert coord.is_scale
            assert len(self[source].dims[0]) == 1
            if fail_after_move:
                move(self, source, dest)
            raise OSError("injected install failure")
        return move(self, source, dest)

    with monkeypatch.context() as patch:
        patch.setattr(h5py.Group, "move", fail_install)
        with pytest.raises(OSError, match="injected install failure"):
            group.create_dataset("signal", data=replacement, overwrite=True)

    assert set(group) == {"signal", "x"}
    assert group["signal"].id == original.id
    assert group["x"].id == coord.id
    assert not coord.is_scale
    assert dict(coord.attrs.raw) == original_coord_attrs
    assert coord.attrs.raw.get_id("NAME").dtype == np.dtype("S16")
    replacement.hdf.to_group(group, "signal", overwrite=True)
    xr.testing.assert_identical(group["signal"][()], replacement.rename("signal").assign_coords(
        x=replacement.x.assign_attrs(units="s")
    ))


@pytest.mark.parametrize("soft_link", [False, True])
def test_failure_after_backup_removal_restores_original_link(tmp_h5_file, monkeypatch, soft_link):
    group = tmp_h5_file
    original = group.create_dataset("target" if soft_link else "signal", data=[7, 8])
    if soft_link:
        group["signal"] = h5py.SoftLink("target")
    replacement = xr.DataArray([4, 5], dims="x", coords={"x": [0, 1]})
    unlink = h5py.Group.__delitem__

    def fail_after_unlink(self, name):
        unlink(self, name)
        if name.startswith("_xarray_backup_"):
            raise OSError("injected backup cleanup failure")

    monkeypatch.setattr(h5py.Group, "__delitem__", fail_after_unlink)
    with pytest.raises(OSError, match="injected backup cleanup failure"):
        replacement.hdf.to_group(group, "signal", overwrite=True)

    assert group["signal"].id == original.id
    link = group.get("signal", getlink=True)
    if soft_link:
        assert set(group) == {"signal", "target"}
        assert isinstance(link, h5py.SoftLink)
        assert link.path == "target"
    else:
        assert set(group) == {"signal"}
        assert isinstance(link, h5py.HardLink)


class TestXr2HDF(unittest.TestCase):

    def test_xr2hdf(self):
        da = xr.DataArray([1, 2, 3], dims='x')
        self.assertIsInstance(da.hdf, HDFArrayAccessor)
        self.assertIsInstance(da.hdf._obj, xr.DataArray)

        with self.assertRaises(AttributeError):
            with h5tbx.File() as h5:
                da.hdf.to_group(h5, name=None)

        da.name = 'test'

        with h5tbx.File() as h5:
            da.hdf.to_group(h5, name=None)
            self.assertTrue('test' in h5)
        with h5tbx.File() as h5:
            da.hdf.to_group(h5, name='my_var')
            self.assertTrue('my_var' in h5)
            da.hdf.to_group(h5, name='my_var', overwrite=True)
            self.assertTrue('my_var' in h5)
            with self.assertRaises(ValueError):
                da.hdf.to_group(h5, name='my_var', overwrite=False)

        dax = da.assign_coords({'x': [1, 2, 3]})

        with h5tbx.File() as h5:
            dax.hdf.to_group(h5, name=None)
            self.assertTrue('test' in h5)
            self.assertTrue('x' in h5)

            dax.hdf.to_group(h5, name=None, overwrite=True)
            self.assertTrue('test' in h5)
            self.assertTrue('x' in h5)
