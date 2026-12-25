# Find a two-coffee bug with one XCTest

Use this exercise only when requested. [Orbit](https://racewayresearch.com/downloads/orbit.zip) is a SwiftUI sample with one intentionally incorrect calculation. No Apple account, signing or network access inside the VM is required. The user reviews the archive and places `orbit.zip` in the guest's `~/Transfers` through Files or an approved upload.

Run the blocks in the guest. Each block starts a new shell. In blocks after the first, replace `orbit.ABC123` with the actual directory name printed in step 1. Use a trusted directory under your guest home. Don't paste arbitrary tool output into shell commands.

## 1. Check Xcode and compile

```sh
(
set -eu
work=$(mktemp -d "$HOME/orbit.XXXXXX")
printf 'Working directory: %s\n' "$work"
cd "$work"
ditto -x -k "$HOME/Transfers/orbit.zip" .
xcodebuild -version
xcodebuild -list -project Orbit.xcodeproj
build=0
xcodebuild -project Orbit.xcodeproj -scheme Orbit -configuration Debug \
  -destination 'generic/platform=iOS Simulator' -derivedDataPath "$work/Derived" build || build=$?
printf 'Working directory: %s\n' "$work"
exit "$build"
)
```

If the build fails, stop at the first compiler diagnostic. If the directory scrolled out of the log, confirm the matching working copy with the user before editing. Never select whichever project was modified last.

## 2. Pick a concrete Simulator

```sh
(
set -eu
cd "$HOME/orbit.ABC123"
xcrun simctl list runtimes available
xcodebuild -project Orbit.xcodeproj -scheme Orbit -showdestinations
)
```

Choose an available iPhone Simulator listed by the scheme. Replace `SIMULATOR-UDID` below with its UUID. A generic build destination can't run tests. If no suitable device exists, consult the [Simulator guide](https://racewayresearch.com/ios-simulator) and ask before creating one.

## 3. Run just the failing test

```sh
(
set -eu
cd "$HOME/orbit.ABC123"
run=$(mktemp -d "$PWD/run.XXXXXX")
result=0
xcodebuild test -project Orbit.xcodeproj -scheme Orbit \
  -destination 'platform=iOS Simulator,id=SIMULATOR-UDID' \
  -derivedDataPath "$PWD/Derived" -parallel-testing-enabled NO \
  -only-testing:OrbitTests/CartTests/testTotal \
  -resultBundlePath "$run/Test.xcresult" || result=$?
printf 'xcodebuild exit: %s\nResult: %s\n' "$result" "$run/Test.xcresult"
if [ -d "$run/Test.xcresult" ]; then
  summary="$HOME/Transfers/${run##*/}.json"
  if (set -C; xcrun xcresulttool get test-results summary --path "$run/Test.xcresult" > "$summary"); then
    cat "$summary"
    printf 'Summary file: %s\n' "${summary##*/}"
  else
    printf 'The summary could not be exported. Inspect the result bundle.\n' >&2
  fi
fi
exit "$result"
)
```

A valid reproduction is one test run with an assertion comparing 352 to 700 cents. Exit 65 alone proves very little. If no test ran, fix the destination or test filter first. Save the failing run's summary filename.

## 4. Explain the change and rerun

Read `Orbit/Cart.swift` in this working copy. Two cups at 350 cents should cost 700 cents. If the code adds quantity to unit price, propose multiplying them. After approval, make this change only in the exercise copy.

```sh
(
set -eu
cd "$HOME/orbit.ABC123"
test ! -e Orbit/Cart.swift.bak
grep -F 'unitPriceCents + quantity' Orbit/Cart.swift
sed -i.bak 's/unitPriceCents + quantity/unitPriceCents * quantity/' Orbit/Cart.swift
grep -F 'unitPriceCents * quantity' Orbit/Cart.swift
)
```

Repeat step 3 with the same device. Require a zero exit, one test run, one pass and no failures before reporting a fix. Keep both summaries. Limit the claim to this one assertion. Download the approved summaries before the VM expires.
