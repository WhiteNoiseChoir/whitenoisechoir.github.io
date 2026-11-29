#!/usr/bin/env python3
"""Append-only CC0 audition intake for additional screened winter sound candidates.

Sources are user-directed, individually vetted Freesound public pages. This
imports MP3 previews, NOT original WAV masters or release-approved audio.
No existing object, catalog, player, Studio or production data is modified.
"""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import urllib.request
import urllib.parse

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from mutagen.mp3 import MP3
import imageio_ffmpeg

ACCOUNT_ID = "7483501ad8365fe26b0448b96b54fb9f"
BUCKET = "whitenoisechoir-media"
REPORT = Path("audits/elite-winter-batch05-20261129.json")
# Author/title/license/date were checked on Freesound 2026-11-29.
SOURCES = [
  {
    "slug": "winter-781681",
    "source_url": "https://freesound.org/people/kvgarlic/sounds/781681/",
    "author": "kvgarlic",
    "sound_id": 781681,
    "preview_base": "https://cdn.freesound.org/previews/781/781681_1050391",
    "duration": 141.235,
    "category": "winter-wind",
    "region": "see source page",
    "description": "A quiet, peaceful moment in the Midwestern forest brought to you by a Beech tree whose brown, dead leaves are still clinging on. This was recorded on December 18, 2024 when the woods were very quiet enabling me to get this good recording of the clusters of dead leaves rattling in the wind.\n\nI'm pretty happy with how this turned out. Just enjoy slowing down for several minutes with your headphones on to transport yourself to the quiet, winter woods where everything has slowed way down, getting a "
  },
  {
    "slug": "winter-846045",
    "source_url": "https://freesound.org/people/Dakenber/sounds/846045/",
    "author": "Dakenber",
    "sound_id": 846045,
    "preview_base": "https://cdn.freesound.org/previews/846/846045_18492521",
    "duration": 14.377,
    "category": "tree-detail",
    "region": "see source page",
    "description": "A very good sound of a frosty evening with wind and rustling branches."
  },
  {
    "slug": "winter-117504",
    "source_url": "https://freesound.org/people/klangfabrik/sounds/117504/",
    "author": "klangfabrik",
    "sound_id": 117504,
    "preview_base": "https://cdn.freesound.org/previews/117/117504_181941",
    "duration": 439.312,
    "category": "winter-wind",
    "region": "see source page",
    "description": "Part 1 of 3. Cold wind with slight whistle. Strength varies.\nField recording. Mic placed near partially open window. Tail overlaps with part 2."
  },
  {
    "slug": "winter-575245",
    "source_url": "https://freesound.org/people/TRP/sounds/575245/",
    "author": "TRP",
    "sound_id": 575245,
    "preview_base": "https://cdn.freesound.org/previews/575/575245_97550",
    "duration": 209.959,
    "category": "winter-wind",
    "region": "see source page",
    "description": "Cold winter wind blowing, gust, conifer trees (2008). Zoom H2 internal mics."
  },
  {
    "slug": "winter-40699",
    "source_url": "https://freesound.org/people/Spandau/sounds/40699/",
    "author": "Spandau",
    "sound_id": 40699,
    "preview_base": "https://cdn.freesound.org/previews/40/40699_25133",
    "duration": 236.203,
    "category": "fire",
    "region": "see source page",
    "description": "A campfire recorded with two stereo omni's spaced a foot apart in beautiful Vermont. Recordings are uncompressed 24bit, 48khz, straight out of the deck ready for you to process."
  },
  {
    "slug": "winter-569538",
    "source_url": "https://freesound.org/people/bmacphail/sounds/569538/",
    "author": "bmacphail",
    "sound_id": 569538,
    "preview_base": "https://cdn.freesound.org/previews/569/569538_12816528",
    "duration": 34.273,
    "category": "tent-fabric-foley",
    "region": "see source page",
    "description": "Light, synthetic shell-like fabric flapping in medium-light wind. Originally intended for a camping tent.\n\nThis sound is licensed under Creative Commons 0, meaning you can use it in any work, for free, forever! However, I request that if you do use it in your project, you leave a comment below sharing what you used it for. You can use the sound regardless, but I would love to see what people use it for. Thanks, and happy mixing!"
  },
  {
    "slug": "winter-767107",
    "source_url": "https://freesound.org/people/aerror/sounds/767107/",
    "author": "aerror",
    "sound_id": 767107,
    "preview_base": "https://cdn.freesound.org/previews/767/767107_2472895",
    "duration": 243.072,
    "category": "fire",
    "region": "see source page",
    "description": "Recorded with CAT S42 phone internal microphone. No post processing."
  }
]

