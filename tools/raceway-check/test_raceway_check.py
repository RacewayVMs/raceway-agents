# SPDX-License-Identifier: MIT
"""Offline tests. All writes are confined to temporary folders."""

import contextlib
import hashlib
import io
import json
import os
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import raceway_check as rc

HERE = Path(__file__).resolve().parent
TOOL = HERE / "raceway_check.py"
ORBIT = HERE.parent.parent / "marketing" / "fixtures" / "Orbit"
PBX = """
{
    objects = {
        0 = {isa = PBXProject;};
        1 = {isa = PBXNativeTarget;
             name = "Demo Tests";
             productType = "com.apple.product-type.bundle.unit-test";};
        2 = {isa = XCBuildConfiguration; buildSettings = {
             SDKROOT = iphoneos;
        };};
    };
}
"""
SCHEME = """<?xml version="1.0"?>
<Scheme>
<TestAction>
<Testables>
<TestableReference skipped="NO"><BuildableReference BlueprintName="Demo Tests"/></TestableReference>
<TestableReference skipped="YES"><BuildableReference BlueprintName="Disabled"/></TestableReference>
</Testables>
</TestAction>
</Scheme>
"""
SWIFT = """// swift-tools-version: 5.9
// .testTarget(name: "Disabled")
import PackageDescription
let package = Package(
    name: "Sample",
    targets: [.target(name: "Sample"),
              .testTarget(name: "SampleTests", dependencies: ["Sample"])]
)
"""


def write(folder, name, text):
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def project(folder, name="Demo", scheme="Demo"):
    bundle = folder / (name + ".xcodeproj")
    write(bundle, "project.pbxproj", PBX)
    if scheme is not None:
        write(bundle, "xcshareddata/xcschemes/" + scheme + ".xcscheme", SCHEME)
    return bundle


class Sandbox(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=HERE, prefix="check-test-")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base / "My Project"
        self.root.mkdir()
        self.out = self.base / "source.zip"

    def run_cli(self, *args, success=True, path=None):
        data = io.StringIO()
        with contextlib.redirect_stdout(data):
            status = rc.main([str(path or self.root), "--json", *map(str, args)])
        report = json.loads(data.getvalue())
        self.assertEqual(status, 0 if success else 1, report)
        self.assertEqual(report["status"], "ok" if success else "review")
        self.assertNotIn(str(self.base), data.getvalue())
        return report

    def codes(self, *args, path=None):
        return {i["code"] for i in self.run_cli(*args, path=path, success=False)["issues"]}


