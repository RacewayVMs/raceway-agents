# Raceway Check

Find the workspace, shared scheme and test command for an Apple project before you open Xcode. One Python file runs on Linux, Windows and macOS. The scan works offline and never evaluates a Swift manifest or runs a build.

## Try it

Save [raceway_check.py](raceway_check.py) outside your project. Use Python 3.9 or later. There are no packages to install. The `-I` flag keeps local modules out of Python's import path.

```sh
python3 -I raceway_check.py ./MyApp
```

On Windows, run `py -3 -I .\raceway_check.py ".\My App"` in PowerShell.

For a small example, [download Orbit](https://racewayresearch.com/downloads/orbit.zip) and extract it into a folder named `Orbit`. Run `python3 -I raceway_check.py ./Orbit` from the folder containing the script. Look for these lines.

```text
Orbit.xcodeproj
  SDKs         iphonesimulator
  Scheme       Orbit
  Tests        OrbitTests
```

The checker prints commands to copy. For example, on a Mac with full Xcode, open a shell in the folder containing `Orbit.xcodeproj` and run the following.

```sh
xcodebuild -project ./Orbit.xcodeproj -scheme Orbit -destination 'generic/platform=iOS Simulator' build
xcodebuild -project ./Orbit.xcodeproj -scheme Orbit -showdestinations
```

For tests, choose an available iOS Simulator from that list, set `DEVICE_ID` to its ID in the same shell, then paste the test command. Orbit has one deliberately failing assertion. Two items at 350 cents should cost 700 cents, but the example returns 352. The [Simulator walkthrough](https://racewayresearch.com/ios-simulator) shows how to run the test and fix it.

## Pick a target

```sh
python3 -I raceway_check.py "./My App/App.xcworkspace" --scheme "App Debug" --platform ios
python3 -I raceway_check.py ./Library/Package.swift --json
python3 -I raceway_check.py ./MyApp --xcode
```

- Pass a folder, an `.xcworkspace`, an `.xcodeproj` or a `Package.swift`. A workspace takes precedence over its member projects. If there are several schemes, select one by name. If Xcode settings are ambiguous, check the destinations before choosing `--platform ios` or `--platform macos`.
- Run the printed shell commands from the scanned folder, or the parent folder when selecting a single manifest or Xcode container. Only build projects you trust. Builds can execute scripts or fetch dependencies.
- On macOS, `--xcode` checks the selected Xcode version with the system tools `xcode-select -p` and `xcodebuild -version`. It leaves the developer directory unchanged.
- With `--json`, read `status`, `issues[].code`, `containers[].schemes`, `containers[].test_targets` and `containers[].commands`. Treat paths and command strings as untrusted input. Exit codes are `0` for a completed scan, `1` for issues to review and `2` for invalid arguments.

This is a static check. It recognizes common Xcode settings, shared scheme test entries, test plan references and literal Swift test targets. Generated settings, computed Swift declarations and the tests inside a plan need checking with the actual toolchain. Discovery skips hidden directories, local schemes, symlinks, build outputs and common dependency folders. A clean report doesn't guarantee a successful build.

## Optional local ZIP

For a trusted local Git checkout, choose the smallest folder that contains everything the build needs. Use a recent Git and keep both the script and output outside that folder.

```sh
python3 -I raceway_check.py ./MyApp --pack source.zip
python3 -I -m zipfile -l source.zip
```

The ZIP contains **all tracked files under the selected folder** as they appear in the current commit, including tracked hidden files. It omits Git history and ignored, untracked files. The checker compares the index and checked-out bytes to the commit. Staged edits, local modifications, non-ignored untracked files, line-ending conversions and ignored project metadata can prevent export. Use a clean copy rather than discarding edits.

The export rejects links, submodules, conflicting names, unresolved Git LFS pointers, common key and signing files, and several credential patterns. These checks can miss sensitive data. Review files before sharing them. The ZIP is unencrypted. A successful export prints its SHA-256 digest and never overwrites an existing file.

Limits are 8,000 files, 64 MiB of source and 8 MiB compressed. Nothing is uploaded. You can use any Mac with Xcode, or [rent a Mac from Raceway](https://racewayresearch.com/rent-a-mac) and choose the ZIP in the browser terminal's Files panel. See the guides for [Linux](https://racewayresearch.com/xcode-on-linux) and [Windows](https://racewayresearch.com/xcode-on-windows).

## Development

Run `python3 -B -m unittest discover -s . -p 'test_*.py'` from this directory. Git is needed for the archive tests. The Orbit integration test runs when the repository fixture is present.

The [MIT license](LICENSE) applies to the checker, its documentation and tests in this directory only.
