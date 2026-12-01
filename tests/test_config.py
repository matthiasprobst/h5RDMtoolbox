"""Unit tests for h5rdmtoolbox.config"""
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, BrokenBarrierError
from types import SimpleNamespace

import pytest

import h5rdmtoolbox as h5tbx
from h5rdmtoolbox import File, _cfg
from h5rdmtoolbox.wrapper import core


def test_concurrent_first_use_returns_one_configured_registry(monkeypatch):
    callers_ready = Barrier(2)
    duplicate_initialization = Barrier(2)
    monkeypatch.setattr(_cfg, "ureg", None)

    def registry_factory(**kwargs):
        try:
            duplicate_initialization.wait(timeout=1)
        except BrokenBarrierError:
            pass
        return SimpleNamespace(formatter=SimpleNamespace(default_format=None))

    def first_use():
        callers_ready.wait(timeout=5)
        registry = h5tbx.get_ureg()
        return registry, registry.formatter.default_format

    monkeypatch.setattr(_cfg, "UnitRegistry", registry_factory)
    with ThreadPoolExecutor(max_workers=2) as executor:
        first, second = [future.result(timeout=10) for future in (
            executor.submit(first_use), executor.submit(first_use)
        )]

    assert first[0] is second[0]
    assert first[1] == second[1] == h5tbx.get_config("ureg_format")


def test_compression_defaults_can_be_restored(tmp_path):
    with h5tbx.set_config(hdf_compression='gzip', hdf_compression_opts=1):
        with h5tbx.set_config(hdf_compression=None, hdf_compression_opts=None):
            with h5tbx.File(tmp_path / 'uncompressed.hdf', 'w') as h5:
                assert h5.create_dataset('data', data=[1, 2]).compression is None
        with h5tbx.File(tmp_path / 'compressed.hdf', 'w') as h5:
            assert h5.create_dataset('data', data=[1, 2]).compression == 'gzip'


def test_nested_config_restores_registry_format_after_exception():
    registry = h5tbx.get_ureg()
    original_config = h5tbx.get_config('ureg_format')
    original_format = registry.formatter.default_format
    try:
        with h5tbx.set_config(ureg_format='~P'):
            assert registry.formatter.default_format == '~P'
            with pytest.raises(RuntimeError):
                with h5tbx.set_config(ureg_format='~L'):
                    raise RuntimeError('leave inner context')
            assert h5tbx.get_config('ureg_format') == '~P'
            assert registry.formatter.default_format == '~P'
        assert registry.formatter.default_format == original_format
        assert h5tbx.get_config('ureg_format') == original_config
    finally:
        h5tbx.set_config(ureg_format=original_config)


@pytest.mark.parametrize('invalid', [{'unknown_setting': True}, {'return_xarray': 'invalid'}])
def test_invalid_batch_does_not_change_registry(invalid):
    registry = h5tbx.get_ureg()
    original = h5tbx.get_config().copy()
    original_format = registry.formatter.default_format
    try:
        with pytest.raises((KeyError, ValueError)):
            h5tbx.set_config(ureg_format='~L', **invalid)
        assert h5tbx.get_config() == original
        assert registry.formatter.default_format == original_format
    finally:
        h5tbx.set_config(ureg_format=original['ureg_format'])


class TestConfig(unittest.TestCase):

    def test_set_logger(self):
        with h5tbx.set_config(init_logger_level='DEBUG'):
            self.assertEqual(h5tbx.get_config()['init_logger_level'], 'DEBUG')
        with h5tbx.set_config(init_logger_level=10):
            self.assertEqual(h5tbx.get_config()['init_logger_level'], 10)
        with self.assertRaises(ValueError):
            with h5tbx.set_config(init_logger_level='invalid'):
                pass
        with self.assertRaises(ValueError):
            with h5tbx.set_config(init_logger_level=100):
                pass

        with self.assertRaises(KeyError):
            with h5tbx.set_config(invalid='invalid'):
                pass

        with self.assertRaises(ValueError):
            with h5tbx.set_config(init_logger_level=3.4):
                pass

    def test_config_type(self):
        self.assertIsInstance(h5tbx.get_config('return_xarray'), bool)
        with self.assertRaises(KeyError):
            h5tbx.get_config('does_not_exist')
        with self.assertRaises(ValueError):
            h5tbx.set_config(ureg_format=123)

    def test_changing_ureg_format(self):
        DEFAULT_FORMAT = h5tbx.get_config('ureg_format')
        self.assertEqual(DEFAULT_FORMAT, 'C~')
        ureg = h5tbx.get_ureg()
        self.assertEqual(h5tbx.get_ureg().formatter.default_format, DEFAULT_FORMAT)
        q = ureg('1 mm')
        self.assertEqual(f'{q}', '1 mm')
        h5tbx.set_config(ureg_format='Lx~')
        self.assertEqual(h5tbx.get_config('ureg_format'), 'Lx~')
        self.assertEqual(f'{q}', '\\SI[]{\\begin{pmatrix}\\end{pmatrix}}{\\milli\\meter}')
        h5tbx.set_config(ureg_format='C~')
        self.assertEqual(f'{q}', '1 mm')

        q = ureg('2 mm')
        h5tbx.set_config(ureg_format='Lx~')
        self.assertEqual(f'{q}', '\\SI[]{\\begin{pmatrix}\\end{pmatrix}}{\\milli\\meter}')
        self.assertEqual(f"{q:.2~Lx}", '\\SI[]{\\begin{pmatrix}.2\\end{pmatrix}}{\\milli\\meter}')
        h5tbx.set_config(ureg_format=DEFAULT_FORMAT)

    def test_set_parameter(self):

        with File(mode='w') as h5:
            self.assertEqual(h5.__class__, core.File)

        h5 = File()
        self.assertEqual(h5.__class__, core.File)
        h5.close()


        with File() as h5:
            self.assertEqual(h5.__class__, h5tbx.File)

        h5 = File()
        self.assertEqual(h5.__class__, h5tbx.File)
        h5.close()
