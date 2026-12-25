# Raceway for Claude Code and Codex

Check the price of a Mac, then walk through an iOS build and one failing XCTest. This folder is a local marketplace with one plugin and one skill. Neither client gets access to your Mac VM from this install.

## Try it

Extract `raceway-agents.zip` into a folder you plan to keep. Review the files, including the hidden directories. From the directory **containing** `raceway-agents`, choose your client.

**Claude Code**

```sh
claude plugin marketplace add ./raceway-agents
claude plugin install raceway@raceway-research
```

Start a new session and type `/raceway:ios-check Check current availability and price.`

**Codex CLI**

```sh
codex plugin marketplace add ./raceway-agents
codex plugin add raceway@raceway-research
```

If your version doesn't have `plugin add`, open `/plugins`, choose **Raceway Research**, then install **Raceway**. Start a fresh session, select **raceway:ios-check** under `/skills` and ask for the current price.

## What it connects to

Both manifests point at the same public endpoint, `https://console.racewayresearch.com/mcp`. The two read-only tools take no inputs. They can check inventory or return a checkout link for you to review. You decide whether to sign in and pay. The plugin contains no executable, hooks or stored account data.

For an existing rental, read the [worked example](plugins/raceway/skills/ios-check/references/orbit.md). You can follow it in the browser terminal or enable the [separate local tools](https://racewayresearch.com/install). Keep your private profile outside this plugin and outside your project. Leave command and transfer approvals on in your client.

## Instructions only

For a standalone install, copy `plugins/raceway/skills/ios-check` into one of the directories below or extract `ios-check.zip` there. Skip this if you installed the plugin. The skill alone adds no MCP server.

| Client | Personal skills folder | Project skills folder |
| --- | --- | --- |
| Claude Code | `~/.claude/skills` | `.claude/skills` |
| Codex | `~/.agents/skills` | `.agents/skills` |

[Setup](https://racewayresearch.com/install) · [Privacy](https://racewayresearch.com/privacy)
