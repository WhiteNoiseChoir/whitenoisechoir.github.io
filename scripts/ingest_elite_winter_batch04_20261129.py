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
REPORT = Path("audits/elite-winter-batch04-20261129.json")
# Author/title/license/date were checked on Freesound 2026-11-29.
SOURCES = [
  {
    "slug": "winter-681366",
    "source_url": "https://freesound.org/people/SKrafft/sounds/681366/",
    "author": "SKrafft",
    "sound_id": 681366,
    "preview_base": "https://cdn.freesound.org/previews/681/681366_5752443",
    "duration": 83.621,
    "category": "fire",
    "region": "see source page",
    "description": "Sound of a campfire in a very quiet setting late at night.\n\n24 Bit / 48 kHz, Sony PCM-D100\nlight compression"
  },
  {
    "slug": "winter-637523",
    "source_url": "https://freesound.org/people/kyles/sounds/637523/",
    "author": "kyles",
    "sound_id": 637523,
    "preview_base": "https://cdn.freesound.org/previews/637/637523_612689",
    "duration": 34.879,
    "category": "fire",
    "region": "see source page",
    "description": "fire small campfire crackling short\n\nrecorded with Sony PCM-D50, Tascam DAP1 DAT with AT835 stereo mic, or Zoom H2"
  },
  {
    "slug": "winter-473815",
    "source_url": "https://freesound.org/people/guyburns/sounds/473815/",
    "author": "guyburns",
    "sound_id": 473815,
    "preview_base": "https://cdn.freesound.org/previews/473/473815_5454234",
    "duration": 208.737,
    "category": "wind",
    "region": "see source page",
    "description": "Wind during a snow storm at Dove Lake carpark, Cradle Mountain, Tasmania, wind speed 30-50 kph. Recorded 29 May 2019, 4:58 PM, just on dark, on a Marantz PMD661, using a Rode NT4 inside a Rode Blimp, pointing away from the wind from the back of a station wagon."
  },
  {
    "slug": "winter-818918",
    "source_url": "https://freesound.org/people/mentos987/sounds/818918/",
    "author": "mentos987",
    "sound_id": 818918,
    "preview_base": "https://cdn.freesound.org/previews/818/818918_15684938",
    "duration": 57.256,
    "category": "ice-detail",
    "region": "see source page",
    "description": "A field-recording taken standing next to a frozen lake. There is no snow on the lake and the sun is warm, so what you are hearing is the ice slowly cracking all over the lake and reverberating through the water/ice. There is also wind present and I am not good enough to remove it in a good way, so I leave this sound entirely as was recorded."
  },
  {
    "slug": "winter-798280",
    "source_url": "https://freesound.org/people/Walking.With.Microphones/sounds/798280/",
    "author": "Walking.With.Microphones",
    "sound_id": 798280,
    "preview_base": "https://cdn.freesound.org/previews/798/798280_4835746",
    "duration": 189.441,
    "category": "tree-detail",
    "region": "see source page",
    "description": "Funny creaking of pines in a pine forest in the wind\n\n\nMicrophones\n2x RODE NT5 (X/Y), 1 RODE NTG3B\nRecorder - ZOOM F6\n192000 Hz\n32 Bit float"
  },
  {
    "slug": "winter-145774",
    "source_url": "https://freesound.org/people/moxobna/sounds/145774/",
    "author": "moxobna",
    "sound_id": 145774,
    "preview_base": "https://cdn.freesound.org/previews/145/145774_43834",
    "duration": 182.776,
    "category": "fire",
    "region": "see source page",
    "description": "Stereo recording of the fireplace merrily burning some wood."
  },
  {
    "slug": "winter-484337",
    "source_url": "https://freesound.org/people/BonnyOrbit/sounds/484337/",
    "author": "BonnyOrbit",
    "sound_id": 484337,
    "preview_base": "https://cdn.freesound.org/previews/484/484337_5902878",
    "duration": 124.167,
    "category": "fire",
    "region": "see source page",
    "description": "Wav-file recorded with the Zoom H6 with stereo microphone.\nA fireplace in an old building. Several logs are on fire and you hear the flames and the crackling of the burning wood.\n\nBONNY ORBIT Sound Library"
  },
  {
    "slug": "winter-701085",
    "source_url": "https://freesound.org/people/AndisIkaria/sounds/701085/",
    "author": "AndisIkaria",
    "sound_id": 701085,
    "preview_base": "https://cdn.freesound.org/previews/701/701085_15152321",
    "duration": 641.394,
    "category": "wind",
    "region": "see source page",
    "description": "Wind blows/howls (from soft to strong) in pine trees. Recorded with sennheiser mic on a Panasonic FZ300 in Gialiskari, Island Ikaria, Greece."
  },
  {
    "slug": "winter-715696",
    "source_url": "https://freesound.org/people/TRP/sounds/715696/",
    "author": "TRP",
    "sound_id": 715696,
    "preview_base": "https://cdn.freesound.org/previews/715/715696_97550",
    "duration": 216.028,
    "category": "wind",
    "region": "see source page",
    "description": "Light wind in pine trees. Sony M10."
  },
  {
    "slug": "winter-846914",
    "source_url": "https://freesound.org/people/onursamli/sounds/846914/",
    "author": "onursamli",
    "sound_id": 846914,
    "preview_base": "https://cdn.freesound.org/previews/846/846914_5343877",
    "duration": 42.5,
    "category": "winter-water",
    "region": "see source page",
    "description": "A small stream flows into a lake."
  },
  {
    "slug": "winter-721225",
    "source_url": "https://freesound.org/people/River_flowers/sounds/721225/",
    "author": "River_flowers",
    "sound_id": 721225,
    "preview_base": "https://cdn.freesound.org/previews/721/721225_15615043",
    "duration": 14.164,
    "category": "winter-water",
    "region": "see source page",
    "description": "This is the sound of water in a rushing stream in NY.Thanks for using my sounds."
  },
  {
    "slug": "winter-457960",
    "source_url": "https://freesound.org/people/Fabrizio84/sounds/457960/",
    "author": "Fabrizio84",
    "sound_id": 457960,
    "preview_base": "https://cdn.freesound.org/previews/457/457960_2841496",
    "duration": 189.10399999999998,
    "category": "winter-water",
    "region": "see source page",
    "description": "River Stream in winter."
  },
  {
    "slug": "winter-363115",
    "source_url": "https://freesound.org/people/TheWoodlandNomad/sounds/363115/",
    "author": "TheWoodlandNomad",
    "sound_id": 363115,
    "preview_base": "https://cdn.freesound.org/previews/363/363115_6612464",
    "duration": 45.929,
    "category": "winter-water",
    "region": "see source page",
    "description": "A very close up recording of a stream in the middle of a Scottish winter. \r\n\r\nRecorded on a Zoom H1."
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
    result={"schema":"wnc.elite-winter-cc0-batch04.v1",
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
                    provenance_key="asset-library/provenance/elite-winter-batch04-20261129/"+item["slug"]+"-"+sha+".json"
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