class Discovery(Sandbox):
    @unittest.skipUnless(ORBIT.exists(), "Repository Orbit integration fixture")
    def test_downloaded_script_on_orbit(self):
        # Run the single file in isolation without the rest of the source tree.
        t = shutil.copy(TOOL, self.base)
        root = self.base / "Orbit"
        shutil.copytree(ORBIT, root)
        call = [sys.executable, "-I", "-B", t, "Orbit"]
        a = subprocess.check_output(call, cwd=self.base, text=True)
        self.assertIn("OrbitTests", a)
        self.assertIn("https://racewayresearch.com/rent-a-mac", a)
        raw = subprocess.check_output([*call, "--json"], cwd=self.base)
        item = json.loads(raw)["containers"][0]
        self.assertEqual(item["path"], "Orbit.xcodeproj")
        self.assertEqual(item["test_targets"], ["OrbitTests"])
        self.assertEqual(item["schemes"][0]["name"], "Orbit")
        self.assertEqual(item["schemes"][0]["test_targets"], ["OrbitTests"])
        self.assertIn("generic/platform=iOS Simulator", item["commands"][2]["command"])
        self.assertIn("DEVICE_ID:?", item["commands"][3]["command"])
        self.assertEqual(len([p for p in root.rglob("*") if p.is_file()]), 6)

    def test_swift_package_does_not_evaluate_manifest(self):
        f = write(self.root, "Package.swift", SWIFT + '\nprint("not safe to run")')
        with patch("subprocess.run", side_effect=AssertionError("subprocess in default scan")):
            r = self.run_cli(path=f)
        item = r["containers"][0]
        self.assertEqual(item["kind"], "package")
        self.assertEqual(item["swift_tools"], "5.9")
        self.assertEqual(item["test_targets"], ["SampleTests"])
        self.assertEqual(item["commands"][1]["command"], "swift test --package-path .")
        self.assertNotIn("not safe to run", json.dumps(r))

    def test_default_scan_ignores_caches_and_private_schemes(self):
        project(self.root / "DerivedData")
        project(self.root / ".build")
        project(self.root / "node_modules")
        p = project(self.root, scheme=None)
        write(p, "xcuserdata/Demo.xcuserdatad/xcschemes/User.xcscheme", SCHEME)
        write(p, "project.xcworkspace/contents.xcworkspacedata", "<Workspace/>")
        report = self.run_cli(success=False)
        self.assertEqual(report["issues"][0]["code"], "no_shared_scheme")
        self.assertEqual(len(report["containers"]), 1)
        self.assertEqual([x["label"] for x in report["containers"][0]["commands"]], ["List"])

    def test_prefers_workspace_and_handles_nested_groups(self):
        project(self.root / "Libraries", name="My App")
        w = self.root / "Demo.xcworkspace"
        write(
            w,
            "contents.xcworkspacedata",
            """
        <Workspace><Group location="group:Libraries">
           <FileRef location="group:My App.xcodeproj"/>
           <FileRef location="container:Pods/Pods.xcodeproj"/>
        </Group></Workspace>""",
        )
        for path in (self.root, w):
            data = self.run_cli(path=path)
            self.assertEqual(len(data["containers"]), 1)
            item = data["containers"][0]
            self.assertEqual(item["members"], ["Libraries/My App.xcodeproj"])
            self.assertEqual(item["schemes"][0]["test_targets"], ["Demo Tests"])
            self.assertEqual(item["kind"], "workspace")
            self.assertIn("-workspace ./Demo.xcworkspace", item["commands"][0]["command"])
            self.assertIn("CocoaPods", " ".join(data["notes"]))

    def test_external_workspace_member_not_followed(self):
        project(self.base, name="Outside", scheme="DoNotRead")
        w = self.root / "Demo.xcworkspace"
        write(
            w,
            "contents.xcworkspacedata",
            '<Workspace><FileRef location="group:../Outside.xcodeproj"/></Workspace>',
        )
        report = self.run_cli(success=False)
        self.assertEqual(report["issues"][0]["code"], "workspace_member")
        self.assertNotIn("DoNotRead", json.dumps(report))

    def test_shell_literals_and_mac_destinations(self):
        name = "Dev's Demo $(touch Nope)"
        scheme = "A 'quoted' scheme & $var"
        p = project(self.root, name=name, scheme=scheme)
        write(p, "project.pbxproj", PBX.replace("iphoneos", "macosx"))
        item = self.run_cli()["containers"][0]
        command = item["commands"][-1]["command"]
        self.assertEqual(
            shlex.split(command),
            [
                "xcodebuild",
                "-project",
                "./" + p.name,
                "-scheme",
                scheme,
                "-destination",
                "platform=macOS",
                "test",
            ],
        )
        self.assertFalse((self.root / "Nope").exists())
        self.assertFalse((self.base / "Nope").exists())

    def test_selected_scheme_and_test_plan(self):
        p = project(self.root)
        write(
            p,
            "xcshareddata/xcschemes/Extra.xcscheme",
            "<Scheme><TestAction><TestPlans><TestPlanReference reference='container:Test.xctestplan'/></TestPlans></TestAction></Scheme>",
        )
        self.assertIn("choose_scheme", self.codes())
        self.assertIn("unknown_scheme", self.codes("--scheme", "Nowhere"))
        report = self.run_cli("--scheme", "Extra")
        self.assertIn("-scheme Extra", report["containers"][0]["commands"][-1]["command"])

    def test_test_target_without_enabled_tests(self):
        p = project(self.root)
        write(p, "xcshareddata/xcschemes/Demo.xcscheme", SCHEME.replace('skipped="NO"', 'skipped="YES"'))
        self.assertIn("tests_missing", self.codes())

    def test_ambiguous_platform_suggests_listing_only(self):
        p = project(self.root)
        write(p, "project.pbxproj", PBX.replace("iphoneos", "$(inherited)"))
        report = self.run_cli(success=False)
        self.assertEqual(
            [c["label"] for c in report["containers"][0]["commands"]], ["List", "Destinations"]
        )
        self.assertIn("platform", self.codes())
        out = self.run_cli("--platform", "ios")
        self.assertIn("iOS Simulator", out["containers"][0]["commands"][-1]["command"])

    def test_invalid_or_untrusted_xml_is_not_printed(self):
        p = project(self.root)
        for value in (
            "<Scheme><private-text>",
            '<!DOCTYPE x [<!ENTITY value "private-text">]><Scheme>&value;</Scheme>',
            "<Scheme><TestAction>\x00</TestAction></Scheme>",
        ):
            write(p, "xcshareddata/xcschemes/Demo.xcscheme", value)
            report = self.run_cli(success=False)
            self.assertIn("scheme_xml", [i["code"] for i in report["issues"]])
            self.assertNotIn("private-text", json.dumps(report))

    def test_invalid_inputs(self):
        self.assertIn("no_project", self.codes())
        self.assertIn("missing", self.codes(path=self.root / "missing"))
        p = project(self.root)
        write(p, "project.pbxproj", "No plist here")
        self.assertIn("metadata", self.codes())

    def test_xcode_version_uses_only_fixed_apple_commands(self):
        project(self.root)
        with (
            patch.object(rc.sys, "platform", "darwin"),
            patch.object(
                rc.subprocess,
                "check_output",
                side_effect=[
                    b"/Applications/Xcode.app/Contents/Developer\n",
                    b"Xcode 26.6\nBuild version 17F113\n",
                ],
            ) as run,
        ):
            self.assertEqual(self.run_cli("--xcode")["xcode"], "26.6")
            self.assertEqual(
                [list(c.args[0]) for c in run.call_args_list],
                [["/usr/bin/xcode-select", "-p"], ["/usr/bin/xcodebuild", "-version"]],
            )
            self.assertTrue(all(c.kwargs["cwd"] == "/" for c in run.call_args_list))
        with patch.object(rc.sys, "platform", "linux"):
            self.assertIn("check_failed", self.codes("--xcode"))
        with (
            patch.object(rc.sys, "platform", "darwin"),
            patch.object(
                rc.subprocess, "check_output", return_value=b"/Library/Developer/CommandLineTools\n"
            ),
        ):
            self.assertIn("check_failed", self.codes("--xcode"))

    def test_hard_limits(self):
        project(self.root)
        with patch.object(rc, "MAX_ENTRIES", 0):
            self.assertIn("check_failed", self.codes())

    @unittest.skipIf(os.name == "nt", "Unix symbolic links")
    def test_directory_symlink_is_skipped(self):
        target = self.base / "private"
        project(target)
        link = self.root / "link"
        link.symlink_to(target, target_is_directory=True)
        self.assertIn("no_project", self.codes())
        self.assertIn("check_failed", self.codes(path=link))

    def test_malformed_archive_names(self):
        for name in (
            "a/../x",
            "../x",
            "/file",
            "//host/file",
            "a/config.zip",
            ".git/head",
            "C:/root",
            r"x\..\secret",
            "name\n",
            "s\u202e",
            "aux.txt",
            ".env",
            ".aws/config",
            "prod/credentials.json",
            "Secrets.xcconfig",
            "GoogleService-Info.plist",
            "certs/key.p8",
            "App.mobileprovision",
            ".netrc",
        ):
            with self.subTest(name=name), self.assertRaises(rc.Problem):
                rc.validate_name(name)


