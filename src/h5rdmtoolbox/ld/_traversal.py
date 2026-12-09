"""Walk resolvable HDF5 links for RDF extraction."""

from collections.abc import Iterator
from typing import NamedTuple

import h5py


class Visit(NamedTuple):
    parent: h5py.Group | None
    target: h5py.Group | h5py.Dataset | h5py.Datatype
    is_cycle: bool = False


def walk_links(root: h5py.Group) -> Iterator[Visit]:
    """Visit each alias path, resolving a cycle to its active ancestor."""
    ancestors = {}

    def children(group):
        group_id = group["/"].id if isinstance(group, h5py.File) else group.id
        ancestors[group_id] = group
        for name in group:
            item = group.get(name)
            if item is None:
                continue
            if isinstance(item, h5py.Group) and item.id in ancestors:
                yield Visit(group, ancestors[item.id], is_cycle=True)
                continue
            yield Visit(group, item)
            if isinstance(item, h5py.Group):
                yield from children(item)
        del ancestors[group_id]

    yield Visit(None, root)
    yield from children(root)
