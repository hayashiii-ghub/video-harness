#!/usr/bin/env python3
"""Pack a private episode snapshot, verify it, or restore it to a new directory."""

import argparse
import ctypes
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile
import unicodedata
import zipfile
from datetime import datetime, timezone


CHUNK = 1024 * 1024
MAX_MANIFEST = 32 * CHUNK
MAX_METADATA = 8 * CHUNK
LABEL_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}\Z")
SHA_PATTERN = re.compile(r"[a-fA-F0-9]{64}\Z")
EXCLUDED_DIRS = {
    ".git", "node_modules", ".venv", "venv", "__pycache__", ".cache",
    "uv-cache", "hf-cache", "model-parts", ".snap", ".archives",
}
CREDENTIAL_DIRS = {".ssh", ".aws", ".gnupg", "creds", ".creds", "credentials", ".credentials"}
CREDENTIAL_FILES = {
    "credentials.json", ".credentials.json", "application_default_credentials.json",
    "service-account.json", "service_account.json", "client_secret.json",
    ".netrc", ".npmrc", ".pypirc", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519",
}


class ArchiveError(Exception):
    pass


def fail(message):
    raise ArchiveError(message)


def absolute(path):
    return Path(os.path.abspath(os.path.expanduser(str(path))))


def stamp(value):
    return (value.st_dev, value.st_ino, value.st_mode, value.st_size,
            value.st_mtime_ns, value.st_ctime_ns)


def regular_stat(path):
    value = path.lstat()
    if not stat.S_ISREG(value.st_mode):
        fail("a required file is a symlink or is not a regular file")
    return value


def open_regular(path):
    expected = regular_stat(path)
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    handle = os.fdopen(os.open(str(path), flags), "rb")
    if stamp(os.fstat(handle.fileno())) != stamp(expected):
        handle.close()
        fail("a file changed while it was being opened")
    return handle, stamp(expected)


def unchanged(handle, path, expected):
    if stamp(os.fstat(handle.fileno())) != expected or stamp(path.lstat()) != expected:
        fail("a file changed while it was being read")


def exclusion(path, is_directory):
    name = path.name
    if name == ".env" or name.startswith(".env.") or name == ".envrc":
        return "environment credentials"
    if name == ".dev.vars" or name.startswith(".dev.vars."):
        return "environment credentials"
    if name in CREDENTIAL_FILES or (name == "auth.json" and ".codex" in path.parts):
        return "credentials"
    if is_directory and name in CREDENTIAL_DIRS:
        return "credentials"
    if is_directory and name in EXCLUDED_DIRS:
        return "excluded directory"
    if name == ".DS_Store" or name.endswith(".log"):
        return "generated metadata or log"
    return None


def safe_path(value):
    if (not isinstance(value, str) or not value or "\\" in value or "\x00" in value
            or value.startswith("/") or any(part in ("", ".", "..") for part in value.split("/"))):
        fail("the archive contains an unsafe path")
    if any(re.match(r"^[A-Za-z]:", part) for part in value.split("/")):
        fail("the archive contains an unsafe drive path")
    return value


def portable_key(value):
    return unicodedata.normalize("NFC", value).casefold()


def inventory(source, exclude_files=()):
    requested = {safe_path(value) for value in exclude_files}
    matched = set()
    root = source.lstat()
    if not stat.S_ISDIR(root.st_mode):
        fail("SOURCE must be a directory, not a symlink")
    files, directories, skipped = {}, {"": stamp(root)}, []
    seen = set()

    def visit(directory):
        with os.scandir(str(directory)) as entries:
            entries = sorted(entries, key=lambda item: item.name)
        for entry in entries:
            path = Path(entry.path)
            relative = safe_path(path.relative_to(source).as_posix())
            value = entry.stat(follow_symlinks=False)
            if not (stat.S_ISREG(value.st_mode) or stat.S_ISDIR(value.st_mode)):
                fail("SOURCE contains a symlink or special file")
            reason = exclusion(path.relative_to(source), stat.S_ISDIR(value.st_mode))
            if reason:
                if relative in requested:
                    fail("--exclude-file names a path already excluded by the default policy")
                skipped.append({"path": relative, "reason": reason})
                continue
            if relative in requested:
                if not stat.S_ISREG(value.st_mode):
                    fail("--exclude-file must name a regular file, not a directory")
                matched.add(relative)
                skipped.append({"path": relative, "reason": "user-requested file exclusion (--exclude-file)"})
                continue
            key = portable_key(relative)
            if key in seen:
                fail("SOURCE contains paths that collide on a Mac filesystem")
            seen.add(key)
            if stat.S_ISDIR(value.st_mode):
                directories[relative] = stamp(value)
                visit(path)
            else:
                files[relative] = stamp(value)

    visit(source)
    if requested != matched:
        fail("--exclude-file must name an existing, included regular file")
    return {"files": files, "directories": directories, "skipped": skipped}


