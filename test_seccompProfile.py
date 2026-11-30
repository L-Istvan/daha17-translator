"""A Chromium-kivétel nem változtathatja meg a Docker többi seccomp-szabályát."""
import hashlib
import json
from pathlib import Path
import unittest


ROOT = Path(__file__).parent / 'docker' / 'seccomp'


class SeccompProfileTests(unittest.TestCase):
    def test_only_three_namespace_syscalls_differ_from_pinned_docker_default(self):
        upstream = (ROOT / 'docker-default.json').read_bytes()
        self.assertEqual(hashlib.sha256(upstream).hexdigest(),
                         '6416b47770785a41ac59073cdc77d9fe98517df2799dc83ef207e622de3053f6')
        base = json.loads(upstream)
        custom = json.loads((ROOT / 'chromium.json').read_text())
        exception = custom['syscalls'].pop(0)
        self.assertEqual(set(exception['names']), {'clone', 'setns', 'unshare'})
        self.assertEqual(exception['action'], 'SCMP_ACT_ALLOW')
        self.assertEqual(set(exception), {'comment', 'names', 'action'})
        self.assertEqual(custom, base)
        self.assertEqual(custom['defaultAction'], 'SCMP_ACT_ERRNO')
        self.assertEqual(custom['defaultErrnoRet'], 1)

    def test_clone3_keeps_enosys_fallback_without_sys_admin(self):
        profile = json.loads((ROOT / 'chromium.json').read_text())
        rules = [rule for rule in profile['syscalls'] if 'clone3' in rule['names']]
        deny = [rule for rule in rules if rule['action'] == 'SCMP_ACT_ERRNO']
        self.assertEqual(len(deny), 1)
        self.assertEqual(deny[0]['errnoRet'], 38)
        for rule in rules:
            if rule['action'] == 'SCMP_ACT_ALLOW':
                self.assertIn('CAP_SYS_ADMIN', rule['includes']['caps'])
