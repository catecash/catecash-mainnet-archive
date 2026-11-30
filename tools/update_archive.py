#!/usr/bin/env python3
"""Append new canonical blocks to the local static archive and push main.

This runs on the archive workstation. Node credentials stay on the node; only
public block data crosses SSH. The JSON config lives outside the Git checkout.
"""

import argparse
import fcntl
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

from render import block_path, esc, page, render_block


ROOT = Path(__file__).resolve().parents[1]
GENESIS = "050bf7476db81684aeb38337fc931bd8bc4480fde43fb0a14fef172f85c5c323"
RANGE_ROW = re.compile(r'<tr><td><a href="[^"]+">([\d,]+)</a></td><td><code>([0-9a-f]+)</code></td><td>(\d+)</td></tr>')


def command(*args, capture=True):
    result = subprocess.run(args, cwd=ROOT, text=True, capture_output=capture, check=True)
    return result.stdout.strip() if capture else ""


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def range_path(start, end):
    return ROOT / f"ranges/{start:07d}-{end:07d}.html"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True, type=Path)
    args = parser.parse_args()
    config_path = args.config.resolve()
    if ROOT in config_path.parents:
        raise RuntimeError("Config must stay outside the Git checkout")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    with (config_path.parent / "update.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        update(config)


def update(config):
    if command("git", "status", "--porcelain"):
        raise RuntimeError("Archive checkout has uncommitted changes")
    if command("git", "branch", "--show-current") != "main":
        raise RuntimeError("Archive must be on main")
    if command("git", "remote", "get-url", "origin") != "git@github.com:catecash/catecash-mainnet-archive.git":
        raise RuntimeError("Unexpected Git remote")
    command("git", "fetch", "origin", "main")
    if command("git", "rev-parse", "HEAD") != command("git", "rev-parse", "origin/main"):
        raise RuntimeError("Local and remote main differ; inspect before publishing")
    manifest_path = ROOT / "manifest.json"
    previous = json.loads(manifest_path.read_text(encoding="utf-8"))
    if previous["network"] != "catecash-mainnet" or previous["genesis"] != GENESIS:
        raise RuntimeError("Unexpected archive network identity")
    old_tip = previous["tip_height"]
    start = old_tip + 1
    ssh = ["ssh", "-i", str(Path(config["ssh_key"]).expanduser()), "-o", "BatchMode=yes",
           "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=15", config["ssh_host"],
           "python3", "-", "--cookie", config["remote_cookie"], "--start", str(start),
           "--anchor", previous["tip_hash"], "--workers", "8"]
    script = (ROOT / "tools/export_rpc.py").read_bytes()
    result = subprocess.run(ssh, input=script, capture_output=True, timeout=1800)
    if result.returncode:
        raise RuntimeError("Node export failed: " + result.stderr.decode(errors="replace")[-1000:])
    lines = result.stdout.splitlines()
    if not lines:
        raise RuntimeError("Node returned no export data")
    new = json.loads(lines[0])
    if new["network"] != "catecash-mainnet" or new["genesis"] != GENESIS or new["start_height"] != start:
        raise RuntimeError("Unexpected export identity or start height")
    if new["anchor_hash"] != previous["tip_hash"]:
        raise RuntimeError("Export anchor mismatch")
    tip = new["tip_height"]
    if tip == old_tip:
        print(f"No new blocks after {old_tip}; archive unchanged")
        return
    if len(lines) != tip - old_tip + 1:
        raise RuntimeError("Incomplete incremental export")
    entries = []
    parent = previous["tip_hash"]
    tx_count = 0
    for height, line in enumerate(lines[1:], start):
        item = json.loads(line)
        block = item["block"]
        if item["height"] != height or block["height"] != height or block["previousblockhash"] != parent:
            raise RuntimeError(f"Broken chain at height {height}")
        if not re.fullmatch(r"[0-9a-f]+", item["raw_hex"]) or len(item["raw_hex"]) != 2 * block["size"]:
            raise RuntimeError(f"Raw block size mismatch at height {height}")
        parent = block["hash"]
        tx_count += len(block["tx"])
        entries.append(item)
    if parent != new["tip_hash"]:
        raise RuntimeError("Snapshot tip mismatch")

    # All validation above finishes before any published page is changed.
    old_page = ROOT / block_path(old_tip)
    old_text = old_page.read_text(encoding="utf-8")
    pattern = re.compile(rf'(<h1>Block {old_tip:,}</h1><nav>)(.*?)(</nav>)')
    next_link = f'<a href="../../{block_path(start)}">Next block</a>'
    updated, count = pattern.subn(lambda m: m[1] + m[2] + (" | " if m[2] else "") + next_link + m[3], old_text)
    if count != 1:
        raise RuntimeError("Could not update previous tip navigation")
    write(old_page, updated)
    for item in entries:
        write(ROOT / block_path(item["height"]), render_block(item, tip))

    new_rows = {item["height"]: (item["block"]["hash"], len(item["block"]["tx"])) for item in entries}
    for base in range((start // 100) * 100, tip + 1, 100):
        old_end = min(old_tip, base + 99)
        old_file = range_path(base, old_end)
        rows = {}
        if base <= old_tip:
            rows = {int(h.replace(",", "")): (hash_, int(n)) for h, hash_, n in RANGE_ROW.findall(old_file.read_text(encoding="utf-8"))}
        rows.update({h: values for h, values in new_rows.items() if base <= h < base + 100})
        end = min(base + 99, tip)
        if set(rows) != set(range(base, end + 1)):
            raise RuntimeError(f"Missing range rows {base}-{end}")
        html_rows = "".join(f'<tr><td><a href="../{block_path(h)}">{h:,}</a></td><td><code>{esc(rows[h][0])}</code></td><td>{rows[h][1]}</td></tr>' for h in range(base, end + 1))
        write(range_path(base, end), page(f"Blocks {base}–{end}",
              f"<h1>Blocks {base:,}–{end:,}</h1><table><tr><th>Height</th><th>Hash</th><th>Transactions</th></tr>{html_rows}</table>", "../"))
        if old_file.exists() and old_file != range_path(base, end):
            old_file.unlink()

    ranges = [(base, min(base + 99, tip)) for base in range(0, tip + 1, 100)]
    links = "".join(f'<li><a href="ranges/{base:07d}-{end:07d}.html">Blocks {base:,}–{end:,}</a></li>' for base, end in ranges)
    write(ROOT / "index.html", page("Catecash mainnet blockchain archive",
          f"<h1>Catecash mainnet blockchain archive</h1><p>Genesis through block {tip:,}, inclusive. "
          f"Snapshot tip: <code>{esc(new['tip_hash'])}</code>.</p><p>{tip + 1:,} block pages. "
          "Each page contains decoded public transaction data and the raw block hex.</p><ul>" + links + "</ul>"))
    write(ROOT / "README.html", page("About the archive",
          "<h1>About this archive</h1><p>This is a static snapshot of the canonical Catecash mainnet chain "
          f"from genesis through height {tip:,}. It is not a live explorer. A later chain reorganization could change "
          "which blocks are canonical. Each block page includes full JSON-RPC data and consensus raw block hex. "
          "The exporter checked chain identity and parent links; these checks do not independently validate consensus.</p>"
          "<p>The repository includes <code>manifest.json</code> with the network, genesis, snapshot tip, and "
          "SHA-256 of the original export stream. No RPC cookie or wallet material is included.</p>"))
    digest = hashlib.sha256(result.stdout).hexdigest()
    previous["tip_height"] = tip
    previous["tip_hash"] = new["tip_hash"]
    previous["blocks_exported"] = tip + 1
    previous["transactions_exported"] += tx_count
    previous.setdefault("increments", []).append({"start_height": start, "tip_height": tip,
        "tip_hash": new["tip_hash"], "jsonl_sha256": digest})
    write(manifest_path, json.dumps(previous, indent=2) + "\n")
    write(ROOT / "README.md", f"""# Catecash mainnet archive

Static HTML snapshot of Catecash mainnet from genesis through height **{tip:,}**
({tip + 1:,} blocks and {previous['transactions_exported']:,} transactions). Snapshot tip:
`{new['tip_hash']}`.

Open [the archive index](index.html), then choose a block range and block. Each
page contains a readable transaction summary, decoded public RPC data, and raw
block hex. The site needs no JavaScript or server runtime. Shielded transaction
details remain private by design; the public chain contains commitments and proofs.

The exporter checks mainnet identity, the previous archive tip, every new parent
link, and the new snapshot tip. These checks do not independently validate all
consensus rules. A reorganization at or before the archived tip stops the update
for manual review. This is a snapshot, not a live explorer.

`manifest.json` records the genesis, current tip, original export SHA-256, and
SHA-256 for each increment. RPC cookies and staging files are never committed.

## Updating

Run `tools/update_archive.py --config /path/outside/repository/run-config.json`
on a trusted workstation with SSH access to a mainnet Zebra node. The config
specifies `ssh_host`, `ssh_key`, and `remote_cookie` (a path on the node). The
script reads the cookie only on that node, validates new public blocks, updates
the static HTML, and pushes `main`. It stops before GitHub Pages reaches 900 MB.
""")

    size = sum(p.stat().st_size for p in ROOT.rglob("*") if p.is_file() and ".git" not in p.parts)
    if size > 900_000_000:
        raise RuntimeError(f"Site is {size} bytes, above the 900 MB publishing guard")
    command("git", "add", "-A")
    names = command("git", "diff", "--cached", "--name-only").splitlines()
    if any(re.search(r"(^|/)(\.env|\.cookie|[^/]*\.jsonl|[^/]*\.pem|[^/]*\.key)$", name) for name in names):
        raise RuntimeError("Sensitive-looking file staged; inspect before publishing")
    command("git", "diff", "--cached", "--check")
    command("git", "commit", "-qm", f"Archive mainnet through block {tip}")
    head = command("git", "rev-parse", "HEAD")
    command("git", "push", "origin", "main")
    remote = command("git", "ls-remote", "origin", "refs/heads/main").split()[0]
    if remote != head:
        raise RuntimeError("Push completed but remote main does not match local commit")
    print(f"Published blocks {start}-{tip}, {tx_count} transactions, commit {head}; site {size} bytes")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Archive update failed: {exc}", file=sys.stderr)
        sys.exit(1)
