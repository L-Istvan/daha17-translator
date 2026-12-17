#!/usr/bin/python3
"""Keep router advertisements enabled in Docker's private rootless netns.

IPv6 forwarding disables accept_ra=1. accept_ra=2 keeps SLAAC and the default
route refreshed while Docker forwards packets. Never change host sysctls.
"""
import argparse
import errno
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import sys
import time


def configure_inside(owner, expected_inode):
    mappings = [tuple(map(int, line.split()))
                for line in Path('/proc/self/uid_map').read_text().splitlines()]
    if owner <= 0 or (0, owner, 1) not in mappings:
        raise RuntimeError('Refusing to configure IPv6 outside the expected rootless user namespace.')
    if os.stat('/proc/self/ns/net').st_ino != expected_inode:
        raise RuntimeError('Unexpected network namespace; no sysctls changed.')
    interface = 'tap0'
    config = Path('/proc/sys/net/ipv6/conf') / interface
    (config / 'accept_ra').write_text('2')
    index = socket.if_nametoindex(interface)
    for attempt in range(24):
        if attempt % 8 == 0:
            # Ask slirp4netns for an RA; do not wait for its periodic refresh.
            with socket.socket(socket.AF_INET6, socket.SOCK_RAW, socket.IPPROTO_ICMPV6) as sock:
                sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_MULTICAST_IF, index)
                sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_MULTICAST_HOPS, 255)
                try:
                    sock.sendto(struct.pack('!BBHI', 133, 0, 0, 0), ('ff02::2', 0, 0, index))
                except OSError as error:
                    if error.errno not in (errno.EADDRNOTAVAIL, errno.ENETUNREACH):
                        raise
        routes = json.loads(subprocess.check_output(
            ['ip', '-6', '-j', 'route', 'show', 'default', 'dev', interface], text=True))
        interfaces = json.loads(subprocess.check_output(
            ['ip', '-6', '-j', 'addr', 'show', 'dev', interface], text=True))
        addresses = [a for item in interfaces for a in item.get('addr_info', [])]
        if routes and any(a.get('scope') == 'global' and not a.get('tentative')
                          and 'tentative' not in a.get('flags', []) for a in addresses):
            print('Rootless Docker IPv6 route ready; router advertisements remain enabled.', flush=True)
            return
        time.sleep(0.5)
    raise RuntimeError('No usable rootless IPv6 default route after router solicitation.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state-dir', type=Path)
    parser.add_argument('--inside', action='store_true')
    parser.add_argument('--owner', type=int)
    parser.add_argument('--netns-inode', type=int)
    args = parser.parse_args()
    if args.inside:
        if args.owner is None or args.netns_inode is None:
            parser.error('Internal namespace parameters are required.')
        configure_inside(args.owner, args.netns_inode)
        return
    owner = os.getuid()
    if owner == 0:
        raise RuntimeError('Run this helper as the rootless Docker owner, without sudo.')
    state = (args.state_dir or Path(os.environ.get('XDG_RUNTIME_DIR', f'/run/user/{owner}')) / 'dockerd-rootless').resolve()
    if state.stat().st_uid != owner:
        raise RuntimeError('RootlessKit state directory has an unexpected owner.')
    pid = int((state / 'child_pid').read_text().strip())
    if pid <= 1:
        raise RuntimeError('Invalid RootlessKit child PID.')
    userns = Path(f'/proc/{pid}/ns/user')
    # RootlessKit bind-mounts the detached netns in its private mount namespace.
    # The same host pathname can still be an ordinary, empty mountpoint file.
    netns = Path(f'/proc/{pid}/root') / (state / 'netns').relative_to('/')
    if os.stat(userns).st_ino == os.stat('/proc/self/ns/user').st_ino:
        raise RuntimeError('Refusing to enter the host user namespace.')
    inode = os.stat(netns).st_ino
    if inode == os.stat('/proc/self/ns/net').st_ino:
        raise RuntimeError('Refusing to enter the host network namespace.')
    subprocess.run(['nsenter', '--user=' + str(userns), '--net=' + str(netns),
                    '--preserve-credentials', sys.executable, str(Path(__file__).resolve()),
                    '--inside', '--owner', str(owner), '--netns-inode', str(inode)],
                   check=True, timeout=20)


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print(f'Rootless IPv6 setup failed: {error}', file=sys.stderr)
        raise SystemExit(1)
