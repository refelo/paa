"""Focused runtime checks; interactive acceptance is recorded separately."""
from __future__ import annotations

import argparse
import time

from . import __version__
from .cards import save
from .library import LOCAL, PROJECT


def verify_local(workspace):
    from .runtime_check import check
    report = check(PROJECT)
    if report['runtime_version'] != __version__:
        raise ValueError('MCP进程实际版本与候选版本不符。')
    return {'installed_mcp': report, 'desktop_connection_verified': False,
            'notice': '本结果不是桌面自然语言/图像可见性验收。'}


def main(argv, workspace):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', choices=['local', 'cloud', 'all'], default='local')
    args = parser.parse_args(argv)
    report = {'checked_at': time.time(), 'version': __version__, 'target': args.target}
    if args.target in ('local', 'all'):
        report['local'] = verify_local(workspace)
    if args.target in ('cloud', 'all'):
        from .cloud import CloudManager
        report['cloud'] = CloudManager(PROJECT).operation('verify')
    destination = LOCAL / 'maintenance/verification' / (time.strftime('%Y%m%d-%H%M%S') + '.json')
    save(destination, report)
    return {**report, 'record': str(destination)}
