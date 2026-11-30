"""A Chromium-kivétel nem változtathatja meg a Docker többi seccomp-szabályát."""
import hashlib
import json
from pathlib import Path
import unittest


ROOT = Path(__file__).parent / 'docker' / 'seccomp'


class SeccompProfileTests(unittest.TestCase):
    def test_only_sandbox_namespace_and_chroot_syscalls_differ_from_docker_default(self):
        upstream = (ROOT / 'docker-default.json').read_bytes()
        self.assertEqual(hashlib.sha256(upstream).hexdigest(),
                         '6416b47770785a41ac59073cdc77d9fe98517df2799dc83ef207e622de3053f6')
        base = json.loads(upstream)
        custom = json.loads((ROOT / 'chromium.json').read_text())
        exception = custom['syscalls'].pop(0)
        self.assertEqual(set(exception['names']), {'clone', 'setns', 'unshare'})
        self.assertEqual(exception['action'], 'SCMP_ACT_ALLOW')
        self.assertEqual(set(exception), {'comment', 'names', 'action'})
        chroot = custom['syscalls'].pop(0)
        self.assertEqual(chroot['names'], ['chroot'])
        self.assertEqual(chroot['action'], 'SCMP_ACT_ALLOW')
        self.assertEqual(set(chroot), {'comment', 'names', 'action'})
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

    def test_chroot_is_allowed_without_container_capabilities(self):
        base = json.loads((ROOT / 'docker-default.json').read_text())
        profile = json.loads((ROOT / 'chromium.json').read_text())
        base_chroot = [rule for rule in base['syscalls'] if 'chroot' in rule['names']]
        self.assertTrue(base_chroot)
        for rule in base_chroot:
            self.assertIn('CAP_SYS_CHROOT', rule['includes']['caps'])
        # A capability-szűrés után is maradjon feltétel nélküli engedély.
        allowed = [rule for rule in profile['syscalls']
                   if 'chroot' in rule['names'] and rule['action'] == 'SCMP_ACT_ALLOW'
                   and not rule.get('includes') and not rule.get('excludes')
                   and not rule.get('args')]
        self.assertEqual(len(allowed), 1)
