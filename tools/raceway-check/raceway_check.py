#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Action Intelligence, Inc.
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
"""Inspect Apple projects offline and print commands for a trusted Mac."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

VERSION = "1.0.0"
SITE = "https://racewayresearch.com"
MIB = 1024 * 1024
MAX_PROJECTS = 64
MAX_ENTRIES = 60_000
MAX_FILES = 8_000
MAX_RAW = 64 * MIB
MAX_ZIP = 8 * MIB
SKIP = {
    ".git",
    ".hg",
    ".svn",
    ".build",
    ".swiftpm",
    "node_modules",
    ".cache",
    ".venv",
    "venv",
    ".tox",
    "xcuserdata",
    "build",
    "DerivedData",
    "Pods",
    "Carthage",
    ".gradle",
    ".idea",
    "SourcePackages",
    ".xcode-build",
}
PRIVATE_NAMES = {
    ".ssh",
    ".aws",
    ".azure",
    ".kube",
    ".docker",
    ".gnupg",
    ".netrc",
    ".pypirc",
    ".npmrc",
    ".yarnrc",
    ".yarnrc.yml",
    "id_rsa",
    "id_dsa",
    "id_ed25519",
    "id_ecdsa",
    "google-services.json",
    "googleservice-info.plist",
    "auth.json",
    "key.properties",
    ".gitmodules",
    "xcuserdata",
}
PRIVATE_EXT = {
    ".p12",
    ".pfx",
    ".p8",
    ".pem",
    ".key",
    ".jks",
    ".keystore",
    ".kdbx",
    ".cer",
    ".crt",
    ".mobileprovision",
    ".provisionprofile",
    ".keychain",
    ".keychain-db",
    ".gpg",
    ".asc",
    ".ovpn",
    ".tfstate",
    ".db",
    ".sqlite",
    ".zip",
    ".gz",
    ".tar",
    ".rar",
    ".7z",
    ".dmg",
    ".ipa",
}
PRIVATE_DATA = re.compile(
    rb"-----BEGIN [A-Z0-9 ]{0,48}PRIVATE KEY-----"
    rb"|(?:gh[pousr]_|github_pat_|sk_(?:live|test)_|rk_(?:live|test)_|xox[baprs]-|"
    rb"fs_(?:worker|session|ssh|api|invite|ops)_)[a-zA-Z0-9_-]{16,}"
    rb"|AKIA[A-Z0-9]{16}"
    rb"|(?:https?|ssh|git|postgres(?:ql)?|mysql|mongodb)://[^\s/:]+:[^\s/@]+@"
    rb"|\b(?:api[_-]?key|secret[_-]?key|client[_-]?secret|private[_-]?key|"
    rb"access[_-]?token|password|passwd)[\x22']?\s*[:=]\s*[\x22']?[^\s\x22']{6,}",
    re.IGNORECASE,
)


class Problem(Exception):
    """Messages use fixed wording so a project can't inject text into a terminal."""


def clean(text):
    return (
        bool(text)
        and len(text) <= 1024
        and not any(unicodedata.category(c).startswith("C") for c in text)
        and not PRIVATE_DATA.search(text.encode())
    )


def unsafe_entry(info):
    # Windows directory junctions are also off limits.
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def local(path):
    for item in (*reversed(path.parents), path):
        if unsafe_entry(item.lstat()):
            raise Problem("Use a real folder or file. Links and junctions are skipped.")
    return path


def read_file(path, limit):
    local(path)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
        raise Problem("A required file is too large or is not a regular file.")
    flags = (
        os.O_RDONLY
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_BINARY", 0)
        | getattr(os, "O_NONBLOCK", 0)
    )
    with os.fdopen(os.open(path, flags), "rb") as f:
        actual = os.fstat(f.fileno())
        if not stat.S_ISREG(actual.st_mode) or not os.path.samestat(actual, info):
            raise Problem("A file changed during inspection. Try again.")
        data = f.read(limit + 1)
    if len(data) != info.st_size:
        raise Problem("A file changed during inspection. Try again.")
    return data


