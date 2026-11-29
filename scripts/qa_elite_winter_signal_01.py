#!/usr/bin/env python3
"""Read-only winter preview signal screen using existing WS5 measured metrics."""
import json, os, tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import boto3
from botocore.config import Config
import ws5_acoustic_intelligence as ws5

def main():
    rows=json.loads(Path("audits/elite-winter-qa-input-01.json").read_text())
    if not 1<=len(rows)<=90 or len({r["sha256"] for r in rows})!=len(rows):
        raise ValueError("Invalid bounded unique asset set")
    for r in rows:
        match=ws5.KEY_RE.fullmatch(r["r2_key"])
        if not match or match[1].lower()!=r["sha256"]:
            raise ValueError("Key/digest mismatch")
    ws5.MAX_BYTES=32*1024*1024
    s3=boto3.client("s3",region_name="auto",endpoint_url=ws5.ENDPOINT,
      aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
      aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
      config=Config(signature_version="s3v4",s3={"addressing_style":"path"},
      retries={"max_attempts":4,"mode":"standard"},max_pool_connections=8))
    with tempfile.TemporaryDirectory() as td:
        def run(r):
            z=ws5.inspect_one(s3,r,td)
            z["audio_source"]="R2_CC0_MP3_PREVIEW_NOT_MASTER"
            print("WINTER_SIGNAL_RESULT "+json.dumps(z,allow_nan=False),flush=True)
            return z
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(run,rows))
    counts=dict(Counter(z["status"] for z in results))
    report={"scope":"three sampled windows, not listening approval","counts":counts,
      "release_approved":False,"results":results}
    Path("audits/elite-winter-qa-results-01.json").write_text(json.dumps(report,indent=2,allow_nan=False))
    print("WINTER_SIGNAL_SUMMARY "+json.dumps(counts),flush=True)
    if counts.get("SAMPLED_SIGNAL_ANALYZED",0)!=len(rows):
        raise SystemExit(2)
if __name__=="__main__":
    main()
