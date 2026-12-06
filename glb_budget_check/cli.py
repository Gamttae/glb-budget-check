"""Command-line interface for glb-budget-check."""

from __future__ import annotations

import argparse
import sys

from . import __version__
from .asset import AssetError, analyze_asset
from .budget import Budget, evaluate_all, parse_size
from .report import render_json, render_markdown, render_table


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="glb-budget-check",
        description=(
            "Inspect .glb/.gltf assets without Blender or a browser, and fail CI when "
            "triangles, draw calls, texture resolution or file size exceed a budget."
        ),
        epilog=(
            "examples:\n"
            "  glb-budget-check hero.glb\n"
            "  glb-budget-check models/*.glb --max-tris 20000 --max-texture-res 2048\n"
            "  glb-budget-check scene.gltf --max-bytes 2MB --max-draw-calls 40 --json\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("assets", nargs="+", metavar="ASSET", help=".glb or .gltf file")
    parser.add_argument(
        "--max-tris", type=int, metavar="N", help="maximum total triangles"
    )
    parser.add_argument(
        "--max-vertices", type=int, metavar="N", help="maximum total vertices"
    )
    parser.add_argument(
        "--max-draw-calls", type=int, metavar="N", help="maximum estimated draw calls"
    )
    parser.add_argument(
        "--max-texture-res", type=int, metavar="PX", help="maximum texture width or height"
    )
    parser.add_argument(
        "--max-bytes",
        type=parse_size,
        metavar="SIZE",
        help="maximum shipped size, including external buffers/images (e.g. 500KB, 2MB)",
    )
    parser.add_argument(
        "--max-materials", type=int, metavar="N", help="maximum material count"
    )
    parser.add_argument("--max-bones", type=int, metavar="N", help="maximum joints per skin")
    parser.add_argument(
        "--max-animations", type=int, metavar="N", help="maximum animation clip count"
    )
    parser.add_argument(
        "--format",
        choices=("table", "markdown", "json"),
        default="table",
        help="report format (default: table)",
    )
    parser.add_argument("--json", action="store_true", help="shorthand for --format json")
    parser.add_argument("--markdown", action="store_true", help="shorthand for --format markdown")
    parser.add_argument("--quiet", action="store_true", help="print nothing on success")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def _resolve_format(parser: argparse.ArgumentParser, args: argparse.Namespace) -> str:
    if args.json and args.markdown:
        parser.error("use only one of --json / --markdown")
    if args.json:
        return "json"
    if args.markdown:
        return "markdown"
    return args.format


def _validate_limits(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    for name in (
        "max_tris",
        "max_vertices",
        "max_draw_calls",
        "max_texture_res",
        "max_materials",
        "max_bones",
        "max_animations",
    ):
        value = getattr(args, name)
        if value is not None and value < 0:
            parser.error(f"--{name.replace('_', '-')} cannot be negative")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    fmt = _resolve_format(parser, args)
    _validate_limits(parser, args)

    budget = Budget(
        max_tris=args.max_tris,
        max_vertices=args.max_vertices,
        max_draw_calls=args.max_draw_calls,
        max_texture_res=args.max_texture_res,
        max_bytes=args.max_bytes,
        max_materials=args.max_materials,
        max_bones=args.max_bones,
        max_animations=args.max_animations,
    )

    stats = []
    for path in args.assets:
        try:
            stats.append(analyze_asset(path))
        except AssetError as exc:
            print(f"error: {path}: {exc}", file=sys.stderr)
            return 2

    violations = evaluate_all(stats, budget)
    if fmt == "json":
        print(render_json(stats, budget, violations, checked=not budget.is_empty()), end="")
    elif fmt == "markdown":
        print(render_markdown(stats, budget, violations), end="")
    elif not args.quiet:
        print(render_table(stats, budget, violations), end="")

    if violations:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