def metadata(path):
    return read_file(path, 4 * MIB).decode("utf-8-sig")


def xml(path, name):
    text = metadata(path)
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        raise Problem("XML document types and entities are unsupported.")
    root = ET.fromstring(text)
    if root.tag != name:
        raise Problem("Unexpected Xcode metadata format.")
    return root


def issue(report, code, message):
    value = {"code": code, "message": message}
    if value not in report["issues"]:
        report["issues"].append(value)


def discover(root):
    found = []
    seen = 0

    def visit(folder, depth):
        nonlocal seen
        if depth > 36:
            raise Problem("Scan limit reached. Choose a smaller project folder.")
        for p in folder.iterdir():
            seen += 1
            if seen > MAX_ENTRIES:
                raise Problem("Scan limit reached. Choose a smaller project folder.")
            if p.name in SKIP or p.name.startswith("."):
                continue
            info = p.lstat()
            if unsafe_entry(info):
                continue
            if stat.S_ISDIR(info.st_mode):
                if p.suffix in {".xcworkspace", ".xcodeproj"}:
                    found.append(p)
                else:
                    visit(p, depth + 1)
            elif p.name == "Package.swift" and stat.S_ISREG(info.st_mode):
                found.append(p)
            if len(found) > MAX_PROJECTS:
                raise Problem("Too many projects. Point the checker at a single one.")

    visit(root, 0)
    return sorted(found)


def parse_scheme(path):
    scheme = xml(path, "Scheme")
    name = path.stem
    if not clean(name) or name.startswith("-") or len(name) > 160:
        raise Problem("Invalid scheme name.")
    targets = set()
    for entry in scheme.findall("./TestAction/Testables/TestableReference"):
        if entry.get("skipped", "").upper() == "YES":
            continue
        node = entry.find("./BuildableReference")
        if node is not None:
            target = node.get("BlueprintName", "")
            if clean(target):
                targets.add(target)
    return {
        "name": name,
        "test_targets": sorted(targets),
        "test_plan": scheme.find("./TestAction/TestPlans/TestPlanReference") is not None,
    }


def shared(container, report):
    folder = container / "xcshareddata" / "xcschemes"
    try:
        local(folder)
    except FileNotFoundError:
        return []
    paths = sorted(p for p in folder.iterdir() if p.suffix == ".xcscheme")
    if len(paths) > 128:
        raise Problem("Too many shared schemes. Choose a smaller project.")
    schemes = []
    for path in paths:
        try:
            schemes.append(parse_scheme(path))
        except (ValueError, OSError, ET.ParseError, Problem):
            issue(
                report,
                "scheme_xml",
                "A shared scheme could not be read. Check the .xcscheme file in Xcode.",
            )
    return schemes


def workspace_members(item, document, projects, report):
    """Use already discovered projects only. Never open a path supplied by XML."""
    members = []
    base = item.parent

    def visit(node, group, depth=0):
        if depth > 32:
            raise Problem("Workspace nesting limit reached.")
        for child in node:
            kind, _, name = child.get("location", "group:").partition(":")
            parent = {"group": group, "container": base}.get(kind)
            ref = None
            if parent and not name.startswith(("/", "\\")) and ":" not in name and "\\" not in name:
                ref = Path(os.path.normpath(parent / name))
            if child.tag == "Group":
                visit(child, ref, depth + 1)
            elif child.tag == "FileRef" and name.endswith(".xcodeproj"):
                if ref in projects:
                    if ref not in members:
                        members.append(ref)
                elif name.endswith("Pods.xcodeproj"):
                    report["notes"].add(
                        "CocoaPods detected. Restore dependencies before building the workspace."
                    )
                else:
                    issue(
                        report,
                        "workspace_member",
                        "A workspace project is missing or outside this scan. Check its relative path.",
                    )

    visit(document, base)
    return members


