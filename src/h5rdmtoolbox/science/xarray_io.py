"""Write xarray data and its coordinate relationships to HDF5."""

import json
from uuid import uuid4

import h5py
import numpy as np
import xarray as xr

from ..protected_attributes import COORDINATES, XARRAY_COORDINATES


def _same_values(stored, incoming):
    if stored.dtype.kind in "fc" and incoming.dtype.kind in "fc":
        return np.array_equal(stored, incoming, equal_nan=True)
    return np.array_equal(stored, incoming)


def _install_dataset(group, staged_name, name, overwrite):
    if not overwrite or name not in group:
        group.move(staged_name, name)
        return

    backup_name = f"_xarray_backup_{uuid4().hex}"
    group.move(name, backup_name)
    try:
        group.move(staged_name, name)
    except Exception:
        group.move(backup_name, name)
        raise
    del group[backup_name]


def read_dataarray(dataset, data, selection, attrs, coordinate_attrs):
    """Restore the dimensions and coordinates for an xarray export."""
    layout = json.loads(dataset.attrs.raw[XARRAY_COORDINATES])
    axes = (*selection, *(slice(None),) * (dataset.ndim - len(selection)))
    by_dim = dict(zip(layout["dims"], axes))
    reduced = {dim for dim, index in by_dim.items() if isinstance(index, (int, np.integer))}
    coords = {}
    for name, (path, dims) in layout["coords"].items():
        coordinate = dataset.rootparent[path]
        indices = tuple(by_dim[dim] for dim in dims)
        values = h5py.Dataset.__getitem__(coordinate, indices)
        if coordinate.dtype.kind == "S":
            values = np.asarray(values).astype(str)
        coords[name] = xr.Variable(
            [dim for dim in dims if dim not in reduced], values,
            attrs=coordinate_attrs(coordinate.attrs),
        )
    scalar_paths = dataset.attrs.get(COORDINATES, ())
    if isinstance(scalar_paths, str):
        scalar_paths = (scalar_paths,)
    for path in scalar_paths:
        name = path.rsplit("/", 1)[-1]
        if name not in coords:
            coordinate = dataset.parent[path]
            coords[name] = xr.Variable(
                (), coordinate.values[()], attrs=coordinate_attrs(coordinate.attrs)
            )
    if data.dtype.kind == "S":
        try:
            data = data.astype(str)
        except UnicodeDecodeError:
            pass
    return xr.DataArray(
        data, dims=[dim for dim in layout["dims"] if dim not in reduced],
        coords=coords, attrs=attrs, name=dataset.name.rsplit("/", 1)[-1],
    )


@xr.register_dataarray_accessor("hdf")
class HDFArrayAccessor:
    """Write a DataArray to a Toolbox HDF5 group."""

    def __init__(self, xarray_obj):
        self._obj = xarray_obj

    def to_group(self, group: h5py.Group, name=None, overwrite: bool = False, **kwargs) -> h5py.Dataset:
        """Write data, dimension names and coordinates, optionally replacing a dataset."""
        array = self._obj
        name = array.name if name is None else name
        if name is None:
            raise AttributeError("Data Array has no name and no name is passed as function parameter.")
        if name in group and (not overwrite or not isinstance(group[name], h5py.Dataset)):
            raise ValueError(f"Cannot replace existing HDF5 object {name!r}.")

        for coord_name, coord in array.coords.items():
            if not isinstance(coord_name, str):
                raise TypeError("HDF5 coordinate names must be strings.")
            if coord_name in group:
                existing = group[coord_name]
                if (not isinstance(existing, h5py.Dataset)
                        or not _same_values(np.asarray(existing.values[()]), coord.values)):
                    raise ValueError(f"Coordinate {coord_name!r} has different values in {group.name!r}.")

        attrs = {**kwargs.pop("attrs", {}), **array.attrs}
        staged_name = f"_xarray_staged_{uuid4().hex}"
        created_coordinates = []
        attached_scales = []
        try:
            dataset = group.create_dataset(staged_name, data=array.data, attrs=attrs, **kwargs)
            coord_layout = {}
            for coord_name, coord in array.coords.items():
                if coord_name not in group:
                    created_coordinates.append(coord_name)
                    group.create_dataset(coord_name, data=coord.values, attrs=coord.attrs)
                coord_dataset = group[coord_name]
                if coord_dataset.name == name or coord_dataset.name == group.name.rstrip("/") + "/" + name:
                    raise ValueError(f"Dataset {name!r} would replace its own coordinate.")
                coord_layout[coord_name] = [coord_dataset.name, list(coord.dims)]
                if coord.dims == (coord_name,):
                    axis = array.get_axis_num(coord_name)
                    if not coord_dataset.is_scale:
                        coord_dataset.make_scale()
                    dataset.dims[axis].attach_scale(coord_dataset)
                    attached_scales.append((axis, coord_dataset))
            dataset.attrs.raw[XARRAY_COORDINATES] = json.dumps({
                "dims": list(array.dims),
                "coords": coord_layout,
            })
            scalar_names = [coord_name for coord_name, coord in array.coords.items() if coord.ndim == 0]
            if scalar_names:
                dataset.attrs[COORDINATES] = scalar_names
            _install_dataset(group, staged_name, name, overwrite)
        except Exception:
            if staged_name in group:
                for axis, scale in attached_scales:
                    dataset.dims[axis].detach_scale(scale)
                del group[staged_name]
            for coord_name in reversed(created_coordinates):
                if coord_name in group:
                    del group[coord_name]
            raise
        return group[name]
