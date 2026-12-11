"""Interpret a scientific read against its stored HDF5 dimensions."""

import json
from functools import cached_property

import numpy as np

from ..protected_attributes import XARRAY_COORDINATES


class DimensionSelection:
    """Map a dataset selection to the stored axes and their surviving dimensions."""

    def __init__(self, dataset, index):
        self.dataset = dataset
        indices = index if isinstance(index, tuple) else (index,)
        for position, item in enumerate(indices):
            if item is Ellipsis:
                omitted = dataset.ndim - len(indices) + 1
                indices = indices[:position] + (slice(None),) * omitted + indices[position + 1:]
                break
        self.indices = indices

    @cached_property
    def layout(self):
        if XARRAY_COORDINATES in self.dataset.attrs:
            return json.loads(self.dataset.attrs.raw[XARRAY_COORDINATES])
        return None

    @cached_property
    def dims(self):
        if self.layout is not None:
            return tuple(self.layout["dims"])
        return tuple(
            axis[0].name.rsplit("/", 1)[-1] if len(axis) else f"dim_{index}"
            for index, axis in enumerate(self.dataset.dims)
        )

    @cached_property
    def axes(self):
        return self.indices + (slice(None),) * (len(self.dims) - len(self.indices))

    @cached_property
    def by_dim(self):
        return dict(zip(self.dims, self.axes))

    @cached_property
    def retained_dims(self):
        return [dim for dim, index in zip(self.dims, self.axes)
                if not isinstance(index, (int, np.integer))]

    def retained(self, dims):
        return [dim for dim in dims if dim in self.retained_dims]
