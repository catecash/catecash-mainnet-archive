# Catecash mainnet archive

Static HTML snapshot of the Catecash mainnet blockchain from genesis through
height **21,571** (21,572 blocks and 21,683 transactions). The snapshot tip is
`00292961f411b0e313ba937901322e1bddd9b9ca935be0e435027db92de44a13`.

Open [the archive index](index.html), then choose a block range and block. Every
block page contains a readable transaction summary, complete decoded public
RPC data, and raw block hex. The pages need no JavaScript or server runtime.
Shielded transaction details remain private by design; the public chain only
contains their commitments and proofs.

The exporter verifies the mainnet chain name and genesis, checks the parent
link at every height, and confirms the final hash matches the fixed tip. These
checks do not independently validate every consensus rule. The snapshot is not
a live explorer, and a later reorganization can change the canonical chain.

`manifest.json` records the network identity, tip, and SHA-256 of the original
JSONL export stream. The staging JSONL file and RPC cookie are **not** in this
repository.

## Daily updates

`tools/update_archive.py` appends new blocks and pushes the updated HTML after
checking chain identity, the previous snapshot tip, parent links, and archive
size. It stops if the chain reorganized at or before the previous tip. The local
runner config stays outside this repository; it contains the node hostname and
paths to the workstation SSH key and remote RPC cookie, never the credentials.

## Rebuild a snapshot

Run `tools/export_rpc.py` on a trusted node with a loopback Zebra RPC. Supply
the local cookie file path as `--cookie` and redirect output to a local JSONL
file. Run `tools/render.py INPUT.jsonl OUTPUT_DIRECTORY` to produce the static
site. The exporter reads the cookie in memory only and never writes it to the
archive. Review the output and Git staging area before publishing.

GitHub Pages can serve this repository from the root of the `main` branch.
