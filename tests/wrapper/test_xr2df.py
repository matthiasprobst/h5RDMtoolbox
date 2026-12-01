import unittest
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