def zip_info(name):
    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.create_system = 3
    info.external_attr = (stat.S_IFREG | 0o600) << 16
    info.compress_type = zipfile.ZIP_DEFLATED
    return info


def add_bytes(archive, label, relative, content):
    archive.writestr(zip_info(label + "/" + relative), content)
    return {"path": relative, "size": len(content), "sha256": hashlib.sha256(content).hexdigest()}


def add_file(archive, label, relative, path, expected):
    handle, opened = open_regular(path)
    if opened != expected:
        handle.close()
        fail("a source file changed before it could be archived")
    digest, size = hashlib.sha256(), 0
    with handle, archive.open(zip_info(label + "/" + relative), "w", force_zip64=True) as output:
        while True:
            chunk = handle.read(CHUNK)
            if not chunk:
                break
            digest.update(chunk)
            size += len(chunk)
            output.write(chunk)
        unchanged(handle, path, expected)
    return {"path": relative, "size": size, "sha256": digest.hexdigest()}


def selected_file(value, source):
    path = Path(os.path.expanduser(str(value)))
    path = absolute(path if path.is_absolute() else source / path)
    expected = regular_stat(path)
    if exclusion(path, False):
        fail("a selected final or thumbnail is excluded by the credential/log policy")
    return path, stamp(expected)


def load_metadata(value, source):
    if value is None:
        return None
    if value.lstrip().startswith("{"):
        raw = value.encode("utf-8")
    else:
        path = Path(os.path.expanduser(value))
        path = absolute(path if path.is_absolute() else source / path)
        if exclusion(path, False):
            fail("the metadata file is excluded by the credential/log policy")
        handle, expected = open_regular(path)
        with handle:
            raw = handle.read(MAX_METADATA + 1)
            unchanged(handle, path, expected)
    if len(raw) > MAX_METADATA:
        fail("metadata is too large")
    try:
        result = json.loads(raw)
    except (ValueError, UnicodeError):
        fail("metadata must be a JSON object or a readable JSON file")
    if not isinstance(result, dict):
        fail("metadata must be a JSON object")
    return json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8") + b"\n"


def readme(label, has_metadata):
    metadata = ("実行環境の版、Macのフォント、再出力コマンド、採用完成品とソースの対応範囲は `metadata.json` を確認してください。"
                if has_metadata else "metadata.json は未提供です。外部依存・版・再出力条件は未記録です。")
    return ("# " + label + "\n\n"
            "Mac原本を残すための非公開保管コピーです。このZIPの作成だけではDriveへの保存完了を意味しません。\n\n"
            "- `project/`: 保管時点の台本・編集コード・素材・音声。\n"
            "- `final/`: 明示して選んだ完成品と、指定があればサムネイル。\n"
            "- `manifest.json`: 収録ファイルのサイズ・SHA-256と、除外した項目。除外ディレクトリの中身は走査していません。\n\n"
            + metadata + "\n\n"
            "Macの新しいローカルフォルダへ復元し、`project/` を作業ディレクトリにして、記録したコマンドを実行します。"
            "既存音声からの再編集ではAPIキーは不要です。再生成を行う場合の資格情報はこのZIPに含めません。"
            "Mac専用フォントや `aac_at` が必要な構成は、その環境も別途必要です。\n\n"
            "採用完成品と現在の編集コードは作成時点が異なる場合があります。"
            "ファイルのSHA照合は保管内容の一致を示し、過去の完成品が現在のコードから完全再現できることは保証しません。"
            "\n\n"
            "戻すときは、Driveから落としたZIPを、元のSHA-256を指定して新しいフォルダへ戻します。\n\n"
            "```sh\n"
            "python3 /path/to/<このリポジトリ>/common/archive.py restore /path/to/archive.zip --sha256 SHA256 --out /path/to/new-folder\n"
            "```\n").encode("utf-8")


def file_digest(handle):
    digest = hashlib.sha256()
    handle.seek(0)
    while True:
        chunk = handle.read(CHUNK)
        if not chunk:
            break
        digest.update(chunk)
    handle.seek(0)
    return digest.hexdigest()


