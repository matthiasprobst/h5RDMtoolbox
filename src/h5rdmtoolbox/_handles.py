"""Create HDF5 handles with the read policy of their owning file."""

from dataclasses import dataclass


@dataclass(frozen=True)
class HandlePolicy:
    """Scientific read settings captured before converting to raw h5py objects."""

    decode_calibration: bool = False

    @classmethod
    def from_source(cls, source, decode_calibration=None):
        if decode_calibration is None:
            decode_calibration = getattr(source, "decode_calibration", False)
        return cls(bool(decode_calibration))

    def group(self, obj):
        from .wrapper.group import Group

        return Group(obj, decode_calibration=self.decode_calibration)

    def dataset(self, obj):
        from .wrapper.dataset import Dataset

        return Dataset(obj, decode_calibration=self.decode_calibration)

    def file(self, filename_or_id, mode=None):
        from .wrapper.file import File

        return File(filename_or_id, mode=mode, decode_calibration=self.decode_calibration)

    def lazy(self, obj):
        from .database.lazy import _lazy

        return _lazy(obj, decode_calibration=self.decode_calibration)
