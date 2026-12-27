"""Measure the current Git working tree using explicit Git pathspecs."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path


def files_in_scope(specs):
    # Keep Git 2.45 from applying the include prefix length to unrelated exclusions.
    # The untrackable .git path anchors the common prefix at the working directory.
    names = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", ".git", *specs]
    )
    root = Path.cwd().resolve()
    files = set()
    for name in names.split(b"\0"):
        if not name:
            continue
        path = Path(os.fsdecode(name))
        if path.is_absolute() or ".." in path.parts:
            raise SystemExit(f"Path outside the working directory: {path}")
        # Skip deleted files, submodules and links, including linked parents.
        if path.is_file() and path.resolve() == root / path:
            files.add(path)
    return sorted(files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("specs", nargs="+", help="Include a path, glob or '.' before Git exclusions")
    parser.add_argument("--paths", action="store_true", help="Include relative file names")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--structure-only", action="store_true", help="Do not read file contents")
    mode.add_argument("--encoding", help="Count tokens with this tiktoken encoding")
    args = parser.parse_args()

    try:
        files = files_in_scope(args.specs)
    except (FileNotFoundError, subprocess.CalledProcessError):
        parser.error("Run inside a Git working tree with git on PATH.")
    if not files:
        print("No files selected. Check the directory and Git pathspecs.", file=sys.stderr)
    dirs = {parent for path in files for parent in path.parents if parent != Path(".")}
    result = {
        "files": len(files),
        "directories": len(dirs),
        "max_depth": max((len(d.parts) for d in dirs), default=0),
    }
    if args.paths:
        result["paths"] = [path.as_posix() for path in files]
    if not args.structure_only:
        if args.encoding:
            try:
                import tiktoken
                encoder = tiktoken.get_encoding(args.encoding)
            except ImportError:
                parser.error("Token counting needs tiktoken. Omit --encoding for line counts only.")
            except ValueError as exc:
                parser.error(str(exc))
        lines = tokens = 0
        for path in files:
            try:
                text = path.read_text(encoding="utf-8-sig")
            except UnicodeDecodeError:
                parser.error(f"Expected UTF-8 source code. Check pathspecs for {path}")
            if "\0" in text:
                parser.error(f"Binary data in {path}. Narrow the source pathspecs.")
            lines += sum(bool(line.strip()) for line in text.splitlines())
            if args.encoding:
                tokens += len(encoder.encode_ordinary(text))
        result["nonblank_lines"] = lines
        if args.encoding:
            result.update(tokens=tokens, encoding=args.encoding)
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
