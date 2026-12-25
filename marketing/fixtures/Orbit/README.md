# Orbit

Orbit Coffee is a small SwiftUI app with one deliberately failing XCTest. Two cups at 350 cents should cost 700 cents. The cart currently reports 352 cents.

The shared Orbit scheme builds an iPhone Simulator app. The hostless test target compiles the same `Orbit/Cart.swift` as the app. There are no external packages, account credentials, signing certificates or network requests. The sample works as an offline exercise.

## Start on the Mac

Extract the ZIP and run the following commands from the folder that contains `Orbit.xcodeproj`. Use one terminal so the device ID survives between commands. The iOS 26.5 runtime and iPhone 16 device type below are examples. Substitute compatible identifiers from the two listings if needed.

```sh
xcodebuild -list -project Orbit.xcodeproj
xcrun simctl list runtimes available
xcrun simctl list devicetypes | grep '^iPhone '
device=$(xcrun simctl create 'Raceway test' \
  com.apple.CoreSimulator.SimDeviceType.iPhone-16 \
  com.apple.CoreSimulator.SimRuntime.iOS-26-5)
xcrun simctl bootstatus "$device" -b
```

## Run one test

```sh
run=$(mktemp -d "$HOME/tests.XXXXXX")
xcodebuild test -project Orbit.xcodeproj -scheme Orbit \
  -destination "platform=iOS Simulator,id=$device" \
  -parallel-testing-enabled NO \
  -only-testing:OrbitTests/CartTests/testTotal \
  -resultBundlePath "$run/Run.xcresult"
```

The first run should exit with a test failure. Look for `CartTests.testTotal` and the mismatch between 352 and 700. An SDK, boot or compilation error is a separate problem. Check the summary before editing so you can compare both runs.

```sh
xcrun xcresulttool get test-results summary --path "$run/Run.xcresult"
```

## Fix the calculation

Run this once in a working copy of Orbit. It keeps the original source in `Orbit/Cart.swift.bak`.

```sh
sed -i.bak 's/unitPriceCents + quantity/unitPriceCents * quantity/' Orbit/Cart.swift
```

Repeat the test block, including the line that creates a new output directory. Expect one passing test. To repeat the exercise from scratch, extract the original ZIP into a fresh directory.

## Finish

Copy any results you need out of the VM. The following commands discard the app data on the one simulated device created above.

```sh
xcrun simctl shutdown "$device" && \
  xcrun simctl delete "$device"
```

## Validation

The cart and XCTest ran with Swift 6.2.1 on Linux. The original test failed with 352 versus 700 and passed after the one-line fix. The project and shared scheme were checked with Xcodeproj and a second project parser. On a separate Mac, Xcode 26.3 (17C529) with the iOS Simulator 26.2 SDK built Orbit.app for arm64 and x86_64. A new iPhone 16 simulator booted on the iOS 26.3 runtime. We stopped at the memory check before running XCTest in Simulator. The Raceway image uses Xcode 26.6 and the iOS 26.5 runtime. We haven’t run this sample on that image.

[Build from Linux](https://racewayresearch.com/xcode-on-linux) · [Run the Simulator test](https://racewayresearch.com/ios-simulator)