@unittest.skipUnless(shutil.which("git"), "Git needed for export")
class Packaging(Sandbox):
    def git(self, *args):
        return subprocess.check_output(
            [
                "git",
                "-c",
                "user.name=Raceway Check Test",
                "-c",
                "user.email=tests@example.invalid",
                "-c",
                "core.autocrlf=false",
                "-c",
                "commit.gpgsign=false",
                "-c",
                "core.hooksPath=" + os.devnull,
                *args,
            ],
            cwd=self.root,
            stderr=subprocess.STDOUT,
            text=True,
        )

    def commit(self):
        self.git("add", "-A", ".")
        self.git("commit", "-qm", "fixture")

    def setUp(self):
        super().setUp()
        self.git("init", "-q")
        self.manifest = write(self.root, "Package.swift", SWIFT)
        self.commit()

    def export(self, *args, must_fail=False, path=None):
        report = self.run_cli("--pack", self.out, *args, path=path, success=not must_fail)
        if must_fail:
            self.assertNotIn("archive", report)
            self.assertFalse(self.out.exists())
        return report

    def test_clean_reproducible_snapshot(self):
        write(self.root, ".gitignore", ".cache/\n")
        project(self.root, name="App With Spaces")
        script = write(self.root, "Scripts/foo.sh", "echo demo\n")
        script.chmod(0o755)
        self.commit()
        write(self.root, ".cache/ignored.txt", "not in commit")
        a = self.export()
        with zipfile.ZipFile(self.out) as z:
            self.assertEqual(z.testzip(), None)
            self.assertEqual(len(z.namelist()), 5)
            self.assertEqual(z.read("Package.swift"), self.manifest.read_bytes())
            self.assertNotIn(".cache/ignored.txt", z.namelist())
            self.assertNotIn(".git", z.namelist())
            self.assertIn("App With Spaces.xcodeproj/project.pbxproj", z.namelist())
            if os.name != "nt":
                self.assertEqual((z.getinfo("Scripts/foo.sh").external_attr >> 16) & 0o777, 0o755)
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(self.out.stat().st_mode), 0o600)
        self.assertEqual(a["archive"]["sha256"], hashlib.sha256(self.out.read_bytes()).hexdigest())
        self.out.unlink()
        self.assertEqual(a["archive"], self.export()["archive"])

    def test_monorepo_only_exports_selected_subfolder(self):
        nested = self.root / "Components" / "Demo"
        project(nested)
        self.commit()
        write(self.root, "private.txt", "out of scope")
        self.export(path=nested)
        with zipfile.ZipFile(self.out) as z:
            self.assertEqual(
                sorted(z.namelist()),
                [
                    "Demo.xcodeproj/project.pbxproj",
                    "Demo.xcodeproj/xcshareddata/xcschemes/Demo.xcscheme",
                ],
            )

    def test_modified_staged_untracked_or_missing_files(self):
        self.manifest.write_text(SWIFT + "// local change\n", encoding="utf-8")
        self.export(must_fail=True)
        self.git("add", "Package.swift")
        self.export(must_fail=True)
        self.commit()
        untracked = write(self.root, "Local.swift", "// note")
        self.export(must_fail=True)
        untracked.unlink()
        self.manifest.unlink()
        self.export(must_fail=True)

    def test_ignored_scheme_is_not_silently_omitted(self):
        project(self.root)
        write(self.root, ".gitignore", "*.xcscheme\n")
        self.commit()
        self.export(must_fail=True)

    def test_staged_change_with_file_reverted_only_in_worktree(self):
        self.manifest.write_text(SWIFT + "// index\n", encoding="utf-8")
        self.git("add", "Package.swift")
        self.manifest.write_text(SWIFT, encoding="utf-8")
        self.export(must_fail=True)

    def test_unsafe_files_are_never_included_or_printed(self):
        sample = "deliberately_private_placeholder"
        for path, body in [
            (".env.production", sample),
            ("AuthKey_CE8B123XYZ.p8", sample),
            ("safe.md", "-----BEGIN RSA " + "PRIVATE KEY-----\n" + sample),
            ("Info.json", '{"client_secret":"' + sample + '"}'),
            ("copy.txt", "https://someone:" + sample + "@example.invalid"),
            ("pointer.txt", "version https://git-lfs.github.com/spec/v1\n"),
            (".gitattributes", "Demo export-ignore\n"),
        ]:
            with self.subTest(file=path):
                f = write(self.root, path, body)
                self.commit()
                report = self.export(must_fail=True)
                self.assertNotIn(sample, json.dumps(report))
                f.unlink()

    def test_case_collision_on_mac(self):
        if (self.root / "package.swift").exists():
            self.skipTest("case insensitive file system")
        write(self.root, "package.swift", SWIFT)
        self.commit()
        self.export(must_fail=True)

    def test_directory_collision_on_mac(self):
        if (self.root / "package.swift").exists():
            self.skipTest("case insensitive file system")
        write(self.root, "package.swift/file.txt", "nested")
        self.commit()
        self.export(must_fail=True)

    def test_duplicate_directory_spelling_on_mac(self):
        if (self.root / "package.swift").exists():
            self.skipTest("case insensitive file system")
        write(self.root, "Assets/en.txt", "English")
        write(self.root, "assets/fr.txt", "French")
        self.commit()
        self.export(must_fail=True)

    def test_submodule_rejected(self):
        oid = self.git("rev-parse", "HEAD").strip()
        self.git("update-index", "--add", "--cacheinfo", "160000," + oid + ",Vendor")
        self.git("commit", "-qm", "gitlink fixture")
        self.export(must_fail=True)

    @unittest.skipIf(os.name == "nt", "Unix symbolic links")
    def test_links_and_filesystem_junctions(self):
        outside = write(self.base, "outside", "not for export")
        (self.root / "alias").symlink_to(outside)
        self.commit()
        self.export(must_fail=True)
        (self.root / "alias").unlink()
        self.commit()
        os.link(outside, self.root / "hardlinked")
        self.commit()
        self.export(must_fail=True)

    def test_non_clobber_and_direct_file_boundary(self):
        self.out.write_bytes(b"Keep")
        self.run_cli("--pack", self.out, success=False)
        self.assertEqual(self.out.read_bytes(), b"Keep")
        self.out.unlink()
        self.export(path=self.manifest, must_fail=True)
        self.run_cli("--pack", self.base / "no-extension", success=False)

    def test_size_limits(self):
        with patch.object(rc, "MAX_ZIP", 18):
            self.export(must_fail=True)
        with patch.object(rc, "MAX_RAW", 8):
            self.export(must_fail=True)
        with patch.object(rc, "MAX_FILES", 0):
            self.export(must_fail=True)

    def test_no_implicit_checkout_filters_or_hooks(self):
        tag = self.base / "unexpected-hook"
        command = "echo surprise > " + shlex.quote(str(tag))
        write(self.root, ".gitattributes", "*.swift filter=custom\n")
        self.commit()
        self.git("config", "filter.custom.clean", command)
        self.git("config", "core.fsmonitor", command)
        self.manifest.touch()
        with patch.dict(
            os.environ, {"GIT_DIR": str(self.base / "nonexistent"), "GIT_CONFIG_COUNT": "100"}
        ):
            self.export()
        self.assertFalse(tag.exists())


if __name__ == "__main__":
    unittest.main()
