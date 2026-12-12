"""Check scale/offset values and the boundary between storage and decoded data."""

import h5py
import numpy as np
import rdflib
import pytest
import xarray as xr

import h5rdmtoolbox as h5tbx
from h5rdmtoolbox.science.calibration import scale_and_offset_decoder


@pytest.mark.parametrize('with_scale,with_offset', [
    (False, False), (True, False), (False, True), (True, True),
])
@pytest.mark.parametrize('reference_kind', ['path', 'dataset'])
def test_decoder_removes_storage_markers(tmp_h5_file, with_scale, with_offset, reference_kind):
    with h5tbx.File(tmp_h5_file.id, decode_calibration=True) as tmp_h5_file:
        scale = tmp_h5_file.create_dataset('scale', data=2., attrs={'units': ''})
        offset = tmp_h5_file.create_dataset('offset', data=3., attrs={'units': 'm'})
        dataset = tmp_h5_file.create_dataset('signal', data=[1., 2.], attrs={'units': 'm'})
        attrs = {'units': 'm', 'IS_DATA_SCALE': True, 'IS_DATA_OFFSET': True}
        if with_scale:
            attrs['DATA_SCALE'] = scale.name if reference_kind == 'path' else scale
        if with_offset:
            attrs['DATA_OFFSET'] = offset.name if reference_kind == 'path' else offset
        source = xr.DataArray([1., 2.], dims=['sample'], coords={'sample': [10, 20]}, attrs=attrs)

        result = scale_and_offset_decoder(source, dataset)

        expected = np.array([1., 2.]) * (2 if with_scale else 1) + (3 if with_offset else 0)
        np.testing.assert_allclose(result.values, expected)
        assert h5tbx.get_ureg().Unit(result.attrs['units']) == h5tbx.get_ureg().Unit('m')
        np.testing.assert_array_equal(result.coords['sample'], [10, 20])
        assert not {'DATA_SCALE', 'DATA_OFFSET', 'IS_DATA_SCALE', 'IS_DATA_OFFSET'} & result.attrs.keys()


def test_decoded_read_preserves_stored_calibration(tmp_h5_file):
    with h5tbx.File(tmp_h5_file.id, decode_calibration=True) as tmp_h5_file:
        scale = tmp_h5_file.create_dataset('scale', data=2., attrs={'units': ''})
        offset = tmp_h5_file.create_dataset('offset', data=3., attrs={'units': 'm'})
        dataset = tmp_h5_file.create_dataset('signal', data=[1., 2.], attrs={'units': 'm'})
        dataset.attach_data_scale_and_offset(scale, offset)
        scale.attrs['IS_DATA_SCALE'] = True
        offset.attrs['IS_DATA_OFFSET'] = True

        np.testing.assert_allclose(dataset[()].values, [5., 7.])
        np.testing.assert_allclose(dataset.values[()], [1., 2.])
        assert dataset.attrs['DATA_SCALE'] == scale.name
        assert dataset.attrs['DATA_OFFSET'] == offset.name
        assert 'IS_DATA_SCALE' not in scale[()].attrs
        assert 'IS_DATA_OFFSET' not in offset[()].attrs
        assert bool(scale.attrs['IS_DATA_SCALE'])
        assert bool(offset.attrs['IS_DATA_OFFSET'])


def test_calibration_is_per_open_file_and_propagates(tmp_path):
    filename = tmp_path / "calibrated.h5"
    with h5tbx.File(filename, "w") as file:
        group = file.create_group("nested")
        scale = group.create_dataset("scale", data=2., attrs={"units": ""})
        offset = group.create_dataset("offset", data=3., attrs={"units": "m"})
        signal = group.create_dataset("signal", data=[1., 2.], attrs={"units": "m"})
        signal.attach_data_scale_and_offset(scale, offset)
    with h5tbx.File(filename) as raw, h5tbx.File(filename, decode_calibration=True) as decoded:
        assert not raw.decode_calibration
        assert decoded.decode_calibration
        for obj in (decoded["nested/signal"], decoded["nested"]["signal"],
                    decoded["nested/signal"].parent["signal"],
                    decoded["nested"].rootparent["nested/signal"]):
            assert obj.decode_calibration
            np.testing.assert_allclose(obj[()].values, [5., 7.])
            np.testing.assert_allclose(obj.values[()], [1., 2.])
        np.testing.assert_allclose(raw["nested/signal"][()].values, [1., 2.])
        assert decoded["nested/signal"].attrs["DATA_SCALE"] == "/nested/scale"


