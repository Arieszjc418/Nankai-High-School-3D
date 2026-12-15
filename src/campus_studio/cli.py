import argparse
import subprocess
import sys
from .core import ToolResult
from .doctor import doctor


def dispatch():
    parser = argparse.ArgumentParser(prog='campus')
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('doctor').set_defaults(run=lambda _: doctor())
    from .evidence import evidence_check
    evidence = commands.add_parser('evidence').add_subparsers(required=True).add_parser('check')
    evidence.add_argument('--all', action='store_true', required=True)
    evidence.set_defaults(run=lambda _: evidence_check())
    from .survey import survey_fit
    from .camera import camera_solve
    survey = commands.add_parser('survey').add_subparsers(required=True).add_parser('fit')
    survey.add_argument('--image', required=True)
    survey.set_defaults(run=lambda a: survey_fit(a.image))
    camera = commands.add_parser('camera').add_subparsers(required=True).add_parser('solve')
    camera.add_argument('--photo',required=True)
    camera.set_defaults(run=lambda a: camera_solve(a.photo))
    from .build import asset_build, build_all
    from .evidence import catalog
    from .review import asset_review
    from .blender_runner import invoke
    from .core import BUILD
    build = commands.add_parser('build')
    group = build.add_mutually_exclusive_group(required=True)
    group.add_argument('--all', action='store_true')
    group.add_argument('--asset')
    build.add_argument('--expected-digest')
    build.set_defaults(run=lambda a: ToolResult(passed=True,artifacts={'assets':list(build_all(*catalog()))})
                       if a.all else asset_build(a.asset,a.expected_digest))
    review = commands.add_parser('review')
    review.add_argument('--asset',required=True)
    review.set_defaults(run=lambda a:asset_review(a.asset))
    verify = commands.add_parser('verify')
    verify.add_argument('--asset')
    verify.set_defaults(run=lambda a:asset_review(a.asset) if a.asset else parser.error('verify needs --asset or an action'))
    actions = verify.add_subparsers()
    fixtures = actions.add_parser('fixtures')
    fixtures.add_argument('--cases',required=True)
    fixtures.add_argument('--resolution',default=256,type=int)
    fixtures.set_defaults(run=lambda a:invoke('fixtures',folder=str(BUILD/'fixtures'),cases=a.cases.split(','),resolution=a.resolution))
    from .release import preview, release, verify_delivery
    commands.add_parser('preview', help='用公开素材生成本地双院预览，不发布').set_defaults(run=lambda _: preview())
    from .models import SourceInput
    from .sources import reference_list, reference_register
    from .core import read
    reference = commands.add_parser('reference').add_subparsers(required=True)
    register = reference.add_parser('register')
    register.add_argument('--source',required=True)
    register.set_defaults(run=lambda a: reference_register(SourceInput.model_validate(read(a.source))))
    listing = reference.add_parser('list')
    listing.add_argument('--asset',required=True)
    listing.set_defaults(run=lambda a:reference_list(a.asset))
    def status(_):
        from .status import project_status
        return project_status()
    commands.add_parser('status').set_defaults(run=status)
    publish = commands.add_parser('release')
    publish.add_argument('--expected-digest')
    publish.set_defaults(run=lambda a:release(a.expected_digest))
    delivery = actions.add_parser('delivery')
    delivery.add_argument('--path',required=True)
    delivery.set_defaults(run=lambda a:verify_delivery(a.path))
    from .editor import configure
    configure(commands)
    args = parser.parse_args()
    return args.run(args)


def main():
    try:
        result = dispatch()
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        result = ToolResult(ok=False, passed=False, errors=[str(exc)])
    print(result.model_dump_json(by_alias=True))
    sys.exit(0 if result.ok and result.passed is not False and not result.errors else 1)


if __name__ == '__main__':
    main()
