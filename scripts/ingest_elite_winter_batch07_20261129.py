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
REPORT = Path("audits/elite-winter-batch07-20261129.json")
# Author/title/license/date were checked on Freesound 2026-11-29.
SOURCES = [
  {
    "slug": "winter-719852",
    "source_url": "https://freesound.org/people/lakewoodsound/sounds/719852/",
    "author": "lakewoodsound",
    "sound_id": 719852,
    "preview_base": "https://cdn.freesound.org/previews/719/719852_2250422",
    "duration": 122.155,
    "category": "snow-forest",
    "region": "see source page",
    "description": "Quiet afternoon in the Appalachian Mountains of West Virginia USA. Wind through trees, a few birds, snow falling on trees.\n\nTemperature about 30F (-1C); wind about 3mph to 5mph (4.8kph to 8kph); light snow falling; about 6\" (15cm) snow on the ground.\n\nRecorded in AB stereo (40cm spacing) with Josephson C617 mics. | Same afternoon/uploader as 719851; not independent environment"
  },
  {
    "slug": "winter-555737",
    "source_url": "https://freesound.org/people/1888software/sounds/555737/",
    "author": "1888software",
    "sound_id": 555737,
    "preview_base": "https://cdn.freesound.org/previews/555/555737_11447152",
    "duration": 38.75,
    "category": "winter-water",
    "region": "see source page",
    "description": "It's winter on Vancouver Island. The heavy and frequent rains engorge the lakes &amp; streams and they flow into the Cowichan River. Engorged by seasonal precipitation this large heritage river churns into a narrow bedrock canyon, turns, and comes out of the turn charging. This is where the recording was made, at river level. \n\nRecorded in January with a Zoom H1 N, audio quality 48,000 Hz. Unedited."
  },
  {
    "slug": "winter-261225",
    "source_url": "https://freesound.org/people/lwdickens/sounds/261225/",
    "author": "lwdickens",
    "sound_id": 261225,
    "preview_base": "https://cdn.freesound.org/previews/261/261225_2663250",
    "duration": 180.853,
    "category": "winter-water",
    "region": "see source page",
    "description": "Recording of the Bow river, in Banff, Alberta, Canada. River is nearly frozen, fast rapids run up agains large blocks of solid ice. Recorded using two microphones, XY, Neumann KMR 81i, sound devices 744 T. "
  },
  {
    "slug": "winter-508110",
    "source_url": "https://freesound.org/people/ahriik/sounds/508110/",
    "author": "ahriik",
    "sound_id": 508110,
    "preview_base": "https://cdn.freesound.org/previews/508/508110_6657854",
    "duration": 27.009,
    "category": "fire-detail",
    "region": "see source page",
    "description": "Fire ambience sound, with some small crackles and pops throughout. Good for campfire or indoor fire sfx/ambience/tone.\n\nRecorded with a Sennheiser MKH-50 into a Zoom F4 recorder."
  },
  {
    "slug": "winter-679753",
    "source_url": "https://freesound.org/people/Sotiris_Laskaris/sounds/679753/",
    "author": "Sotiris_Laskaris",
    "sound_id": 679753,
    "preview_base": "https://cdn.freesound.org/previews/679/679753_1808988",
    "duration": 120.706,
    "category": "wind",
    "region": "see source page",
    "description": "Recorded in a late winter in a spruce forest of Parnitha mountain in Greece. The birds were happy and the wind angry!\nRecorded AB with Omnis"
  },
  {
    "slug": "winter-688899",
    "source_url": "https://freesound.org/people/Partiels/sounds/688899/",
    "author": "Partiels",
    "sound_id": 688899,
    "preview_base": "https://cdn.freesound.org/previews/688/688899_6567280",
    "duration": 84,
    "category": "wind",
    "region": "see source page",
    "description": "Some wind I recorded in the mountain\nRecorded with Zoom H-5, edit and clean with Ableton and RX"
  },
  {
    "slug": "winter-567356",
    "source_url": "https://freesound.org/people/TRP/sounds/567356/",
    "author": "TRP",
    "sound_id": 567356,
    "preview_base": "https://cdn.freesound.org/previews/567/567356_97550",
    "duration": 51.732,
    "category": "window-wind",
    "region": "see source page",
    "description": "Cold winter wind from window, little gusts. EM127s."
  },
  {
    "slug": "winter-117513",
    "source_url": "https://freesound.org/people/klangfabrik/sounds/117513/",
    "author": "klangfabrik",
    "sound_id": 117513,
    "preview_base": "https://cdn.freesound.org/previews/117/117513_181941",
    "duration": 392.074,
    "category": "wind",
    "region": "see source page",
    "description": "Continuation of winter wind 01b.  | Continuation of winter wind series 117504; not independent environment"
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
    result={"schema":"wnc.elite-winter-cc0-batch07.v1",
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
                    provenance_key="asset-library/provenance/elite-winter-batch07-20261129/"+item["slug"]+"-"+sha+".json"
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