def test_read_independently_written_measurement(tmp_path):
    filename = tmp_path / "instrument.h5"
    with h5py.File(filename, "w") as instrument:
        time = instrument.create_dataset("time", data=[0, 5])
        time.make_scale("time")
        time.attrs["units"] = "s"
        pressure = instrument.create_dataset("pressure", data=[0, 1000])
        pressure.dims[0].attach_scale(time)
        pressure.attrs["units"] = "count"
        pressure.attrs["description"] = "Chamber air pressure"
        pressure.attrs["RDF_PREDICATE"] = '{"description": "https://schema.org/description"}'
        gain = instrument.create_dataset("gain", data=0.01)
        gain.attrs["units"] = "kPa/count"
        pressure.attrs["DATA_SCALE"] = "/gain"

    with h5tbx.File(filename) as raw, h5tbx.File(filename, decode_calibration=True) as decoded:
        counts = raw["pressure"][:]
        assert counts.attrs["units"] == "count"
        np.testing.assert_array_equal(counts.values, [0, 1000])
        np.testing.assert_array_equal(decoded["pressure"].values[:], [0, 1000])
        result = decoded["pressure"][:]
        assert result.dims == ("time",)
        assert result.time.attrs["units"] == "s"
        np.testing.assert_array_equal(result.time.values, [0, 5])
        assert h5tbx.get_ureg().Unit(result.attrs["units"]) == h5tbx.get_ureg().kPa
        np.testing.assert_allclose(result.values, [0, 10])

    graph = h5tbx.get_ld(filename, structural=False)
    assert (None, rdflib.URIRef("https://schema.org/description"),
            rdflib.Literal("Chamber air pressure")) in graph


def test_invalid_calibration_fails_only_on_decoded_read(tmp_path):
    filename = tmp_path / "bad-calibration.h5"
    with h5tbx.File(filename, "w") as file:
        file.create_dataset("signal", data=[1., 2.], attrs={"units": "m", "DATA_SCALE": "/calibration/missing"})
    with h5tbx.File(filename) as file:
        np.testing.assert_allclose(file["signal"][()].values, [1., 2.])
    with h5tbx.File(filename, decode_calibration=True) as file:
        with pytest.raises(ValueError) as error:
            file["signal"][()]
        assert "/signal" in str(error.value)
        assert "/calibration/missing" in str(error.value)
        np.testing.assert_allclose(file["signal"].values[()], [1., 2.])


def test_invalid_calibration_option(tmp_path):
    with pytest.raises(TypeError, match="decode_calibration"):
        h5tbx.File(tmp_path / "unused.h5", "w", decode_calibration="yes")


@pytest.mark.parametrize("gain_dim", ["other", "sample"])
def test_calibration_rejects_misaligned_vectors(tmp_path, gain_dim):
    with h5tbx.File(tmp_path / "vector.h5", "w", decode_calibration=True) as file:
        file["data"] = xr.DataArray([1, 2, 3], dims="sample", coords={"sample": [0, 1, 2]},
                                    attrs={"units": "V"})
        group = file.create_group("calibration")
        group["gain"] = xr.DataArray([2, 3, 4], dims=gain_dim, coords={gain_dim: [1, 2, 3]},
                                     attrs={"units": "m/V"})
        signal = file["data"]
        signal.attach_data_scale_and_offset(group["gain"], None)

        with pytest.raises(ValueError, match="Cannot decode calibration"):
            signal[()]
        np.testing.assert_array_equal(signal.values[()], [1, 2, 3])


def test_aligned_calibration_preserves_shape_units_and_metadata(tmp_path):
    with h5tbx.File(tmp_path / "vector.h5", "w", decode_calibration=True) as file:
        axis = {"sample": [0, 1, 2]}
        file["data"] = xr.DataArray([1, 2, 3], dims="sample", coords=axis,
                                    attrs={"units": "V", "description": "measurement"})
        file["gain"] = xr.DataArray([2, 3, 4], dims="sample", coords={**axis, "instrument": 31},
                                    attrs={"units": "m/V"})
        signal = file["data"]
        signal.attach_data_scale_and_offset(file["gain"], None)

        result = signal[()]
        assert result.dims == ("sample",)
        np.testing.assert_array_equal(result.values, [2, 6, 12])
        np.testing.assert_array_equal(result.sample, axis["sample"])
        assert h5tbx.get_ureg().Unit(result.attrs["units"]) == h5tbx.get_ureg().Unit("m")
        assert result.attrs["description"] == "measurement"
        assert set(result.coords) == {"sample"}
        xr.testing.assert_identical(signal[1:], result.isel(sample=slice(1, None)))
        xr.testing.assert_identical(signal[1], result.isel(sample=1))


def test_calibrated_coordinate_selection_with_ellipsis(tmp_path):
    with h5tbx.File(tmp_path / "coordinate-selection.h5", "w", decode_calibration=True) as file:
        signal = xr.DataArray(
            np.arange(24).reshape(3, 2, 4), dims=("run", "channel", "time"),
            coords={"time": [1, 2, 3, 4], "temperature": (("run", "time"), np.arange(12).reshape(3, 4))},
            attrs={"units": "V"},
        )
        file["signal"] = signal
        file["gain"] = xr.DataArray([1, 2, 3, 4], dims="time", coords={"time": signal.time},
                                    attrs={"units": "m/V"})
        dataset = file["signal"]
        dataset.attach_data_scale_and_offset(file["gain"], None)

        # A fancy selector before an ellipsis must never be compared to the ellipsis.
        selection = (np.array([0, 2]), ..., np.int64(2))
        selected = dataset[selection]
        expected = dataset[()].isel(run=[0, 2], time=2)
        xr.testing.assert_identical(selected, expected)
        np.testing.assert_array_equal(selected.values, signal.values[[0, 2], :, 2] * 3)