def get_bytes(url: str, limit: int) -> tuple[bytes,str]:
    req=urllib.request.Request(url,headers={
      "User-Agent":"WhiteNoiseChoir/1.0 (+https://whitenoisechoir.com/; scoped licensed-source preservation)",
      "Accept":"audio/mpeg,text/html;q=0.8,*/*;q=0.5"})
    with urllib.request.urlopen(req,timeout=35) as r:
        final=urllib.parse.urlparse(r.geturl())
        if final.scheme!="https" or final.hostname not in ("freesound.org","cdn.freesound.org"):
            raise ValueError("UNEXPECTED_REDIRECT_HOST")
        content_type=(r.headers.get("Content-Type") or "").lower()
        blob=r.read(limit+1)
    if len(blob)>limit or len(blob)<1000:
        raise ValueError("INVALID_SOURCE_LENGTH")
    return blob,content_type

def verify_page(item: dict) -> None:
    raw,ctype=get_bytes(item["source_url"],700000)
    if "html" not in ctype and b"<html" not in raw[:4000].lower():
        raise ValueError("SOURCE_PAGE_NOT_HTML")
    page=raw.decode("utf8",errors="replace")
    # Fail closed if page author, sound identity or CC0 rights cannot be verified.
    required=(item["author"],"Creative Commons 0",str(item["sound_id"]))
    if not all(s.lower() in page.lower() for s in required):
        raise ValueError("SOURCE_AUTHOR_ID_OR_CC0_NOT_VERIFIED")
    if "Attribution NonCommercial" in page or "Attribution-NonCommercial" in page:
        raise ValueError("AMBIGUOUS_LICENSE_BLOCK")
    if item["preview_base"] not in page:
        raise ValueError("PUBLISHED_PREVIEW_ID_NOT_VERIFIED")

def download_preview(item: dict) -> tuple[bytes,str,str]:
    # Published OG preview provides base/ID. Try higher-quality preview first.
    # Do not infer that it is the freely downloadable 320kbps original.
    errors=[]
    for quality in ("hq","lq"):
        uri=item["preview_base"]+"-"+quality+".mp3"
        try:
            raw,ctype=get_bytes(uri,30*1024*1024)
            if "html" in ctype or raw[:1]==b"<":
                raise ValueError("AUDIO_RESPONSE_IS_HTML")
            return raw,uri,quality
        except Exception as ex:
            errors.append(quality+":"+str(ex)[:140])
    raise ValueError("ALL_PREVIEWS_UNAVAILABLE: "+";".join(errors))

def audio_probe(raw: bytes, target: Path, expected: float) -> dict:
    target.write_bytes(raw)
    # GitHub hosted images may not include ffprobe. Parse MP3 headers using
    # mutagen and decode the ENTIRE file with a bundled ffmpeg executable.
    try:
        info = MP3(str(target)).info
        duration = float(info.length)
        samplerate = int(info.sample_rate or 0)
        channels = int(info.channels or 0)
    except Exception as ex:
        raise ValueError("MP3_HEADER_PROBE_FAILED: "+str(ex)[:180])
    if duration < 8 or abs(duration-expected) > 5:
        raise ValueError("AUDIO_DURATION_MISMATCH "+str(duration))
    ffmpeg = shutil.which("ffmpeg") or imageio_ffmpeg.get_ffmpeg_exe()
    check = subprocess.run([ffmpeg,"-v","error","-nostdin","-i",str(target),
        "-f","null","-"],capture_output=True,text=True,timeout=95)
    if check.returncode:
        raise ValueError("FULL_AUDIO_DECODE_FAILED "+check.stderr[-190:])
    return {"duration":round(duration,3),"codec":"mp3",
      "sample_rate_hz":samplerate,"channels":channels}

