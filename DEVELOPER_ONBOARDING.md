# Developer onboarding: mainnet archive

This repository publishes a static mainnet snapshot. Read [README](README.md) and [manifest.json](manifest.json) before updating it. The archive has its own Git history and remote; run Git commands here.

## Working with Codex, step by step

Give Codex the current archive tip, intended new tip, source node, and expected manifest and page counts. Have it inspect the repository, update script, config path, and Git status before changing files. Ask for an ordered plan with separate source validation, generation, page review, and publish checks. Execute and inspect each step in order; stop the update if the node identity, parent link, or tip differs from the plan. The update command pushes `main`, so review its inputs and generated diff before running it. Report the old and new tips, hashes, pages checked, and pushed commit.

Use a prompt such as: “Extend this archive from [old tip] to [new tip] using [config path]. Inspect the repo and script, execute and verify each step, then report the manifest and page checks. Preserve unrelated files.”

## Prepare an update

Use a trusted workstation with SSH access to a Catecash Zebra node. Keep the update config, SSH key, RPC cookie, and staging files outside the repository. Check `git status --short`, the branch, remote, and available GitHub Pages space. Review the current tip and recorded hashes in `manifest.json`.

The documented command, `tools/update_archive.py --config /path/outside/repository/run-config.json`, validates the network identity and block links, updates the archive, and pushes `main`. Review its inputs and automatic push behavior before running it. A reorganization at or before the archived tip requires manual review.

## Naming conventions

Use `snake_case` for Python exporter functions and variables, `PascalCase` for classes, and stable paths for generated range and block pages. Preserve existing HTML and manifest field names. A snapshot update should be deterministic from the chosen node tip.

## Verify and review

Inspect the updated `manifest.json`, generated page counts, tip hash, and increment hashes. Open the index, a range page, and representative block and transaction pages in a browser. Check links and raw hex. Review the complete staged diff for credentials and unexpected generated files. Record the source node, old and new tip, and verification results in the change review.

For a Catecash GitHub push, follow the workspace [push and secret rules](../../AGENTS.md): confirm the remote, branch, and staged changes, verify the pushed commit, and post the required PR or commit update. Treat the static archive as a historical snapshot; the README describes its validation limits.
