"""Exercise the public upload entry point without contacting a repository."""

import h5py

from h5rdmtoolbox.repository import upload_file
from h5rdmtoolbox.repository.interface import RepositoryInterface


class RecordingRepository:
    upload_file = RepositoryInterface.upload_file

    def __init__(self):
        self.transfers = []

    def __upload_file__(self, filename):
        self.transfers.append(filename)


def test_upload_selected_file_and_explicit_companions(tmp_path):
    source = tmp_path / "run.h5"
    with h5py.File(source, "w") as instrument:
        instrument["pressure"] = [0, 1000]
    repository = RecordingRepository()
    upload_file(repository, source)
    assert repository.transfers == [source]

    repository.transfers.clear()
    upload_file(repository, source, auto_map_hdf=True)
    original, companion = repository.transfers
    assert original == source
    assert companion == source.with_suffix(".jsonld")
    assert companion.is_file()

    def custom_mapper(filename, *, destination):
        assert filename == source
        destination.write_text("Custom metadata", encoding="utf-8")
        return destination

    repository.transfers.clear()
    custom = tmp_path / "metadata.txt"
    upload_file(repository, source, metamapper=custom_mapper, destination=custom)
    assert repository.transfers == [source, custom]
