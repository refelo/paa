"""Versioned, read-only runtime checks shipped inside the wheel."""
import asyncio
import json
from pathlib import Path

from .installation import BOOTSTRAP, LocalInstallation

LOCAL_TOOL_NAMES = ('export_gallery', 'get_card', 'get_image', 'get_user_reference',
                    'library_status', 'search_cards', 'search_images')

def installation_state(target):
    target = Path(target).resolve(strict=True)
    installation = LocalInstallation(target, target)
    receipt = installation.receipt()
    return {'schema_version': 1, 'target': str(target),
            'installed': bool(receipt and receipt.get('state') != 'uninstalled'),
            'pending_recovery': installation.pending.exists(), 'receipt': receipt,
            'bootstrap_available': (target / BOOTSTRAP).is_file()}


async def probe(target):
    import tomllib
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    target = Path(target).resolve(strict=True)
    state = installation_state(target)
    if state['pending_recovery'] or not state['installed']:
        raise ValueError('Installation is incomplete or uninstalled; inspect status/recover first')
    receipt = state['receipt']
    actual = tomllib.loads((target / '.codex/config.toml').read_text(encoding='utf-8')).get('mcp_servers', {}).get('paa_public')
    if actual != receipt['mcp'] or actual.get('enabled') is not True:
        raise ValueError('Installed MCP configuration differs from its receipt')
    params = StdioServerParameters(command=actual['command'], args=actual['args'],
                                  cwd=actual['cwd'], env=actual['env'])
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            names = sorted(tool.name for tool in (await session.list_tools()).tools)
            expected = sorted(LOCAL_TOOL_NAMES)
            if names != expected:
                raise ValueError('Runtime tool contract mismatch')
            result = await session.call_tool('library_status', {})
            if result.isError:
                raise ValueError('Runtime status failed: ' + str(result.content))
            status = result.structuredContent or json.loads(result.content[0].text)
    if Path(status['workspace']).resolve() != target:
        raise ValueError('Runtime belongs to a different workspace')
    if status['runtime_release'] != receipt['mcp']['env']['PAA_RELEASE']:
        raise ValueError('Runtime release differs from the receipt')
    return {'schema_version': 1, 'tools': names, 'runtime_version': status['runtime_version'],
            'runtime_release': status['runtime_release'], 'status': status,
            'desktop_connection_verified': False}


def check(target):
    return asyncio.run(probe(target))
