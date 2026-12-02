# Ekamyth

Release notes, updates, support and feedback for Ekamyth products.

## Agent OS

Agent OS runs alongside Claude Code and Codex on your machine.

- **Model choice:** it moves each call to the right model based on evidence. See what moved with `hero route`.
- **Safety rules:** it checks your agents' actions against safety rules, and shows which of your own rules it enforces. See them with `hero enforce`.
- **A tamper-evident record:** it keeps one of what your agents did. Check it with `hero attest verify`.
- **Cost:** it shows what your agents spent. See it with `hero efficiency`.

This repository is where we publish **release notes** and where you report **bugs**, ask questions and send **feedback**. It doesn't hold product source code.

## Install

```
curl -fsSL https://install.ekamyth.ai/install.sh | sh
```

Then check it with `hero --version`.

**To update,** run the same command again; it upgrades in place.

## What's here

- **Release notes:** [CHANGELOG.md](CHANGELOG.md), and the [Releases](../../releases) page.
- **Report a bug or an install problem:** [open an issue](../../issues/new/choose).
- **Questions and ideas:** [Discussions](../../discussions).
- **Security issue:** please report it privately, as [SECURITY.md](SECURITY.md) describes. Never post one in a public issue.

## Before you post logs

Agent logs can contain tokens, file paths and prompts. Remove anything private before you paste it here.
