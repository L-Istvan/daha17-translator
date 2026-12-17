"""The IPv6 startup helper must never configure the host network namespace."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch


spec = importlib.util.spec_from_file_location(
    'rootless_ipv6', Path(__file__).parent / 'docker/rootless-ipv6.py')
ipv6 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ipv6)


class RootlessIpv6GuardTests(unittest.TestCase):
    def test_host_uid_mapping_is_rejected_before_any_write(self):
        with patch.object(Path, 'read_text', return_value='0 0 4294967295\n'), \
                patch.object(Path, 'write_text') as write:
            with self.assertRaisesRegex(RuntimeError, 'rootless user namespace'):
                ipv6.configure_inside(1000, 123)
            write.assert_not_called()

    def test_unexpected_network_namespace_is_rejected_before_any_write(self):
        with patch.object(Path, 'read_text', return_value='0 1000 1\n1 100000 65536\n'), \
                patch.object(ipv6.os, 'stat', return_value=SimpleNamespace(st_ino=456)), \
                patch.object(Path, 'write_text') as write:
            with self.assertRaisesRegex(RuntimeError, 'Unexpected network namespace'):
                ipv6.configure_inside(1000, 123)
            write.assert_not_called()
