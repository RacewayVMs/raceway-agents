# Raceway tools for iOS builds

Find the Xcode command for a project on Linux, Windows or macOS. Then run an iOS build on your own Mac or ask Claude Code or Codex to check whether a cloud Mac is available.

[Try the browser checker](https://racewayresearch.com/raceway-check) · [Set up MCP](https://racewayresearch.com/install) · [Run a sample test](https://racewayresearch.com/ios-simulator)

## See what Xcode will run

From the root of this repository, use Python 3.9 or newer. The checker runs offline without any package installs.

```sh
python3 -I tools/raceway-check/raceway_check.py marketing/fixtures/Orbit
```

The sample uses the shared scheme `Orbit` and the test target `OrbitTests`. There is one deliberate bug. The cart charges 352 cents for two coffees at 350 cents each. Use the [XCTest walkthrough](plugins/raceway/skills/ios-check/references/orbit.md) to reproduce and fix it.

For your own code, replace the last argument with a project directory or a path to a workspace. See [Raceway Check](tools/raceway-check/README.md) for Windows, JSON output and local exports. The checker doesn’t upload code or run a build.

## Add the iOS test skill

For **Claude Code**, run the following commands from the directory containing the cloned repository.

```sh
claude plugin marketplace add ./raceway-agents
claude plugin install raceway@raceway-research
```

Start a new session and type `/raceway:ios-check Check the current Mac price and availability.`

For **Codex**, run these from the same parent directory. Start a new session, open `/skills` and select `raceway:ios-check`.

```sh
codex plugin marketplace add ./raceway-agents
codex plugin add raceway@raceway-research
```

You can also [install the skill by itself](INSTALL.md) without configuring a connection.

## What the tools can do

The plugin uses the [official registry entry](https://registry.modelcontextprotocol.io/v0/servers/com.racewayresearch%2Fmacos/versions/latest) for the anonymous service at `https://console.racewayresearch.com/mcp`. It exposes two read-only tools and accepts no arguments.

| Tool | Result |
| --- | --- |
| `raceway_availability` | Current status and the full day price. |
| `raceway_checkout` | A fresh stock check and, when available, a link for the person renting. |

Both are free. A person decides whether to sign in and pay in the browser. A link creates no hold. A rental costs $20 for 24 consecutive hours on dedicated Apple silicon. You can reconnect until the term ends. The clock continues while disconnected.

The plugin has no access to a guest or your account. For optional guest commands and transfers, use the [separate local connector](https://racewayresearch.com/install#profile). Keep private connection files out of repositories, chat and build logs. Review commands before running them.

## Test the checker

```sh
python3 -B -m unittest discover -s tools/raceway-check
```

[MIT license](LICENSE) · [Privacy](https://racewayresearch.com/privacy)
