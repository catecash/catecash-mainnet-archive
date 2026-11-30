#!/usr/bin/env python3
"""Convert a validated JSONL RPC snapshot into a self-contained HTML archive."""

import argparse
import hashlib
import html
import json
from pathlib import Path


def esc(value):
    return html.escape(str(value), quote=True)


STYLE = """<style>
body{font:16px/1.5 system-ui,sans-serif;max-width:1100px;margin:2rem auto;padding:0 1rem;color:#18252b;background:#f9faf7}
a{color:#125c67}table{border-collapse:collapse;width:100%}td,th{padding:.4rem;border-bottom:1px solid #ccd6d5;text-align:left;vertical-align:top}
code,pre{font:13px/1.5 ui-monospace,monospace;overflow-wrap:anywhere}pre{white-space:pre-wrap;background:#edf2f1;padding:1rem;max-height:28rem;overflow:auto}
details{margin:1rem 0;padding:.5rem;border:1px solid #ccd6d5;background:white}summary{cursor:pointer;font-weight:600}
nav{display:flex;gap:1rem;flex-wrap:wrap}small{color:#42565b}.scroll{overflow-x:auto}
</style>"""


def page(title, body, root=""):
    return ("<!doctype html><html lang=\"en\"><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            f"<title>{esc(title)}</title>{STYLE}<body><nav><a href=\"{root}index.html\">Archive home</a>"
            f"<a href=\"{root}README.html\">About this archive</a></nav>{body}</body></html>\n")


def block_path(height):
    return f"blocks/{height // 1000:03d}/{height:07d}.html"


def render_block(item, tip):
    b = item["block"]
    height = item["height"]
    rows = []
    for key in ("hash", "previousblockhash", "time", "size", "nTx", "version", "merkleroot", "bits", "difficulty", "nonce", "chainSupply"):
        if key in b:
            rows.append(f"<tr><th>{esc(key)}</th><td><code>{esc(b[key])}</code></td></tr>")
    txs = []
    for index, tx in enumerate(b.get("tx", [])):
        if not isinstance(tx, dict):
            raise ValueError(f"Block {height} lacks decoded transactions")
        txid = tx["txid"]
        outputs = []
        for output in tx.get("vout", []):
            script = output.get("scriptPubKey") or {}
            addresses = script.get("addresses") or ([script["address"]] if "address" in script else [])
            outputs.append(f"<tr><td>{esc(output.get('n', ''))}</td><td>{esc(output.get('value', ''))}</td>"
                           f"<td>{esc(', '.join(addresses))}</td></tr>")
        inputs = ", ".join(v.get("txid", "coinbase") for v in tx.get("vin", []))
        txs.append(f"<section id=\"tx-{esc(txid)}\"><h2>Transaction {index + 1}</h2>"
                   f"<p><code>{esc(txid)}</code></p><p>Inputs: <code>{esc(inputs)}</code></p>"
                   "<div class=\"scroll\"><table><tr><th>Output</th><th>CATE</th><th>Transparent address</th></tr>"
                   + "".join(outputs) + "</table></div>"
                   + "<details><summary>Complete decoded transaction and raw hex</summary><pre>"
                   + esc(json.dumps(tx, indent=2, ensure_ascii=False)) + "</pre></details></section>")
    links = []
    if height > 0:
        links.append(f"<a href=\"../../{block_path(height-1)}\">Previous block</a>")
    if height < tip:
        links.append(f"<a href=\"../../{block_path(height+1)}\">Next block</a>")
    body = f"<h1>Block {height:,}</h1><nav>{' | '.join(links)}</nav><table>{''.join(rows)}</table>"
    body += "".join(txs)
    body += "<details><summary>Complete decoded block JSON</summary><pre>" + esc(json.dumps(b, indent=2)) + "</pre></details>"
    body += "<details><summary>Raw block hex (consensus bytes)</summary><pre>" + esc(item["raw_hex"]) + "</pre></details>"
    return page(f"Block {height} | Catecash mainnet archive", body, "../../")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    with args.input.open(encoding="utf-8") as source:
        manifest = json.loads(next(source))
        if manifest.get("type") != "manifest":
            raise ValueError("Missing manifest")
        tip = manifest["tip_height"]
        previous = None
        count = 0
        batch = []
        ranges = []
        for line in source:
            item = json.loads(line)
            if item["height"] != count:
                raise ValueError(f"Expected height {count}")
            block = item["block"]
            if previous is not None and block.get("previousblockhash") != previous:
                raise ValueError(f"Broken parent link at {count}")
            previous = block["hash"]
            path = output / block_path(count)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(render_block(item, tip), encoding="utf-8")
            batch.append((count, block["hash"], len(block.get("tx", []))))
            if len(batch) == 100 or count == tip:
                start, end = batch[0][0], batch[-1][0]
                name = f"ranges/{start:07d}-{end:07d}.html"
                rows = "".join(f"<tr><td><a href=\"../{block_path(h)}\">{h:,}</a></td><td><code>{esc(hash_)}</code></td><td>{tx_count}</td></tr>"
                               for h, hash_, tx_count in batch)
                (output / "ranges").mkdir(exist_ok=True)
                (output / name).write_text(page(f"Blocks {start}–{end}",
                    f"<h1>Blocks {start:,}–{end:,}</h1><table><tr><th>Height</th><th>Hash</th><th>Transactions</th></tr>{rows}</table>", "../"), encoding="utf-8")
                ranges.append((start, end, name))
                batch.clear()
            count += 1
        if count != tip + 1 or previous != manifest["tip_hash"]:
            raise ValueError("Incomplete or mismatched snapshot tip")
    digest = hashlib.sha256(args.input.read_bytes()).hexdigest()
    manifest["source_jsonl_sha256"] = digest
    manifest["blocks_exported"] = count
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    rows = "".join(f"<li><a href=\"{esc(name)}\">Blocks {start:,}–{end:,}</a></li>" for start, end, name in ranges)
    (output / "index.html").write_text(page("Catecash mainnet blockchain archive",
        f"<h1>Catecash mainnet blockchain archive</h1><p>Genesis through block {tip:,}, inclusive. "
        f"Snapshot tip: <code>{esc(manifest['tip_hash'])}</code>.</p><p>{count:,} block pages. "
        "Each page contains decoded public transaction data and the raw block hex.</p><ul>" + rows + "</ul>"), encoding="utf-8")
    (output / "README.html").write_text(page("About the archive",
        "<h1>About this archive</h1><p>This is a static snapshot of the canonical Catecash mainnet chain "
        f"from genesis through height {tip:,}. It is not a live explorer. A later chain reorganization could change "
        "which blocks are canonical. Each block page includes full JSON-RPC data and consensus raw block hex. "
        "The exporter checked chain identity and parent links; these checks do not independently validate consensus.</p>"
        "<p>The repository includes <code>manifest.json</code> with the network, genesis, snapshot tip, and "
        "SHA-256 of the original export stream. No RPC cookie or wallet material is included.</p>"), encoding="utf-8")
    (output / ".nojekyll").touch()
    print(f"Rendered {count} blocks through {tip}; source SHA-256 {digest}")


if __name__ == "__main__":
    main()
