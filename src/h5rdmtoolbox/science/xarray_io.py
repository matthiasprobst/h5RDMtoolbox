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


class _DataArrayWrite:
    """Track link and dimension-scale changes until the replacement is installed."""

    def __init__(self, group, name):
        self.group = group
        self.name = name
        self.staged_name = f"_xarray_staged_{uuid4().hex}"
        self.backup_name = None
        self.original_link = None
        self.dataset = None
        self.created_coordinates = []
        self.attachments = []
        self.promoted_scales = []

    def __enter__(self):
        return self

    def stage(self, **kwargs):
        self.dataset = self.group.create_dataset(self.staged_name, **kwargs)
        return self.dataset

    def coordinate(self, name, coord):
        if name not in self.group:
            self.created_coordinates.append(name)
            return self.group.create_dataset(name, data=coord.values, attrs=coord.attrs)
        return self.group[name]

    def attach_scale(self, axis, scale):
        if not scale.is_scale:
            # H5DSset_scale writes CLASS and NAME, including on reused datasets.
            attrs = scale.attrs.raw
            saved = {key: (attrs[key], attrs.get_id(key).dtype)
                     for key in ("CLASS", "NAME") if key in attrs}
            self.promoted_scales.append((scale, saved))
            scale.make_scale()
        dimension = self.dataset.dims[axis]
        self.attachments.append((dimension, scale))
        dimension.attach_scale(scale)

    def install(self, overwrite):
        if overwrite and self.name in self.group:
            # Keep even the last hard link recoverable if deleting the backup fails
            # after HDF5 has already unlinked it. Soft and external links retain
            # their descriptors so rollback restores their original semantics.
            link = self.group.get(self.name, getlink=True)
            self.original_link = self.group[self.name] if isinstance(link, h5py.HardLink) else link
            self.backup_name = f"_xarray_backup_{uuid4().hex}"
            self.group.move(self.name, self.backup_name)
        self.group.move(self.staged_name, self.name)
        installed = self.group[self.name]
        if self.backup_name is not None:
            del self.group[self.backup_name]
        return installed

    def __exit__(self, exc_type, exc_value, traceback):
        if exc_type is None:
            return

        for dimension, scale in reversed(self.attachments):
            if any(attached.id == scale.id for attached in dimension.values()):
                dimension.detach_scale(scale)
        for scale, saved in reversed(self.promoted_scales):
            attrs = scale.attrs.raw
            for key in ("CLASS", "NAME"):
                if key in attrs:
                    del attrs[key]
                if key in saved:
                    value, dtype = saved[key]
                    attrs.create(key, value, dtype=dtype)

        if self.staged_name in self.group:
            del self.group[self.staged_name]
        elif self.dataset is not None and self.name in self.group and self.group[self.name].id == self.dataset.id:
            del self.group[self.name]
        if self.backup_name is not None and self.backup_name in self.group:
            self.group.move(self.backup_name, self.name)
        elif self.original_link is not None and self.name not in self.group:
            self.group[self.name] = self.original_link
        for name in reversed(self.created_coordinates):
            if name in self.group:
                del self.group[name]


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
        with _DataArrayWrite(group, name) as write:
            dataset = write.stage(data=array.data, attrs=attrs, **kwargs)
            coord_layout = {}
            for coord_name, coord in array.coords.items():
                coord_dataset = write.coordinate(coord_name, coord)
                if coord_dataset.name == name or coord_dataset.name == group.name.rstrip("/") + "/" + name:
                    raise ValueError(f"Dataset {name!r} would replace its own coordinate.")
                coord_layout[coord_name] = [coord_dataset.name, list(coord.dims)]
                if coord.dims == (coord_name,):
                    axis = array.get_axis_num(coord_name)
                    write.attach_scale(axis, coord_dataset)
            dataset.attrs.raw[XARRAY_COORDINATES] = json.dumps({
                "dims": list(array.dims),
                "coords": coord_layout,
            })
            scalar_names = [coord_name for coord_name, coord in array.coords.items() if coord.ndim == 0]
            if scalar_names:
                dataset.attrs[COORDINATES] = scalar_names
            return write.install(overwrite)
