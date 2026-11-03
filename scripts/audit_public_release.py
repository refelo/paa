"""Audit an explicit public payload and optionally all reachable Git blobs.

Reports only locations and rule names, never matched secret values. This is a
release gate plus manual review aid, not a proof that arbitrary secrets cannot
exist. It never reads credential stores, environment values or private data.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

RULES = {
    'private-key': re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----'),
    'github-token': re.compile(r'\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b'),
    'provider-token': re.compile(r'\b(?:sk-(?:proj-|ant-)?[A-Za-z0-9_-]{30,}|pa-[A-Za-z0-9_-]{30,})\b'),
    'aws-key': re.compile(r'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b'),
    'credential-url': re.compile(r'https?://[^\s/:@]+:[^\s/@]+@'),
}
PRIVATE_PARTS = {'.local', '.git', '__pycache__', 'shoots', 'practice', 'node_modules', '.venv'}
PRIVATE_SUFFIXES = {'.dpapi', '.pem', '.key', '.pfx', '.p12', '.sqlite', '.sqlite3', '.jpg', '.jpeg', '.png', '.webp', '.gif'}
ASSIGNMENT = re.compile(r'''(?i)\b(?:api[_-]?key|client[_-]?secret|access[_-]?token|signing[_-]?key|password)["']?\s*[:=]\s*["']([^"'\r\n]+)["']''')


def scan(name, payload, forbidden=()):
    issues = []
    parts = Path(name).parts
    if (any(p.lower() in PRIVATE_PARTS for p in parts) or Path(name).suffix.lower() in PRIVATE_SUFFIXES
            or any(p.lower() == '.env' or p.lower().startswith('.env.') for p in parts)):
        issues.append({'path': name, 'rule': 'private-file-type'})
    try:
        body = payload.decode('utf-8')
    except UnicodeDecodeError:
        return issues + [{'path': name, 'rule': 'unexpected-binary'}]
    for rule, pattern in RULES.items():
        for match in pattern.finditer(body):
            issues.append({'path': name, 'rule': rule, 'line': body.count('\n', 0, match.start()) + 1})
    for match in ASSIGNMENT.finditer(body):
        value = match[1].lower()
        # Only explicit non-production fixture/placeholders, not generic words
        # such as "secret", are exempt. Prefix-token rules above still apply.
        placeholder = (value.startswith(('test-only', 'your-', 'your_', 'replace-', 'replace_', '<', '${'))
                       or value in {'in-process-probe-only', 'changeme'})
        if not placeholder:
            issues.append({'path': name, 'rule': 'literal-credential-assignment',
                           'line': body.count('\n', 0, match.start()) + 1})
    for marker in forbidden:
        if marker.casefold() in body.casefold():
            issues.append({'path': name, 'rule': 'forbidden-private-marker'})
    return issues


def git(repository, *args):
    return subprocess.check_output(['git', '-C', str(repository), *args], stderr=subprocess.PIPE)


def audit(root, history=False, forbidden=()):
    root = Path(root).resolve(strict=True)
    manifest = json.loads((root / 'RELEASE_MANIFEST.json').read_text(encoding='utf-8'))
    expected = manifest['files']
    actual = {p.relative_to(root).as_posix() for p in root.rglob('*')
              if p.is_file() and not any(part in ('.local', '.git', '__pycache__', '.ruff_cache')
                                        for part in p.relative_to(root).parts)}
    issues = []
    if actual != set(expected) | {'RELEASE_MANIFEST.json'}:
        issues.append({'path': '.', 'rule': 'unexpected-or-missing-payload-files'})
    for name, sha in expected.items():
        path = root / name
        if not path.resolve().is_relative_to(root) or '..' in Path(name).parts:
            issues.append({'path': name, 'rule': 'manifest-path-escape'})
            continue
        if not path.is_file():
            continue
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != sha:
            issues.append({'path': name, 'rule': 'checksum-mismatch'})
        issues.extend(scan(name, data, forbidden))
    knowledge = json.loads((root / 'knowledge/manifest.json').read_text(encoding='utf-8'))
    if ({row['id'] for row in knowledge['cards']} != {'PK001', 'PK002'}
            or knowledge['optional_aesthetics_count'] != 0
            or any(row['kind'] != 'technique' for row in knowledge['cards'])):
        issues.append({'path': 'knowledge/manifest.json', 'rule': 'unapproved-knowledge'})
    blobs = 0
    if history:
        for line in git(root, 'rev-list', '--objects', '--all').decode('utf-8').splitlines():
            oid, _, name = line.partition(' ')
            kind = git(root, 'cat-file', '-t', oid).strip()
            if kind == b'blob':
                blobs += 1
                issues.extend(scan(name or oid, git(root, 'cat-file', 'blob', oid), forbidden))
            elif kind == b'commit':
                issues.extend(scan('commit/' + oid, git(root, 'cat-file', 'commit', oid), forbidden))
    return {'ok': not issues, 'version': manifest['version'], 'payload_files': len(expected) + 1,
            'history_blobs_scanned': blobs, 'issues': issues,
            'scope': 'explicit payload and reachable Git history only; manual content/license review also required'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--history', action='store_true')
    parser.add_argument('--forbid', action='append', default=[])
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    report = audit(args.root, args.history, args.forbid)
    encoded = json.dumps(report, ensure_ascii=True, indent=2) + '\n'
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(encoded, encoding='utf-8')
    print(encoded)
    raise SystemExit(not report['ok'])
