# Raceway

Check a Mac's current price and availability. Use the [ios-check skill](skills/ios-check/SKILL.md) to compile a project, isolate a failing XCTest and check the fix. [Try a worked example](skills/ios-check/references/orbit.md) with a small SwiftUI app.

This plugin adds a public, read-only connection to `https://console.racewayresearch.com/mcp`. Both tools take zero arguments.

| Tool | Result |
| --- | --- |
| `raceway_availability` | Current status, currency, price in cents and term in hours |
| `raceway_checkout` | A new stock check and, if available, a browser link for the renter |

You review and pay in the browser. No reservation is made by either tool. This plugin can't see your account, execute code, upload files or access a VM. To work on an existing guest, use the browser terminal or opt in to [local guest tools](https://racewayresearch.com/install). Never put a connection profile, key or payment details in chat.

## Use this folder

- **Claude Code** can load the extracted plugin for one session with `claude --plugin-dir /absolute/path/to/raceway`. Invoke `/raceway:ios-check`.
- **Codex** can load the plugin from a local marketplace. For the catalog and install instructions, use `raceway-agents.zip` from the [setup page](https://racewayresearch.com/install). Select **raceway:ios-check** from `/skills`.
- For a personal skill without any tools, copy only `skills/ios-check` to your client's skills directory.

[Privacy](https://racewayresearch.com/privacy)