def describe(path, root, report, projects):
    label = path.relative_to(root).as_posix()
    if not clean(label):
        raise Problem("Unsupported project path. Use a shorter, printable name.")
    result = {"path": label, "kind": "", "schemes": [], "test_targets": [], "sdks": []}
    if path.name == "Package.swift":
        result["kind"] = "package"
        source = metadata(path)
        match = re.search(r"(?m)^[ \t]*//[ \t]*swift-tools-version:[ \t]*([0-9.]{1,24})", source)
        result["swift_tools"] = match.group(1) if match else None
        if not match:
            issue(report, "swift_version", "Check the swift-tools-version line in Package.swift.")
        # Declarations can be computed in Swift. Only offer literal target names.
        source = re.sub(r"(?m)^[ \t]*//.*$", "", source)
        calls = re.findall(r'\.testTarget\s*\(\s*name\s*:\s*"([^"\n]+)"', source)
        result["test_targets"] = sorted({v for v in calls if clean(v) and "\\" not in v})
        if not result["test_targets"] and ".testTarget" in source:
            report["notes"].add(
                "Check generated test targets with swift package describe on a trusted checkout."
            )
        if re.search(r"\.package\s*\(", source):
            report["notes"].add("Swift dependencies detected. Remote packages may need internet access.")
        return result
    result["schemes"] = shared(path, report)
    if path.suffix == ".xcworkspace":
        result["kind"] = "workspace"
        doc = xml(path / "contents.xcworkspacedata", "Workspace")
        members = workspace_members(path, doc, projects, report)
        result["members"] = [projects[p]["path"] for p in members]
        workspace_names = {s["name"] for s in result["schemes"]}
        result["schemes"].extend(
            s for m in members for s in projects[m]["schemes"] if s["name"] not in workspace_names
        )
        result["sdks"] = sorted({s for m in members for s in projects[m]["sdks"]})
        result["test_targets"] = sorted({t for m in members for t in projects[m]["test_targets"]})
    else:
        result["kind"] = "project"
        source = metadata(path / "project.pbxproj")
        if not re.search(r"\bisa\s*=\s*PBXProject\s*;", source):
            raise Problem("Cannot identify a PBXProject.")
        sdks = re.findall(r'\bSDKROOT\s*=\s*"?([a-zA-Z0-9.]{1,48})"?\s*;', source)
        result["sdks"] = sorted({sdk for sdk in sdks if clean(sdk)})
        tests = []
        for target in re.findall(r"\bisa\s*=\s*PBXNativeTarget\s*;([^{}]+)", source):
            if re.search(r"com\.apple\.product-type\.bundle\.(?:unit|ui)-test", target):
                name = re.search(r'\bname\s*=\s*(".*?"|[^;\n]+)\s*;', target)
                if name and clean(name.group(1).strip('"')):
                    tests.append(name.group(1).strip('"'))
        result["test_targets"] = sorted(set(tests))
        if "XCRemoteSwiftPackageReference" in source:
            report["notes"].add("Remote Swift packages may need internet access.")
        if "PBXShellScriptBuildPhase" in source:
            report["notes"].add(
                "Xcode build phases can run scripts. Review this project before building."
            )
    return result


