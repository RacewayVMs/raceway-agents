# Raceway tools for iOS builds

Find the `xcodebuild` command for an iOS project on Linux, Windows or macOS. Then use Claude Code or Codex to reproduce a failing XCTest on a Mac and check the fix.

[Try the browser checker](https://raceway.sh/raceway-check) · [Set up MCP](https://raceway.sh/install) · [Run a sample test](https://raceway.sh/ios-simulator)

## Add the iOS test skill

Choose one install method. The skill gives your agent a testing workflow. The plugin includes the same skill and adds read-only tools for checking Mac availability and pricing.

### Instructions only

```sh
npx skills add RacewayVMs/raceway-agents --skill ios-check
```

Choose your agent and where to install the skill. This does not configure MCP. In a new session, try this prompt with the [Orbit sample](marketing/fixtures/Orbit).

> Use ios-check to reproduce the failing cart test in Orbit. Show me the failing assertion, then rerun the same test after the fix.

### Claude Code plugin

```sh
claude plugin marketplace add RacewayVMs/raceway-agents
claude plugin install raceway@raceway-research
```

Start a new session and type `/raceway:ios-check Check the current Mac price and availability.`

### Codex plugin

Clone this repository and run these commands from the folder containing `raceway-agents`.

```sh
codex plugin marketplace add ./raceway-agents
codex plugin add raceway@raceway-research
```

Start a new session, open `/skills` and select `raceway:ios-check`. See [manual installation](INSTALL.md) for local setup and ZIP downloads.

## See what Xcode will run

From the root of this repository, use Python 3.9 or newer. The checker runs offline without any package installs.

```sh
python3 -I tools/raceway-check/raceway_check.py marketing/fixtures/Orbit
```

The sample uses the shared scheme `Orbit` and the test target `OrbitTests`. There is one deliberate bug. The cart charges 352 cents for two coffees at 350 cents each. Use the [XCTest walkthrough](plugins/raceway/skills/ios-check/references/orbit.md) to reproduce and fix it.

For your own code, replace the last argument with a project directory or a path to a workspace. See [Raceway Check](tools/raceway-check/README.md) for Windows, JSON output and local exports. The checker doesn’t upload code or run a build.

## What the tools can do

The plugin uses the [official registry entry](https://registry.modelcontextprotocol.io/v0/servers/com.racewayresearch%2Fmacos/versions/latest) for the anonymous service at `https://console.racewayresearch.com/mcp`. Both tools are read-only and take no arguments.

| Tool | Result |
| --- | --- |
| `raceway_availability` | Current status and the full day price. |
| `raceway_checkout` | A fresh stock check and, when available, a link for the person renting. |

Both are free. A person decides whether to sign in and pay in the browser. A link creates no hold. A rental costs $20 for 24 consecutive hours on dedicated Apple silicon. You can reconnect until the term ends. The clock continues while disconnected.

The plugin has no access to a guest or your account. For optional guest commands and transfers, use the [separate local connector](https://raceway.sh/install#profile). Keep private connection files out of repositories, chat and build logs. Review commands before running them.

## Test the checker

```sh
python3 -B -m unittest discover -s tools/raceway-check
```

[MIT license](LICENSE) · [Privacy](https://raceway.sh/privacy)
