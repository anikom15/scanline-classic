#!/usr/bin/env python3
"""Collect, hash, archive and restore the frozen evidence in this directory."""

import argparse
import hashlib
import json
import os
import shutil
import sys
import zipfile
from pathlib import Path, PurePosixPath

EVIDENCE = Path(__file__).resolve().parent
MANIFEST = EVIDENCE / "MANIFEST.sha256"
ARCHIVE_HASH = EVIDENCE / "ARCHIVE.sha256"
DEFAULT_ARCHIVE = EVIDENCE.parent / "evidence-archive.zip"


def long_path(path):
    """Return path in a form that is not limited to 260 characters on Windows."""
    text = os.path.abspath(path)
    if os.name == "nt" and not text.startswith("\\\\?\\"):
        text = "\\\\?\\" + text
    return text


def sha256(path):
    """Return the hex SHA-256 of a file."""
    digest = hashlib.sha256()
    with open(long_path(path), "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def read_manifest():
    """Return {relative POSIX path: hash}, rejecting paths that escape."""
    entries = {}
    for line in MANIFEST.read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        parts = PurePosixPath(name).parts
        if name.startswith("/") or ".." in parts or ":" in name:
            raise SystemExit(f"unsafe manifest path: {name}")
        entries[name] = digest
    return entries


def source_files(path):
    """Yield the files at or below path, skipping Python and shader caches."""
    if os.path.isfile(long_path(path)):
        yield ""
        return
    if not os.path.isdir(long_path(path)):
        raise SystemExit(f"missing source: {path}")
    def unreadable(error):
        """Fail instead of letting os.walk skip the directory."""
        raise SystemExit(f"cannot read source: {error}")

    top = long_path(path)
    for root, directories, files in os.walk(top, onerror=unreadable):
        directories[:] = [d for d in directories
                          if d != "__pycache__" and "vulkan-cache" not in d]
        for name in files:
            yield os.path.relpath(os.path.join(root, name), top)


def under(entries, prefix):
    """Return the manifest entries at or below a relative POSIX path."""
    return {name: digest for name, digest in entries.items()
            if name == prefix or name.startswith(prefix + "/")}


def collect(args):
    """Copy the files listed in sources.json from var/ and write the manifest.

    var/ may be purged. Files already in the manifest whose originals are gone
    keep their recorded hash, provided the evidence copy still matches it.
    """
    if not os.path.isdir(long_path(args.source)):
        raise SystemExit(f"source directory not found: {args.source}")
    previous = read_manifest() if MANIFEST.exists() else {}
    sources = json.loads((EVIDENCE / "sources.json").read_text(encoding="utf-8"))
    entries = {}
    empty = []
    for subject, paths in sources.items():
        for listed in paths:
            origin = args.source / listed
            recorded = under(previous, (PurePosixPath(subject) / listed).as_posix())
            if recorded and not os.path.exists(long_path(origin)):
                found = []
            else:
                found = list(source_files(origin))
            if not found and not recorded:
                empty.append(listed)
            collected = set()
            for relative in found:
                source = origin / relative if relative else origin
                name = (PurePosixPath(subject) / listed
                        / Path(relative).as_posix()).as_posix()
                target = EVIDENCE / name
                digest = sha256(source)
                if not os.path.exists(long_path(target)):
                    os.makedirs(long_path(target.parent), exist_ok=True)
                    shutil.copyfile(long_path(source), long_path(target))
                if sha256(target) != digest:
                    raise SystemExit(f"differs from source: {name}")
                entries[name] = digest
                collected.add(name)
            purged = {name: recorded[name] for name in recorded.keys() - collected}
            missing, changed = check(purged)
            if missing:
                raise SystemExit(f"missing from evidence: {min(missing)}")
            if changed:
                raise SystemExit(f"changed in evidence: {min(changed)}")
            entries.update(purged)
    MANIFEST.write_text(
        "".join(f"{entries[name]}  {name}\n" for name in sorted(entries)),
        encoding="utf-8", newline="\n")
    print(f"collected {len(entries)} files")
    for listed in empty:
        print(f"no files in source: {listed}", file=sys.stderr)
    return 1 if empty else 0


def check(entries):
    """Return (missing, changed) manifest paths."""
    missing, changed = [], []
    for name, digest in entries.items():
        if not os.path.isfile(long_path(EVIDENCE / name)):
            missing.append(name)
        elif sha256(EVIDENCE / name) != digest:
            changed.append(name)
    return missing, changed


def verify(args):
    """Report files that are missing or differ from the manifest."""
    missing, changed = check(read_manifest())
    for label, names in (("missing", missing), ("changed", changed)):
        for name in names:
            print(f"{label}: {name}")
    print(f"{len(missing)} missing, {len(changed)} changed")
    return 1 if missing or changed else 0


def pack(args):
    """Write a reproducible ZIP of every manifest file and record its hash."""
    entries = read_manifest()
    missing, changed = check(entries)
    if missing or changed:
        raise SystemExit(f"refusing to pack: {len(missing)} missing, "
                         f"{len(changed)} changed; run verify")
    # Stored entries with fixed metadata give the same bytes on every machine.
    with zipfile.ZipFile(long_path(args.archive), "w") as archive:
        for name in sorted(entries):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info.file_size = os.path.getsize(long_path(EVIDENCE / name))
            with open(long_path(EVIDENCE / name), "rb") as source, \
                    archive.open(info, "w") as target:
                shutil.copyfileobj(source, target, 1 << 20)
    digest = sha256(args.archive)
    ARCHIVE_HASH.write_text(f"{digest}  {DEFAULT_ARCHIVE.name}\n",
                            encoding="utf-8", newline="\n")
    print(f"{digest}  {args.archive}")


def restore(args):
    """Restore missing files after checking the archive and each file hash."""
    expected = ARCHIVE_HASH.read_text(encoding="utf-8").split()[0]
    if sha256(args.archive) != expected:
        raise SystemExit(f"archive hash mismatch: {args.archive}")
    entries = read_manifest()
    restored = 0
    with zipfile.ZipFile(long_path(args.archive)) as archive:
        for name, digest in entries.items():
            target = args.dest / name
            if os.path.exists(long_path(target)):
                if sha256(target) != digest and not args.force:
                    raise SystemExit(
                        f"changed file, use --force to replace: {target}")
                if sha256(target) == digest:
                    continue
            data = archive.read(name)
            if hashlib.sha256(data).hexdigest() != digest:
                raise SystemExit(f"archive entry hash mismatch: {name}")
            os.makedirs(long_path(target.parent), exist_ok=True)
            with open(long_path(target), "wb") as stream:
                stream.write(data)
            restored += 1
    print(f"restored {restored} of {len(entries)} files")


def main(argv=None):
    """Run the selected command and return its exit status."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("collect", help="copy evidence from var/")
    command.add_argument("--source", type=Path, required=True,
                         help="the var/ directory holding the originals")
    command.set_defaults(run=collect)
    commands.add_parser(
        "verify", help="check files against the manifest").set_defaults(
            run=verify)
    for name, run, text in (("pack", pack, "create the ZIP archive"),
                            ("restore", restore, "recover files from the ZIP")):
        command = commands.add_parser(name, help=text)
        command.add_argument("--archive", type=Path, default=DEFAULT_ARCHIVE)
        command.set_defaults(run=run)
    command.add_argument("--dest", type=Path, default=EVIDENCE)
    command.add_argument("--force", action="store_true",
                         help="replace files that differ from the manifest")
    args = parser.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