def commands_for(item, args, report):
    def command(label, args, tail=""):
        item["commands"].append({"label": label, "command": shlex.join(args) + tail})

    item["commands"] = []
    path = "./" + item["path"]
    if item["kind"] == "package":
        command("Build", ["swift", "build", "--package-path", os.path.dirname(path)])
        if item["test_targets"]:
            command("Test", ["swift", "test", "--package-path", os.path.dirname(path)])
        return
    base = ["xcodebuild", "-" + item["kind"], path]
    command("List", base + ["-list"])
    options = item["schemes"]
    if not options:
        issue(
            report,
            "no_shared_scheme",
            "No shared scheme found. In Xcode, select Product → Scheme → Manage Schemes, check Shared and commit the .xcscheme file.",
        )
        return
    if args.scheme:
        options = [x for x in options if x["name"] == args.scheme]
        if not options:
            issue(
                report, "unknown_scheme", "The requested shared scheme was not found in this container."
            )
            return
    if len(options) > 1:
        issue(
            report,
            "choose_scheme",
            "Multiple schemes found. Select one with --scheme NAME and a specific project or workspace.",
        )
        return
    selected = options[0]
    base += ["-scheme", selected["name"]]
    command("Destinations", base + ["-showdestinations"])
    sdks = {re.sub(r"[0-9.]+$", "", sdk.lower()) for sdk in item["sdks"]}
    platform = args.platform
    if not platform:
        if sdks and sdks <= {"iphoneos", "iphonesimulator"}:
            platform = "ios"
        elif sdks == {"macosx"}:
            platform = "macos"
        else:
            issue(
                report,
                "platform",
                "Check destinations on the Mac, then choose --platform ios or --platform macos if supported.",
            )
            return
    if platform == "ios":
        command("Build", base + ["-destination", "generic/platform=iOS Simulator", "build"])
    else:
        command("Build", base + ["-destination", "platform=macOS", "build"])
    if selected["test_targets"] or selected["test_plan"]:
        if platform == "ios":
            command(
                "Test",
                base + ["-destination"],
                ' "platform=iOS Simulator,id=${DEVICE_ID:?Choose a Simulator ID first}" test',
            )
            report["notes"].add(
                "For tests, set DEVICE_ID to the ID of an available iOS Simulator from -showdestinations."
            )
        else:
            command("Test", base + ["-destination", "platform=macOS", "test"])
    elif item["test_targets"]:
        issue(
            report,
            "tests_missing",
            "A test target exists but this scheme has no enabled tests. Check the scheme’s Test action.",
        )


def inspect(args, report):
    path = local(Path(args.project).absolute()).resolve(strict=True)
    direct = path.name == "Package.swift" or path.suffix in {".xcodeproj", ".xcworkspace"}
    root = path.parent if direct else path
    if not root.is_dir() or not path.exists():
        raise Problem("Choose a project folder, an .xcodeproj, an .xcworkspace or a Package.swift.")
    if direct and args.pack:
        raise Problem("Pass the project folder to --pack so the export boundary is explicit.")
    paths = [path] if direct and path.suffix != ".xcworkspace" else discover(root)
    projects = {}
    required = set()
    containers = {}
    for candidate in sorted(paths, key=lambda p: p.suffix == ".xcworkspace"):
        if direct and path != candidate and candidate.suffix != ".xcodeproj":
            continue
        try:
            info = describe(candidate, root, report, projects)
        except (OSError, ValueError, ET.ParseError, Problem):
            issue(
                report,
                "metadata",
                "Could not read project metadata. Check the Xcode project, workspace or Swift manifest.",
            )
            continue
        if args.pack:
            if info["kind"] == "package":
                required.add(info["path"])
            else:
                data = "project.pbxproj" if info["kind"] == "project" else "contents.xcworkspacedata"
                required.add(info["path"] + "/" + data)
                folder = candidate / "xcshareddata" / "xcschemes"
                if folder.is_dir():
                    required.update(
                        p.relative_to(root).as_posix() for p in local(folder).glob("*.xcscheme")
                    )
        if info["kind"] == "project":
            projects[candidate] = info
        containers[candidate] = info
    covered = {m for c in containers.values() for m in c.get("members", [])}
    for candidate, item in containers.items():
        if direct and path != candidate:
            continue
        if item["path"] in covered:
            continue
        commands_for(item, args, report)
        report["containers"].append(item)
    if not report["containers"]:
        issue(
            report,
            "no_project",
            "No project found. Point to a folder containing Package.swift, an .xcodeproj or an .xcworkspace.",
        )
    return root, required