def put_append_only(s3, key: str, raw: bytes, content_type: str, metadata=None) -> str:
    try:
        head=s3.head_object(Bucket=BUCKET,Key=key)
    except ClientError as ex:
        if str(ex.response.get("Error",{}).get("Code")) in ("404","NoSuchKey","NotFound"):
            head=None
        else:
            raise
    if head is not None:
        if int(head["ContentLength"]) != len(raw):
            raise ValueError("HASH_KEY_CONFLICT_WRONG_OBJECT_SIZE")
        return "already_exists"
    s3.put_object(Bucket=BUCKET,Key=key,Body=raw,
      ContentType=content_type,Metadata=metadata or {},CacheControl="public,max-age=31536000,immutable")
    return "uploaded"

def main() -> None:
    REPORT.parent.mkdir(parents=True,exist_ok=True)
    result={"schema":"wnc.elite-winter-cc0-batch05.v1",
       "date":"2026-11-29","quality":"public_preview_not_original_not_release_approved",
       "assets":[],"errors":[]}
    try:
        if not all(os.getenv(k) for k in ("R2_ACCESS_KEY_ID","R2_SECRET_ACCESS_KEY")):
            raise ValueError("R2_GITHUB_SECRETS_NOT_CONFIGURED")
        s3=boto3.client("s3",endpoint_url="https://"+ACCOUNT_ID+".r2.cloudflarestorage.com",
          region_name="auto",aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
          aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
          config=Config(signature_version="s3v4",s3={"addressing_style":"path"},
            connect_timeout=15,read_timeout=65,retries={"mode":"standard","max_attempts":4},
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required"))
        with tempfile.TemporaryDirectory() as temp:
            def process(item):
                try:
                    verify_page(item)
                    raw,preview_url,quality=download_preview(item)
                    measured=audio_probe(raw,Path(temp)/(item["slug"]+".mp3"),item["duration"])
                    sha=hashlib.sha256(raw).hexdigest()
                    key="asset-library/raw/sha256/"+sha[:2]+"/"+sha+".mp3"
                    state=put_append_only(s3,key,raw,"audio/mpeg",
                       {"sha256":sha,"license":"CC0-1.0","source":"freesound",
                        "quality":"preview","sound_id":str(item["sound_id"])})
                    # Strict readback: no successful status until R2 bytes match the source.
                    res=s3.get_object(Bucket=BUCKET,Key=key)
                    back=res["Body"].read()
                    res["Body"].close()
                    if hashlib.sha256(back).hexdigest()!=sha:
                        raise ValueError("R2_READBACK_SHA256_MISMATCH")
                    row={k:v for k,v in item.items() if k not in ("preview_base","duration")}
                    row.update({"assetRef":"r2-"+sha,"r2_key":key,"sha256":sha,
                      "bytes":len(raw),"r2_bucket":BUCKET,
                      "source_audio_url":preview_url,
                      "source_license":"CC0-1.0","quality_tier":quality+"_preview_mp3",
                      "provenance":"FOLEY_AS_DESCRIBED_BY_UPLOADER" if item["category"]=="tent-fabric-foley" else "SOURCE_DESCRIPTION_BY_UPLOADER_UNVERIFIED",
                      "status":"STORED_R2_SHA_FULL_DECODE_VERIFIED_LISTENING_PENDING",
                      "studio_registered":False,"release_approved":False,
                      "r2_action":state,**measured})
                    provenance_key="asset-library/provenance/elite-winter-batch05-20261129/"+item["slug"]+"-"+sha+".json"
                    prov=json.dumps({k:v for k,v in row.items() if k != "r2_action"},ensure_ascii=False,indent=2,sort_keys=True).encode("utf8")
                    put_append_only(s3,provenance_key,prov,"application/json")
                    print("ELITE_WINTER_IMPORTED "+json.dumps(row,ensure_ascii=False),flush=True)
                    return ("assets", row)
                except Exception as ex:
                    error={"slug":item["slug"],"error":str(ex)[:400]}
                    print("ELITE_WINTER_IMPORT_ERROR "+json.dumps(error),flush=True)
                    return ("errors", error)
            with ThreadPoolExecutor(max_workers=4) as pool:
                for kind, value in pool.map(process, SOURCES):
                    result[kind].append(value)
    except Exception as ex:
        result["errors"].append({"slug":"global","error":str(ex)[:350]})
    REPORT.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print("ELITE_WINTER_SUMMARY "+json.dumps({
        "saved":len(result["assets"]),"errors":len(result["errors"]),
        "studio_registered":0,"release_approved":False}),flush=True)
    if result["errors"]:
        raise SystemExit(2)

if __name__=="__main__":
    main()
