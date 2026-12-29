"""Local command line. JSON goes to stdout, diagnostics go to stderr."""

import argparse
import json
import sys
from pathlib import Path
from zipfile import BadZipFile

import cv2

from vibvis import __version__
from vibvis.analysis import analyze
from vibvis.dataset import build_dataset
from vibvis.report import Report
from vibvis.video import VideoError


def parser():
    root = argparse.ArgumentParser(prog="vibvis", description=__doc__)
    root.add_argument("--version", action="version", version=__version__)
    commands = root.add_subparsers(dest="command", required=True)
    for name, help_text in (
        ("inspect", "Check stream specs, timestamps and alignment"),
        ("compare", "Measure full-frame or regional differences"),
    ):
        sub = commands.add_parser(name, help=help_text)
        sub.add_argument("reference", type=Path, help="Local reference MP4")
        sub.add_argument("outputs", type=Path, nargs="+", help="One or more output MP4 files")
        if name == "compare":
            sub.add_argument("--mask", type=Path, help="PNG, NPZ alpha or binary MP4")
            sub.add_argument("--report", type=Path, help="New HTML file with frame samples")
            sub.add_argument(
                "--include-video",
                action="store_true",
                help="Embed full MP4 files including audio in HTML",
            )
    sub = commands.add_parser("dataset", help="Generate synthetic TEST or product fixtures locally")
    sub.add_argument("directory", type=Path, help="New directory")
    sub.add_argument("--cases", nargs="+", default=["W01"], help="W01–W10 or R01–R05")
    sub.add_argument("--seed", type=int, default=42)
    sub = commands.add_parser("residue", help="Experimental projection of a known TEST overlay")
    sub.add_argument("reference", type=Path, help="Clean reference MP4")
    sub.add_argument("marked", type=Path, help="Matching input with the TEST overlay")
    sub.add_argument("outputs", type=Path, nargs="+", help="Output MP4 files")
    sub.add_argument("--mask", type=Path, required=True, help="Known mark pixels: PNG, NPZ or MP4")
    return root


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "residue":
            from vibvis.residue import analyze_residue

            result = analyze_residue(args.reference, args.marked, args.outputs, args.mask)
            print(json.dumps(result, indent=2, allow_nan=False))
            return 0
        if args.command == "dataset":
            build_dataset(args.directory, tuple(args.cases), args.seed)
            print(json.dumps({"manifest": str(args.directory / "manifest.json")}))
            return 0
        report = getattr(args, "report", None)
        if getattr(args, "include_video", False) and not report:
            raise ValueError("--include-video requires --report")
        view = Report(report) if report else None
        data = analyze(
            args.reference,
            args.outputs,
            mask=getattr(args, "mask", None),
            inspect=args.command == "inspect",
            preview=view.sample if view else None,
        )
        if view:
            view.write(data, [args.reference, *args.outputs] if args.include_video else [])
        print(json.dumps(data, indent=2, allow_nan=False))
        return 0
    except (ValueError, OSError, EOFError, KeyError, BadZipFile, VideoError, cv2.error) as exc:
        print(f"vibvis: {exc}", file=sys.stderr)
        return 2
