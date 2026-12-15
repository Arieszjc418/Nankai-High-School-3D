"""Read-only inventory and optimistic write tokens, not a release verdict."""
from . import build
from .core import ToolResult
from .evidence import catalog, coverage


def project_status() -> ToolResult:
    from .release import project_digest

    data, refs, mats = catalog(check_files=False)
    assets = []
    for key, (asset, evidence) in data.items():
        row = coverage(asset, evidence)
        expected = None
        if row['built']:
            expected, _ = build.inputs(key, refs=refs, mats=mats)
        assets.append({
            'id': key, 'name': asset.name, 'campus': asset.campus, 'kind': asset.kind,
            'authoring': asset.authoring, 'status': row['status'], 'expected_digest': expected,
            'visuals': len(row['built']), 'missing': len(row['missing']), 'conflicts': len(row['conflicts']),
        })
    return ToolResult(input_digest=project_digest(), artifacts={
        'assets': assets, 'sources': len(refs), 'ready': sum(bool(a['expected_digest']) for a in assets),
        'coverage_complete': all(a['status'] == 'complete' for a in assets),
    })
