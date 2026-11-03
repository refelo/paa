"""Exercise the public PowerShell recovery contract using an actual Windows file lock."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import tomllib
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from paa.cards import CardStore, fingerprint, read, save  # noqa: E402
from paa.distillation import Distillation  # noqa: E402
from paa.source_registry import register  # noqa: E402


@contextmanager
def public_seed_merge(target):
    """Exercise both real public V1 seeds, restoring the fixture's pre-merge bytes."""
    store = target / '.local/data/cards'
    saved = {p: p.read_bytes() for p in (store / 'cards').glob('*.json')}
    try:
        task = Distillation(store)
        task.initialize()
        material = target / '.local/synthetic-lesson.txt'
        material.write_text('合成资料：窗光方向要结合背景层次判断，不能仅凭亮度推断。', encoding='utf-8')
        sid = register(task, [material], apply=True)['new_sources'][0]
        task.show(sid)
        task.stage({'batch_id': 'REVIEW', 'full_text_read': True,
                    'sources': [{'id': sid, 'decision': 'read_pending_synthesis'}],
                    'drafts': [{'id': 'DRAFT', 'kind': 'technique', 'domain': '摄影',
                                'title': '合成窗光', 'content': '合成材料中的条件和限制', 'source_ids': [sid]}]})
        cards = task.store.snapshot()[0]
        assert set(cards) == {'PK001', 'PK002'}, set(cards)
        operations = [{'target_id': cid, 'expected_etag': fingerprint(card),
                       'draft_ids': ['DRAFT'], 'patch': {'agent_notes': ['领域：摄影']}}
                      for cid, card in cards.items()]
        plan = {'queue_etag': task.status()['queue_etag'], 'operations': operations}
        before = task.store.snapshot()[2]
        task.merge(plan)
        assert task.store.snapshot()[2] == before
        task.merge(plan, apply=True)
        result = task.store.snapshot()[0]
        for cid, card in result.items():
            assert card['schema_version'] == 3
            assert card['source_refs'] == cards[cid]['source_refs']
            assert len(card['video_ids']) == 1
        yield {'ids': sorted(result), 'preview_preserved_store': True,
               'schema': 3, 'original_sources_preserved': True}
    finally:
        # This function owns the synthetic store. Never restore a user's store.
        for path, data in saved.items():
            path.write_bytes(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--package', type=Path, required=True)
    parser.add_argument('--wheelhouse', type=Path, required=True)
    args = parser.parse_args()
    package = args.package.resolve(strict=True)
    wheelhouse = args.wheelhouse.resolve(strict=True)
    manifest = read(package / 'RELEASE_MANIFEST.json')
    for name, expected in manifest['files'].items():
        assert hashlib.sha256((package / name).read_bytes()).hexdigest() == expected, name
    directory = ROOT / '.local/qa/review-install' / (time.strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:6])
    target = directory / 'consumer'
    config = target / '.codex/config.toml'
    config.parent.mkdir(parents=True)
    original = '# unrelated configuration must survive\nmodel="keep"\n'
    config.write_text(original, encoding='utf-8')
    temp = directory / 'tmp'
    temp.mkdir()
    env = dict(os.environ, TMP=str(temp), TEMP=str(temp), PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1')
    for name in ('VOYAGE_API_KEY', 'PYTHONPATH', 'PYTHONHOME', 'PAA_WORKSPACE', 'PIP_TARGET', 'PIP_PREFIX', 'PIP_USER'):
        env.pop(name, None)
    shell = shutil.which('pwsh') or shutil.which('powershell')
    if sys.platform != 'win32' or not shell:
        raise ValueError('This integration check requires Windows PowerShell and Python 3.14')
    log = directory / 'commands.log'
    def run(command, *, expect_success=True):
        result = subprocess.run(command, cwd=target, env=env, capture_output=True, encoding='utf-8', errors='replace', timeout=300)
        with log.open('a', encoding='utf-8') as output:
            output.write(json.dumps(command, ensure_ascii=False) + '\n' + result.stdout + result.stderr + '\n')
        if expect_success and result.returncode:
            raise RuntimeError(f'Command failed ({result.returncode}); see {log}: ' + result.stderr[-1600:])
        return result
    launcher = [shell, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File']
    installer = package / 'install.ps1'
    helper = directory / 'locked-install.ps1'
    helper.write_text('''param([string]$Installer,[string]$Project,[string]$Package,[string]$Wheels)
$ErrorActionPreference='Stop'
$config=Join-Path $Project '.codex/config.toml'
$handle=[IO.File]::Open($config,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::Read)
try { & $Installer -Project $Project -PackagePath $Package -Wheelhouse $Wheels -NonInteractive }
finally { $handle.Dispose() }
''', encoding='utf-8')
    report = {'ok': False, 'target': str(target), 'package': str(package), 'tests': {}}
    try:
        interrupted = run([*launcher, str(helper), '-Installer', str(installer), '-Project', str(target),
                           '-Package', str(package), '-Wheels', str(wheelhouse)], expect_success=False)
        assert interrupted.returncode != 0
        assert (target / '.local/install/pending.json').exists()
        assert not (target / '.local/install/receipt.json').exists()
        retained = target / f'.local/install/install-v{manifest["version"]}.ps1'
        assert retained.exists()
        assert config.read_text(encoding='utf-8') == original
        status = json.loads(run([*launcher, str(retained), '-Project', str(target), '-Action', 'status']).stdout)
        assert status['pending_recovery']
        recovery = json.loads(run([*launcher, str(retained), '-Project', str(target), '-Action', 'recover']).stdout)
        assert recovery['recovered']
        report['tests']['first_install_interrupt_and_powershell_recover'] = True
        receipt = read(target / '.local/install/receipt.json')
        runtime = receipt['runtime']['python']
        env['PAA_WORKSPACE'] = str(target)
        verification = json.loads(run([runtime, '-I', '-X', 'utf8', '-m', 'paa', 'verify', '--target', 'local']).stdout)
        assert verification['local']['installed_mcp']['runtime_release'] == receipt['mcp']['env']['PAA_RELEASE']
        assert verification['local']['installed_mcp']['status']['vector_index']['state'] == 'not_configured'
        report['tests']['packaged_verify_without_vectors'] = True
        with public_seed_merge(target) as merged:
            report['tests']['public_seed_merge'] = merged
        # A user may express the same TOML table with quoted names.
        config.write_text(config.read_text(encoding='utf-8').replace('[mcp_servers.paa_public', '[mcp_servers."paa_public"'), encoding='utf-8')
        before = CardStore(target / '.local/data/cards', initialize=False).snapshot()[2]
        removed = json.loads(run([*launcher, str(retained), '-Project', str(target), '-Action', 'uninstall']).stdout)
        assert not removed['installed']
        assert 'paa_public' not in tomllib.loads(config.read_text(encoding='utf-8')).get('mcp_servers', {})
        assert before == CardStore(target / '.local/data/cards', initialize=False).snapshot()[2]
        run([*launcher, str(installer), '-Project', str(target), '-PackagePath', str(package),
             '-Wheelhouse', str(wheelhouse), '-Aesthetics', 'disable', '-NonInteractive'])
        assert read(target / '.local/install/receipt.json')['aesthetics'] == 'disable'
        assert before == CardStore(target / '.local/data/cards', initialize=False).snapshot()[2]
        report['tests']['quoted_toml_uninstall_and_reinstall'] = True
        report['ok'] = True
    except Exception as error:
        report['error'] = repr(error)
        raise
    finally:
        save(directory / 'acceptance.json', report)
        print(json.dumps({'ok': report['ok'], 'report': str(directory / 'acceptance.json')}, ensure_ascii=True))


if __name__ == '__main__':
    main()
