#!/usr/bin/env python3
"""Run on a trusted Catecash node; stream a fixed mainnet snapshot as JSONL.

Usage: python3 export_rpc.py --cookie /path/to/.cookie > blocks.jsonl
The cookie is read in memory and never written to output.
"""

import argparse
import base64
import concurrent.futures
import json
import sys
import urllib.request

GENESIS = "050bf7476db81684aeb38337fc931bd8bc4480fde43fb0a14fef172f85c5c323"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cookie", required=True)
    parser.add_argument("--url", default="http://127.0.0.1:34332/")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--through", type=int)
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--anchor", help="Expected hash at the height before --start")
    args = parser.parse_args()
    with open(args.cookie, encoding="utf-8") as file:
        authorization = "Basic " + base64.b64encode(file.read().strip().encode()).decode()

    def rpc(method, params=()):
        data = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
        request = urllib.request.Request(args.url, data, {
            "Content-Type": "application/json", "Authorization": authorization,
        })
        with urllib.request.urlopen(request, timeout=60) as response:
            result = json.load(response)
        if result.get("error"):
            raise RuntimeError(f"{method}: {result['error']}")
        return result["result"]

    info = rpc("getblockchaininfo")
    genesis = rpc("getblockhash", [0])
    if info["chain"] != "catecash-mainnet" or genesis != GENESIS:
        raise RuntimeError("Unexpected network identity")
    tip = min(info["blocks"], args.through) if args.through is not None else info["blocks"]
    if args.start < 0 or args.start > tip + 1:
        raise RuntimeError("Invalid start height")
    if args.start:
        if not args.anchor or rpc("getblockhash", [args.start - 1]) != args.anchor:
            raise RuntimeError("Archive anchor differs from the current chain")
    elif args.anchor:
        raise RuntimeError("Anchor requires --start")
    tip_hash = rpc("getblockhash", [tip])
    print(json.dumps({"type": "manifest", "network": info["chain"], "genesis": genesis,
                      "tip_height": tip, "tip_hash": tip_hash, "start_height": args.start,
                      "anchor_hash": args.anchor}), flush=True)

    def fetch(height):
        block = rpc("getblock", [str(height), 2])
        raw_hex = rpc("getblock", [block["hash"], 0])
        if block["height"] != height:
            raise RuntimeError(f"Height mismatch at {height}")
        return {"type": "block", "height": height, "block": block, "raw_hex": raw_hex}

    previous = args.anchor
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        for item in pool.map(fetch, range(args.start, tip + 1)):
            block = item["block"]
            if previous is not None and block.get("previousblockhash") != previous:
                raise RuntimeError(f"Broken parent link at {item['height']}")
            previous = block["hash"]
            print(json.dumps(item, separators=(",", ":")), flush=True)
            if item["height"] % 1000 == 0:
                print(f"exported {item['height']}/{tip}", file=sys.stderr, flush=True)
    if previous != tip_hash:
        raise RuntimeError("Tip changed during export")


if __name__ == "__main__":
    main()