def verified_archive(archive):
    entries, portable = {}, set()
    for info in archive.infolist():
        name = safe_path(info.filename)
        if getattr(info, "orig_filename", name) != name:
            fail("the archive contains a truncated path")
        if name in entries or portable_key(name) in portable:
            fail("the archive contains duplicate or colliding paths")
        mode = stat.S_IFMT(info.external_attr >> 16)
        if info.is_dir() or mode not in (0, stat.S_IFREG) or info.flag_bits & 1:
            fail("the archive contains a link, special, directory, or encrypted entry")
        entries[name] = info
        portable.add(portable_key(name))
    manifests = [name for name in entries if len(name.split("/")) == 2 and name.endswith("/manifest.json")]
    if len(manifests) != 1:
        fail("the archive must contain one root manifest")
    manifest_name = manifests[0]
    label = manifest_name.split("/")[0]
    if not LABEL_PATTERN.fullmatch(label):
        fail("the archive label is invalid")
    if entries[manifest_name].file_size > MAX_MANIFEST:
        fail("the manifest is too large")
    try:
        manifest = json.loads(archive.read(entries[manifest_name]))
    except (ValueError, UnicodeError):
        fail("the manifest is not valid JSON")
    if (not isinstance(manifest, dict) or manifest.get("format") != "shigoto-video-archive"
            or manifest.get("version") != 1 or manifest.get("label") != label
            or not isinstance(manifest.get("snapshot_at"), str)
            or not isinstance(manifest.get("payload"), list)):
        fail("the manifest format is invalid")
    payload, expected_names, total = [], {manifest_name}, 0
    project_count, project_bytes = 0, 0
    for record in manifest["payload"]:
        if not isinstance(record, dict) or set(record) != {"path", "size", "sha256"}:
            fail("a manifest record is invalid")
        relative = safe_path(record["path"])
        if (not (relative.startswith("project/") or relative.startswith("final/")
                 or relative in ("README.md", "metadata.json"))
                or type(record["size"]) is not int or record["size"] < 0
                or not isinstance(record["sha256"], str) or not SHA_PATTERN.fullmatch(record["sha256"])):
            fail("a manifest record is invalid")
        name = label + "/" + relative
        if name in expected_names or name not in entries or entries[name].file_size != record["size"]:
            fail("manifest paths or sizes do not match the archive")
        expected_names.add(name)
        digest, size = hashlib.sha256(), 0
        with archive.open(entries[name]) as handle:
            while True:
                chunk = handle.read(CHUNK)
                if not chunk:
                    break
                size += len(chunk)
                digest.update(chunk)
        if size != record["size"] or digest.hexdigest() != record["sha256"].lower():
            fail("an archived file does not match its SHA-256")
        total += size
        if relative.startswith("project/"):
            project_count += 1
            project_bytes += size
        payload.append((relative, entries[name], record))
    if expected_names != set(entries):
        fail("the archive contains files absent from the manifest")
    if (type(manifest.get("payload_count")) is not int or manifest["payload_count"] != len(payload)
            or type(manifest.get("payload_bytes")) is not int or manifest["payload_bytes"] != total):
        fail("manifest totals do not match the archive")
    source = manifest.get("source")
    if (not isinstance(source, dict) or type(source.get("file_count")) is not int
            or source["file_count"] != project_count or type(source.get("total_bytes")) is not int
            or source["total_bytes"] != project_bytes or not isinstance(source.get("skipped"), list)):
        fail("manifest source totals are invalid")
    for entry in source["skipped"]:
        if not isinstance(entry, dict) or set(entry) != {"path", "reason"} or not isinstance(entry["reason"], str):
            fail("the manifest exclusion list is invalid")
        safe_path(entry["path"])
    if label + "/README.md" not in entries or not any(path.startswith("final/") for path, _, _ in payload):
        fail("the archive is missing its README or selected final")
    # A file cannot also be the parent directory of another restored file.
    all_paths = {path for path, _, _ in payload}
    portable_paths = {portable_key(path) for path in all_paths}
    for path in all_paths:
        parts = path.split("/")
        if any(portable_key("/".join(parts[:index])) in portable_paths for index in range(1, len(parts))):
            fail("the archive contains a file/directory path conflict")
    return manifest, payload


def archive_summary(manifest, digest):
    return {"ok": True, "sha256": digest, "source_files": manifest["source"]["file_count"],
            "source_bytes": manifest["source"]["total_bytes"], "payload_files": manifest["payload_count"],
            "payload_bytes": manifest["payload_bytes"], "skipped_entries": len(manifest["source"]["skipped"])}