def git_query(root, *query):
    # Only read Git metadata. No checkout, archive filters, hooks or remote fetch.
    exe = shutil.which("git")
    if not exe or not Path(exe).is_absolute() or Path(exe).resolve().is_relative_to(root):
        raise Problem("Install Git outside the project and add it to PATH for --pack.")
    env = {k: os.environ[k] for k in ("PATH", "SystemRoot", "SYSTEMROOT") if k in os.environ}
    env.update(
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_TERMINAL_PROMPT="0",
        GIT_ALLOW_PROTOCOL="",
        GIT_NO_LAZY_FETCH="1",
        GIT_NO_REPLACE_OBJECTS="1",
        GIT_OPTIONAL_LOCKS="0",
    )
    cmd = [exe, "--no-pager", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=" + os.devnull, *query]
    with tempfile.TemporaryFile() as buf:
        try:
            subprocess.run(
                cmd,
                cwd=root,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=buf,
                stderr=subprocess.DEVNULL,
                timeout=20,
                check=True,
            )
        except (subprocess.SubprocessError, OSError):
            raise Problem(
                "Could not read the Git checkout. Use an existing local commit and a recent Git version."
            ) from None
        buf.seek(0)
        output = buf.read(4 * MIB + 1)
        if len(output) > 4 * MIB:
            raise Problem("The Git listing is too large. Select a smaller project folder.")
        return output


def snapshot(root):
    if git_query(root, "rev-parse", "--is-inside-work-tree").strip() != b"true":
        raise Problem("--pack needs a Git working tree with a local commit.")
    tree = git_query(root, "ls-tree", "-rz", "HEAD", "--", ".")
    index = git_query(root, "ls-files", "-z", "--stage", "--", ".")
    new = git_query(root, "ls-files", "-z", "--others", "--exclude-standard", "--", ".")
    if new:
        raise Problem("Untracked files found. Use a clean checkout and keep the checker outside it.")
    entries = tree.rstrip(b"\0").split(b"\0")
    if not tree or len(entries) > MAX_FILES:
        raise Problem("Select a committed folder containing 1 to 8,000 files.")
    expected = []
    files = []
    for entry in entries:
        meta, name = entry.split(b"\t", 1)
        mode, kind, oid = meta.split()
        if kind != b"blob" or mode not in (b"100644", b"100755"):
            raise Problem("The commit contains a link, submodule or unsupported file type.")
        expected.append(mode + b" " + oid + b" 0\t" + name)
        files.append((name.decode("utf-8"), mode, oid))
    if sorted(expected) != sorted(index.rstrip(b"\0").split(b"\0")):
        raise Problem("Staged changes found. Use an unmodified checkout of the desired commit.")
    return files


def validate_name(name):
    if not clean(name) or "\\" in name or ":" in name:
        raise Problem("A tracked file has an ambiguous or unsafe path.")
    for component in name.split("/"):
        lower = component.lower()
        if (
            not component
            or component in (".", "..")
            or lower == ".git"
            or component.endswith((" ", "."))
            or re.search(r'[<>"|?*]', component)
            or re.fullmatch(r"(?:con|prn|aux|nul|com\d|lpt\d)(?:\..*)?", lower)
        ):
            raise Problem("A tracked file has an ambiguous or nonportable path.")
        if (
            lower in PRIVATE_NAMES
            or lower.startswith(".env")
            or lower.endswith((".env", ".envrc"))
            or Path(lower).suffix in PRIVATE_EXT
            or re.search(
                r"(?:^|[._-])(?:secrets?|credentials?|tokens?|private[_-]?key|api[_-]?key|service[_-]?account)(?:$|[._-])",
                lower,
            )
        ):
            raise Problem(
                "A tracked path suggests private data, local state or a nested archive. Review the commit before sharing."
            )


def package(root, filename, required):
    out = Path(filename).absolute()
    if (
        out.suffix.lower() != ".zip"
        or not clean(out.name)
        or any(c.lower() == ".git" for c in out.parts)
    ):
        raise Problem("Choose a new .zip path outside Git metadata.")
    local(out.parent)
    if os.path.lexists(out):
        raise Problem("The output already exists. Choose a new ZIP name.")
    files = snapshot(root)
    if not required.issubset({name for name, _, _ in files}):
        raise Problem("Git omits required project files. Check ignored manifests or shared schemes.")
    names = {}
    total = 0
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, mode, oid in files:
            validate_name(name)
            # A/foo and a/bar merge into the same directory on a default Mac.
            # A file named A also prevents extracting a/bar there.
            parts = name.split("/")
            parent = ""
            for i, part in enumerate(parts):
                key = parent + unicodedata.normalize("NFC", part.casefold())
                folder = i < len(parts) - 1
                if key in names and (not folder or names[key] != (part, True)):
                    raise Problem("File names collide on a case-insensitive Mac.")
                names[key] = (part, folder)
                parent = key + "/"
            p = local(root / name)
            attr = p.lstat()
            if attr.st_nlink != 1:
                raise Problem("A tracked file is hard-linked. Use a fresh checkout.")
            data = read_file(p, MAX_RAW - total)
            total += len(data)
            digest = hashlib.new("sha256" if len(oid) == 64 else "sha1", usedforsecurity=False)
            digest.update(b"blob " + str(len(data)).encode() + b"\0")
            digest.update(data)
            changed_mode = os.name != "nt" and bool(attr.st_mode & stat.S_IXUSR) != (mode == b"100755")
            if digest.hexdigest().encode() != oid or changed_mode:
                raise Problem(
                    "A tracked file differs from HEAD. Check edits, file modes, filters or line-ending conversions."
                )
            if PRIVATE_DATA.search(data):
                raise Problem(
                    "Possible credentials in a tracked file. Review the commit before sharing."
                )
            if data.startswith(b"version https://git-lfs.github.com/spec/"):
                raise Problem("An unresolved Git LFS pointer cannot be packaged.")
            if p.name == ".gitattributes" and b"export-ignore" in data:
                raise Problem("This project uses export-ignore. Review the intended file list manually.")
            entry = zipfile.ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = int(mode, 8) << 16
            archive.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED)
            if buf.tell() > MAX_ZIP:
                raise Problem(
                    "This ZIP exceeds the browser’s 8 MiB limit. Transfer a reviewed copy by SSH."
                )
    if buf.tell() > MAX_ZIP:
        raise Problem("This ZIP exceeds the browser’s 8 MiB limit. Transfer a reviewed copy by SSH.")
    if files != snapshot(root):
        raise Problem("The checkout changed during packaging. Try again.")
    try:
        fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    except OSError:
        raise Problem("Cannot create the new ZIP. Check the name and destination permissions.") from None
    with os.fdopen(fd, "wb") as writer:
        writer.write(buf.getbuffer())
    return {
        "name": out.name,
        "files": len(files),
        "bytes": buf.tell(),
        "sha256": hashlib.sha256(buf.getbuffer()).hexdigest(),
    }


