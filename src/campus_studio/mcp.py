"""Project-scoped stdio tools. Importing this module only registers handlers."""
from collections.abc import Callable
from http.client import HTTPException
from subprocess import CalledProcessError

from mcp.server import MCPServer
from mcp.types import ToolAnnotations

from . import build, review, sources, status
from .core import ToolResult
from .models import SourceInput

server = MCPServer('campus-studio', instructions=(
    'Use project_status first. Asset expected_digest and project input_digest are distinct. '
    'ok reports execution, pass=null is informational, and skipped checks never count as passing.'
))
_read_only = ToolAnnotations(readOnlyHint=True, openWorldHint=False)


def _call(operation: Callable[..., ToolResult], *args) -> ToolResult:
    try:
        return operation(*args)
    except (ValueError, OSError, CalledProcessError, HTTPException) as exc:
        return ToolResult(ok=False, passed=False, errors=[str(exc)])


@server.tool()
def reference_register(source: SourceInput) -> ToolResult:
    """Archive one public HTTP(S) source or project archive file and record its computed SHA-256."""
    return _call(sources.reference_register, source)


@server.tool(annotations=_read_only)
def reference_list(asset_id: str) -> ToolResult:
    """List the sources cited by an asset's accepted, unknown and disputed claims."""
    return _call(sources.reference_list, asset_id)


@server.tool()
def survey_fit(image_id: str) -> ToolResult:
    """Fit saved controls to an indexed map image; write the transform, overlay and holdout metrics."""
    from .survey import survey_fit as fit
    return _call(fit, image_id)


@server.tool()
def camera_solve(photo_id: str) -> ToolResult:
    """Solve a registered photo from saved camera constraints and report vertical measurements."""
    from .camera import camera_solve as solve
    return _call(solve, photo_id)


@server.tool()
def asset_build(asset_id: str, expected_digest: str) -> ToolResult:
    """Build one admitted asset in background Blender using its project_status expected_digest."""
    return _call(build.asset_build, asset_id, expected_digest)


@server.tool()
def asset_review(asset_id: str) -> ToolResult:
    """Check the saved asset, its supports, review images and GLB round-trip; never the live scene."""
    return _call(review.asset_review, asset_id)


@server.tool(annotations=_read_only)
def project_status() -> ToolResult:
    """List asset coverage, build tokens and the project input_digest. Does not run verification."""
    return _call(status.project_status)


@server.tool(annotations=ToolAnnotations(destructiveHint=True, openWorldHint=False))
def project_export(expected_digest: str) -> ToolResult:
    """Run full release checks and switch local current on success. Use project_status input_digest."""
    from .release import release
    return _call(release, expected_digest)


if __name__ == '__main__':
    server.run()