def fsync_file(path):
    with path.open("rb") as handle:
        os.fsync(handle.fileno())


def temporary_file(parent, suffix):
    descriptor, name = tempfile.mkstemp(prefix=".video-archive-", suffix=suffix, dir=str(parent))
    os.close(descriptor)
    return Path(name)


def remove_owned(path, inode):
    try:
        current = path.lstat()
        if (current.st_dev, current.st_ino) == inode:
            path.unlink()
    except FileNotFoundError:
        pass


def pack(args):
    if not LABEL_PATTERN.fullmatch(args.label):
        fail("LABEL must be 1-80 ASCII letters, digits, dots, underscores, or hyphens, starting with a letter or digit")
    source, output = absolute(args.source), absolute(args.out)
    sidecar = Path(str(output) + ".sha256")
    if output.suffix.lower() != ".zip" or not output.parent.is_dir():
        fail("--out must be a .zip file in an existing directory")
    if os.path.lexists(str(output)) or os.path.lexists(str(sidecar)):
        fail("the output ZIP or SHA-256 sidecar already exists")
    exclude_files = getattr(args, "exclude_file", ())
    before = inventory(source, exclude_files)
    try:
        inside = output.relative_to(source)
    except ValueError:
        inside = None
    if inside is not None and not any(part in EXCLUDED_DIRS for part in inside.parts[:-1]):
        fail("the output ZIP cannot be inside the included project tree")
    selections = [selected_file(args.final, source)]
    selections.extend(selected_file(value, source) for value in args.extra_final)
    if args.thumbnail:
        selections.append(selected_file(args.thumbnail, source))
    if len({portable_key(path.name) for path, _ in selections}) != len(selections):
        fail("the final and thumbnail filenames collide")
    metadata = load_metadata(args.metadata, source)
    snapshot_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    payload = []
    temporary, temporary_sha = temporary_file(output.parent, ".zip"), None
    published = []
    try:
        with zipfile.ZipFile(str(temporary), "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as archive:
            for relative, expected in sorted(before["files"].items()):
                payload.append(add_file(archive, args.label, "project/" + relative, source / relative, expected))
            for path, expected in selections:
                payload.append(add_file(archive, args.label, "final/" + path.name, path, expected))
            payload.append(add_bytes(archive, args.label, "README.md", readme(args.label, metadata is not None)))
            if metadata is not None:
                payload.append(add_bytes(archive, args.label, "metadata.json", metadata))
            manifest = {"format": "shigoto-video-archive", "version": 1, "label": args.label,
                        "snapshot_at": snapshot_at,
                        "source": {"file_count": len(before["files"]),
                                   "total_bytes": sum(value[3] for value in before["files"].values()),
                                   "skipped": before["skipped"]},
                        "payload_count": len(payload), "payload_bytes": sum(item["size"] for item in payload),
                        "payload": payload}
            content = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
            if len(content) > MAX_MANIFEST:
                fail("the manifest is too large")
            archive.writestr(zip_info(args.label + "/manifest.json"), content)
        if before != inventory(source, exclude_files):
            fail("SOURCE changed while the archive was being created")
        for path, expected in selections:
            if stamp(regular_stat(path)) != expected:
                fail("the selected final or thumbnail changed during packing")
        fsync_file(temporary)
        with temporary.open("rb") as handle:
            digest = file_digest(handle)
            with zipfile.ZipFile(handle) as archive:
                verified_archive(archive)
        temporary_sha = temporary_file(output.parent, ".sha256")
        with temporary_sha.open("w", encoding="utf-8") as handle:
            handle.write(digest + "  " + output.name + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        # Hard-link publication refuses an existing destination without a check/rename race.
        for origin, destination in ((temporary, output), (temporary_sha, sidecar)):
            os.link(str(origin), str(destination))
            value = destination.lstat()
            published.append((destination, (value.st_dev, value.st_ino)))
        return archive_summary(manifest, digest)
    except BaseException:
        for path, inode in reversed(published):
            remove_owned(path, inode)
        raise
    finally:
        temporary.unlink(missing_ok=True)
        if temporary_sha is not None:
            temporary_sha.unlink(missing_ok=True)


def publish_directory(source, destination):
    # POSIX rename can replace an empty directory, so use the OS no-replace operation.
    if sys.platform == "darwin":
        function = ctypes.CDLL(None, use_errno=True).renamex_np
        function.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint)
        result = function(os.fsencode(source), os.fsencode(destination), 4)
    elif sys.platform.startswith("linux"):
        function = getattr(ctypes.CDLL(None, use_errno=True), "renameat2", None)
        if function is None:
            fail("this platform lacks atomic no-overwrite directory publication")
        function.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
        result = function(-100, os.fsencode(source), -100, os.fsencode(destination), 1)
    elif os.name == "nt":
        os.rename(str(source), str(destination))
        return
    else:
        fail("this platform lacks atomic no-overwrite directory publication")
    if result != 0:
        number = ctypes.get_errno()
        if number in (errno.EEXIST, errno.ENOTEMPTY):
            fail("the restore destination already exists")
        raise OSError(number, "atomic directory publication failed")


def inspect_archive(args, restore=False):
    if not SHA_PATTERN.fullmatch(args.sha256):
        fail("--sha256 must be the expected 64-character SHA-256")
    path = absolute(args.archive)
    output = absolute(args.out) if restore else None
    if output is not None and (os.path.lexists(str(output)) or not output.parent.is_dir()):
        fail("the restore destination must be new and its parent directory must exist")
    handle, expected = open_regular(path)
    staging = None
    with handle:
        digest = file_digest(handle)
        if digest != args.sha256.lower():
            fail("the ZIP SHA-256 does not match the expected value")
        with zipfile.ZipFile(handle) as archive:
            manifest, payload = verified_archive(archive)
            unchanged(handle, path, expected)
            if restore:
                staging = Path(tempfile.mkdtemp(prefix=".video-restore-", dir=str(output.parent)))
                try:
                    root = staging / manifest["label"]
                    root.mkdir(mode=0o700)
                    for relative, info, record in payload:
                        target = root.joinpath(*relative.split("/"))
                        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                        descriptor = os.open(str(target), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                        size, content_digest = 0, hashlib.sha256()
                        with os.fdopen(descriptor, "wb") as destination, archive.open(info) as origin:
                            while True:
                                chunk = origin.read(CHUNK)
                                if not chunk:
                                    break
                                destination.write(chunk)
                                content_digest.update(chunk)
                                size += len(chunk)
                            destination.flush()
                            os.fsync(destination.fileno())
                        if size != record["size"] or content_digest.hexdigest() != record["sha256"].lower():
                            fail("a file changed between archive verification and restoration")
                    manifest_info = archive.getinfo(manifest["label"] + "/manifest.json")
                    manifest_path = root / "manifest.json"
                    with manifest_path.open("xb") as destination:
                        os.chmod(str(manifest_path), 0o600)
                        destination.write(archive.read(manifest_info))
                        destination.flush()
                        os.fsync(destination.fileno())
                    unchanged(handle, path, expected)
                    publish_directory(staging, output)
                    staging = None
                finally:
                    if staging is not None:
                        shutil.rmtree(str(staging))
        if not restore:
            unchanged(handle, path, expected)
    return archive_summary(manifest, digest)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "invalid arguments; use --help\n")


def main(argv=None):
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    create = commands.add_parser("pack", help="create a new private snapshot without changing SOURCE")
    create.add_argument("source")
    create.add_argument("--label", required=True)
    create.add_argument("--out", required=True)
    create.add_argument("--final", required=True, help="selected final; relative paths are relative to SOURCE")
    create.add_argument("--extra-final", action="append", default=[], help="additional selected final or thumbnail; repeat as needed")
    create.add_argument("--thumbnail", help="optional thumbnail; relative paths are relative to SOURCE")
    create.add_argument("--metadata", help="JSON object or JSON file path, relative to SOURCE")
    create.add_argument("--exclude-file", action="append", default=[],
                        help="omit a regular SOURCE-relative file from project/; selected finals are independent; repeat as needed")
    for name in ("verify", "restore"):
        command = commands.add_parser(name)
        command.add_argument("archive")
        command.add_argument("--sha256", required=True)
        if name == "restore":
            command.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "pack":
            result = pack(args)
        else:
            result = inspect_archive(args, restore=args.command == "restore")
        print(json.dumps({"command": args.command, **result}, ensure_ascii=False))
        return 0
    except ArchiveError as error:
        print(json.dumps({"ok": False, "error": str(error)}), file=sys.stderr)
    except (OSError, zipfile.BadZipFile, RuntimeError, ValueError, KeyError, NotImplementedError) as error:
        print(json.dumps({"ok": False, "error": "archive operation failed", "kind": type(error).__name__}), file=sys.stderr)
    except KeyboardInterrupt:
        print(json.dumps({"ok": False, "error": "interrupted"}), file=sys.stderr)
        return 130
    return 1


if __name__ == "__main__":
    sys.exit(main())