def xcode_version():
    if sys.platform != "darwin":
        raise Problem("--xcode needs macOS. Omit it for a portable scan.")

    def query(*command):
        return subprocess.check_output(
            command,
            cwd="/",
            env={"PATH": "/usr/bin:/bin"},
            stdin=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
        )

    try:
        developer = query("/usr/bin/xcode-select", "-p").strip()
        if not developer.endswith(b"/Contents/Developer"):
            raise Problem("Full Xcode is not selected. Check Xcode → Settings → Locations.")
        output = query("/usr/bin/xcodebuild", "-version")
    except (OSError, subprocess.SubprocessError):
        raise Problem(
            "Could not read Xcode. Check the active developer directory with xcode-select -p."
        ) from None
    match = re.search(rb"^Xcode ([0-9.]{1,24})\b", output)
    if not match:
        raise Problem("Unrecognized Xcode version output.")
    return match.group(1).decode()


def display(report):
    lines = [
        "Raceway Check  "
        + VERSION
        + "   ·   "
        + ("Review needed" if report["issues"] else "Static scan complete")
    ]
    for item in report["containers"]:
        lines.append("\n" + item["path"])
        if item.get("swift_tools"):
            lines.append("  Swift tools  " + item["swift_tools"])
        if item["sdks"]:
            lines.append("  SDKs         " + ", ".join(item["sdks"]))
        for scheme in item["schemes"]:
            lines.append("  Scheme       " + scheme["name"])
            if scheme["test_targets"]:
                lines.append("  Tests        " + ", ".join(scheme["test_targets"]))
            if scheme["test_plan"]:
                lines.append("  Tests        Shared test plan")
        if item["test_targets"] and not any(s["test_targets"] for s in item["schemes"]):
            lines.append("  Test targets " + ", ".join(item["test_targets"]))
        if item["commands"]:
            runtime = "With Swift" if item["kind"] == "package" else "On a Mac with Xcode"
            lines.append(f"\n  {runtime}, from the scanned folder (trusted projects only)")
            for step in item["commands"]:
                lines.append("  " + step["command"])
    if "xcode" in report:
        lines.append("\nLocal Xcode  " + report["xcode"])
    for note in report["notes"]:
        lines.append("\n" + note)
    for issue_ in report["issues"]:
        lines.append("\nCheck  " + issue_["message"])
    if "archive" in report:
        data = report["archive"]
        lines.extend(
            [
                f"\nCreated {data['name']}  {data['files']} files, {data['bytes']:,} bytes",
                "SHA-256  " + data["sha256"],
                "Review the contents before sharing. No file was uploaded.",
            ]
        )
    if report["containers"]:
        lines.append("\nBuild guide  " + report["links"]["guide"])
        lines.append("Optional Mac rental  " + report["links"]["rental"])
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "project",
        nargs="?",
        default=".",
        help="Project folder or specific project, workspace or Package.swift",
    )
    parser.add_argument("--scheme", help="Select a shared Xcode scheme by name")
    parser.add_argument(
        "--platform",
        choices=("ios", "macos"),
        help="Choose a platform when project settings are ambiguous",
    )
    parser.add_argument(
        "--pack", metavar="NAME.zip", help="Export the inspected, clean Git folder to a new local ZIP"
    )
    parser.add_argument(
        "--xcode", action="store_true", help="Also check the local Xcode version on macOS"
    )
    parser.add_argument("--json", action="store_true", help="Print machine-readable results")
    parser.add_argument("--version", action="version", version="Raceway Check " + VERSION)
    args = parser.parse_args(argv)
    guide = {"darwin": "/ios-simulator", "win32": "/xcode-on-windows"}.get(
        sys.platform, "/xcode-on-linux"
    )
    report = {
        "version": VERSION,
        "containers": [],
        "issues": [],
        "notes": set(),
        "links": {"guide": SITE + guide, "rental": SITE + "/rent-a-mac"},
    }
    try:
        root, required = inspect(args, report)
        if args.xcode:
            report["xcode"] = xcode_version()
        if args.pack and not report["issues"]:
            report["archive"] = package(root, args.pack, required)
    except Problem as error:
        issue(report, "check_failed", str(error))
    except FileNotFoundError:
        issue(
            report,
            "missing",
            "A required file or folder is missing. Check the selected path and checkout.",
        )
    except (OSError, ValueError, subprocess.SubprocessError, RuntimeError, RecursionError):
        issue(
            report,
            "unreadable",
            "Could not inspect a required local file. Check permissions, format and UTF-8 names.",
        )
    if args.pack and "archive" not in report:
        report["notes"].add("No archive exported. Resolve the following issues before trying again.")
    report["notes"] = sorted(report["notes"])
    report["status"] = "review" if report["issues"] else "ok"
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    print(json.dumps(report, indent=2) if args.json else display(report))
    return 1 if report["issues"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
