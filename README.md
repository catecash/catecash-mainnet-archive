# Catecash mainnet archive

Static HTML snapshot of Catecash mainnet from genesis through height **31,853**
(31,854 blocks and 31,995 transactions). Snapshot tip:
`00020e5a7ed9547aa16d745626afd75a03a69eddfe74e2cfb3c9dfab7cf040f7`.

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
