"""dataset decoders"""

import json

import h5py
import numpy as np
import xarray as xr
import pint_xarray  # registers the xarray Pint accessor

from .. import consts, protected_attributes
from .._cfg import get_config, get_ureg


def _select_calibration_operand(operand, dataset, selection, signal):
    """Apply the signal selection to the corresponding calibration axes."""
    if protected_attributes.XARRAY_COORDINATES in dataset.attrs:
        dims = json.loads(dataset.attrs.raw[protected_attributes.XARRAY_COORDINATES])["dims"]
    else:
        dims = [
            axis[0].name.rsplit("/", 1)[-1] if len(axis) else f"dim_{index}"
            for index, axis in enumerate(dataset.dims)
        ]
    selectors = list(selection if isinstance(selection, tuple) else (selection,))
    if any(index is Ellipsis for index in selectors):
        ellipsis = next(i for i, index in enumerate(selectors) if index is Ellipsis)
        selectors[ellipsis:ellipsis + 1] = [slice(None)] * (dataset.ndim - len(selectors) + 1)
    selectors.extend([slice(None)] * (dataset.ndim - len(selectors)))
    indices = dict(zip(dims, selectors))
    sizes = dict(zip(dims, dataset.shape))
    for dim in operand.dims:
        if dim not in sizes or operand.sizes[dim] != sizes[dim]:
            raise ValueError(f"Calibration axis {dim!r} does not match the full signal axis.")
    operand = operand.isel({dim: indices[dim] for dim in operand.dims})
    retained = [dim for dim in dims if not isinstance(indices[dim], (int, np.integer))]
    renamed = dict(zip(retained, signal.dims))
    return operand.rename({dim: renamed[dim] for dim in operand.dims if renamed[dim] != dim})


def _read_calibration_operand(signal, dataset, reference, selection):
    if not isinstance(reference, h5py.Dataset):
        try:
            reference = dataset.rootparent[reference]
        except KeyError as exc:
            raise ValueError(f'Cannot resolve calibration target {reference!r}.') from exc
    operand = reference[()]
    if not isinstance(operand, xr.DataArray):
        operand = xr.DataArray(operand, attrs=dict(reference.attrs))
    operand_dims = set(operand.dims)
    if operand.ndim and selection is not None:
        operand = _select_calibration_operand(operand, dataset, selection, signal)
    if not set(operand.dims).issubset(signal.dims):
        raise ValueError(
            f"Calibration dimensions {operand.dims} do not match signal dimensions {signal.dims}."
        )
    # xarray's default inner join can silently discard differently labeled samples.
    _, operand = xr.align(signal, operand, join="exact", copy=False)
    for dim in operand_dims & operand.coords.keys() & signal.coords.keys():
        if (operand[dim].ndim == signal[dim].ndim == 0
                and not operand[dim].variable.equals(signal[dim].variable)):
            raise ValueError(f"Calibration scalar coordinate {dim!r} does not match the signal.")
    return operand


def scale_and_offset_decoder(xarr: xr.DataArray, ds: h5py.Dataset, selection=None) -> xr.DataArray:
    """Assumes that scale and offset are available as attributes. The return value is a new xarray.DataArray,
    which data has been transformed according to ret = xarr * scale + offset
    depending on the units of xarr and offset.

    Storage-only calibration references and role flags are removed from the
    decoded attributes. The underlying HDF5 attributes remain unchanged.
    """

    def _quantify(obj):
        return obj.pint.quantify(unit_registry=get_ureg())

    def _dequantify(obj):
        return obj.pint.dequantify(format=get_config()['ureg_format'])

    scale = xarr.attrs.pop('DATA_SCALE', None)
    offset = xarr.attrs.pop('DATA_OFFSET', None)
    for attribute in ('IS_DATA_SCALE', 'IS_DATA_OFFSET'):
        xarr.attrs.pop(attribute, None)

    if scale is None and offset is None:
        return xarr

    scale_array = _read_calibration_operand(xarr, ds, scale, selection) if scale is not None else None
    offset_array = _read_calibration_operand(xarr, ds, offset, selection) if offset is not None else None
    with xr.set_options(keep_attrs=True, arithmetic_join="exact"):
        result = _quantify(xarr)
        if scale_array is not None:
            result = result * _quantify(scale_array)
        if offset_array is not None:
            result = result + _quantify(offset_array)
        decoded = _dequantify(result)
    return xarr.copy(data=decoded.data).assign_attrs(decoded.attrs)


def dataset_value_decoder(func):
    """decorator during slicing of dataset"""

    def wrapper(*args, **kwargs):
        """wrapper that decodes the xarray.DataArray object"""
        ds = args[0]
        assert isinstance(ds, h5py.Dataset)
        kwargs.update(links_as_strings=True)
        xarr = func(*args, **kwargs)

        parent_slice = args[1]

        if not isinstance(xarr, xr.DataArray):
            return xarr

        anc_ds = ds.ancillary_datasets
        if anc_ds:
            for name, ads in anc_ds.items():
                xarr = xarr.assign_coords({name: ads[parent_slice]})
            xarr.attrs[consts.ANCILLARY_DATASET] = [name for name in anc_ds.keys()]

        if get_config('add_provenance'):
            prov_data = {
                'HDF': {
                    'root': dict(ds.rootparent.attrs.raw),
                    'group': dict(ds.parent.attrs.raw)
                }
            }
            prov_data['HDF']['filename'] = str(ds.hdf_filename.absolute())

            if protected_attributes.PROVENANCE not in xarr.attrs:
                xarr.attrs[protected_attributes.PROVENANCE] = prov_data

        if xarr.dtype.type is np.str_:
            return xarr

        if ds.decode_calibration:
            try:
                xarr = scale_and_offset_decoder(xarr, ds, parent_slice)
            except Exception as exc:
                raise ValueError(f'Cannot decode calibration for dataset "{ds.name}": {exc}') from exc
        return xarr

    return wrapper
