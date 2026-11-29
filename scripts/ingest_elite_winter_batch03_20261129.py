#!/usr/bin/env python3
"""Append-only CC0 audition intake for twenty pinned winter sound candidates.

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
REPORT = Path("audits/elite-winter-batch03-20261129.json")
# Author/title/license/date were checked on Freesound 2026-11-29.
SOURCES = [
  {
    "slug": "winter-707262",
    "source_url": "https://freesound.org/people/Sadiquecat/sounds/707262/",
    "author": "Sadiquecat",
    "sound_id": 707262,
    "preview_base": "https://cdn.freesound.org/previews/707/707262_5287430",
    "duration": 39.491,
    "category": "fire",
    "region": "see source page",
    "description": "Subject : Wood crackling in a fireplay.\nDate : 2023 10 27. 23:30 ish\nLocation : France, Indoor\nNotes : Fire was ramping up a little. I wish I did a longer recording but the fridge turned on so I trimmed it down.\nHardware : Zoom H5 as recorder, Rode NT5 as microphone.\nProcessing : Trim and normalization (very probably) on Audacity 3.3.3.\n\nTips :\n\nAttribution is greatly appreciated but not required. Recommendation : X sound by Sadiquecat on Freesound.o"
  },
  {
    "slug": "winter-654043",
    "source_url": "https://freesound.org/people/RCSound99/sounds/654043/",
    "author": "RCSound99",
    "sound_id": 654043,
    "preview_base": "https://cdn.freesound.org/previews/654/654043_14308672",
    "duration": 32.113,
    "category": "fire",
    "region": "see source page",
    "description": "Recorded on a cool night, camping in the Ozark National Forest, Arkansas, USA.\nCrackling wood burning in the fire ring."
  },
  {
    "slug": "winter-800660",
    "source_url": "https://freesound.org/people/Sadiquecat/sounds/800660/",
    "author": "Sadiquecat",
    "sound_id": 800660,
    "preview_base": "https://cdn.freesound.org/previews/800/800660_5287430",
    "duration": 169.57999999999998,
    "category": "fire",
    "region": "see source page",
    "description": "Recorded on Zoom H2n XY.  Sound has been fairly processed to remove undesirable noises and clicks (plastic expanding?) Went 10db over and applied a limiter to make the small crackles pop out more. Added a slight HPF. \nThe fireplace was full of smoke when I opened the door. H2n warm but my phone has gotten hotter at times.\nSmells of soot... Meh.\nThe fire was mostly embers on the other side. There was a flame at the start of the recording but it dies out (Not letting the fire have enough oxygen, I"
  },
  {
    "slug": "winter-508844",
    "source_url": "https://freesound.org/people/AugustSandberg/sounds/508844/",
    "author": "AugustSandberg",
    "sound_id": 508844,
    "preview_base": "https://cdn.freesound.org/previews/508/508844_1934171",
    "duration": 42.562,
    "category": "fire",
    "region": "see source page",
    "description": "Pine wood burning and crackling in a cabin fireplace.\n\nRecorded in stereo at 24 bit 96 kHz with a Sony PCM M-10\n\nAll my sounds are dedicated to the public domain, and are free to use, no restrictions. Although I really appreciate a message or comment if you use my sound for something interesting. Always fun to hear where my recordings end up :)"
  },
  {
    "slug": "winter-717579",
    "source_url": "https://freesound.org/people/RyanKingArt/sounds/717579/",
    "author": "RyanKingArt",
    "sound_id": 717579,
    "preview_base": "https://cdn.freesound.org/previews/717/717579_11069322",
    "duration": 60.836,
    "category": "fire",
    "region": "see source page",
    "description": "Fireplace Fire Crackling sound effect. Licensed as Creative Commons 0. Enjoy!"
  },
  {
    "slug": "winter-370938",
    "source_url": "https://freesound.org/people/jmehlferber/sounds/370938/",
    "author": "jmehlferber",
    "sound_id": 370938,
    "preview_base": "https://cdn.freesound.org/previews/370/370938_6621799",
    "duration": 24.496,
    "category": "fire",
    "region": "see source page",
    "description": "Wood fire crackling and popping in fireplace."
  },
  {
    "slug": "winter-191579",
    "source_url": "https://freesound.org/people/TimBahrij/sounds/191579/",
    "author": "TimBahrij",
    "sound_id": 191579,
    "preview_base": "https://cdn.freesound.org/previews/191/191579_3463736",
    "duration": 18.024,
    "category": "fire",
    "region": "see source page",
    "description": "Wood fire\r\n\r\nRecorded using a tascam DR-05 24 bit 96000 Hz.\r\n\r\nIf you appreciate the cc0 leave a comment."
  },
  {
    "slug": "winter-536935",
    "source_url": "https://freesound.org/people/Defaultv/sounds/536935/",
    "author": "Defaultv",
    "sound_id": 536935,
    "preview_base": "https://cdn.freesound.org/previews/536/536935_11867884",
    "duration": 24.729,
    "category": "fire",
    "region": "see source page",
    "description": "A campfire I lighted which produced very relaxing and calm popping and crackling sounds!"
  },
  {
    "slug": "winter-849567",
    "source_url": "https://freesound.org/people/tedmasterweb/sounds/849567/",
    "author": "tedmasterweb",
    "sound_id": 849567,
    "preview_base": "https://cdn.freesound.org/previews/849/849567_2242311",
    "duration": 51.179,
    "category": "fire",
    "region": "see source page",
    "description": "A wood fire burning outdoors at night."
  },
  {
    "slug": "winter-588401",
    "source_url": "https://freesound.org/people/FunWithSound/sounds/588401/",
    "author": "FunWithSound",
    "sound_id": 588401,
    "preview_base": "https://cdn.freesound.org/previews/588/588401_6456158",
    "duration": 185.561,
    "category": "fire",
    "region": "see source page",
    "description": "A close-up mic recording of a campfire with plenty of crackling sticks. You can almost feel the heat. :-) Taken with a black Sony IC voice recorder. Use however you'd like. God bless!"
  },
  {
    "slug": "winter-845502",
    "source_url": "https://freesound.org/people/TSP-Talk/sounds/845502/",
    "author": "TSP-Talk",
    "sound_id": 845502,
    "preview_base": "https://cdn.freesound.org/previews/845/845502_14079354",
    "duration": 466.627,
    "category": "winter-ambience",
    "region": "see source page",
    "description": "Altenthann – Winter Night Roomtone with Light Snowfall &amp; Occasional Wind (15 February 2026, ~23:00)\n48 kHz • 32‑bit float (HPF + gain adjust) • Omni Stereo (no Jecklin disc)\nThis recording captures a cold winter night ambience in Altenthann, a quiet rural village in the district of Regensburg, Germany. Recorded late in the evening around 23:00 on 15 February 2026, the session documents a restrained and atmospheric interior–exterior hybrid roomtone with an open‑window perspective.\nThroughout "
  },
  {
    "slug": "winter-637566",
    "source_url": "https://freesound.org/people/kyles/sounds/637566/",
    "author": "kyles",
    "sound_id": 637566,
    "preview_base": "https://cdn.freesound.org/previews/637/637566_612689",
    "duration": 55.21,
    "category": "winter-ambience",
    "region": "see source page",
    "description": "forest light wind through bare trees winter GREAT FOR FALLING SNOW\n\nrecorded with Sony PCM-D50, Tascam DAP1 DAT with AT835 stereo mic, or Zoom H2"
  },
  {
    "slug": "winter-846910",
    "source_url": "https://freesound.org/people/onursamli/sounds/846910/",
    "author": "onursamli",
    "sound_id": 846910,
    "preview_base": "https://cdn.freesound.org/previews/846/846910_5343877",
    "duration": 113.253,
    "category": "winter-ambience",
    "region": "see source page",
    "description": "A Field-recording of a forest in a winter setting. Snow is falling, and some animals are heard far away."
  },
  {
    "slug": "winter-673266",
    "source_url": "https://freesound.org/people/xkeril/sounds/673266/",
    "author": "xkeril",
    "sound_id": 673266,
    "preview_base": "https://cdn.freesound.org/previews/673/673266_13504080",
    "duration": 58.806,
    "category": "winter-ambience",
    "region": "see source page",
    "description": "Swiss forest, sunny winter morning, on a small mountain. The cracks and other falls are due to the snow that melt in the sun and fell from the top of the trees. It was beautiful. Recorded in stereo with h5n, and processed a little bit to reduce the wind."
  },
  {
    "slug": "winter-676801",
    "source_url": "https://freesound.org/people/peterkotrha/sounds/676801/",
    "author": "peterkotrha",
    "sound_id": 676801,
    "preview_base": "https://cdn.freesound.org/previews/676/676801_1158085",
    "duration": 78.524,
    "category": "winter-ambience",
    "region": "see source page",
    "description": "Near forest in Nova Bana, soft winter wind, snow is gently falling to brown leaves of young oaks.\nRode NTG 4, Sound Device MIxpre3"
  },
  {
    "slug": "winter-614931",
    "source_url": "https://freesound.org/people/Benjifiguried/sounds/614931/",
    "author": "Benjifiguried",
    "sound_id": 614931,
    "preview_base": "https://cdn.freesound.org/previews/614/614931_3856235",
    "duration": 157.469,
    "category": "winter-ambience",
    "region": "see source page",
    "description": "Recorded this on my Tascam Dr60D using my Rode NTG2 Shotgun mic."
  },
  {
    "slug": "winter-792516",
    "source_url": "https://freesound.org/people/codgold2/sounds/792516/",
    "author": "codgold2",
    "sound_id": 792516,
    "preview_base": "https://cdn.freesound.org/previews/792/792516_4993366",
    "duration": 368,
    "category": "winter-ambience",
    "region": "see source page",
    "description": "This was from a small blizzard on 03_04_2 recorded with an H4 Zoom Essential.  I did a little processing to remove some boomy lows and to raise the levels as the recording was quite quiet originally."
  },
  {
    "slug": "winter-547136",
    "source_url": "https://freesound.org/people/klau78/sounds/547136/",
    "author": "klau78",
    "sound_id": 547136,
    "preview_base": "https://cdn.freesound.org/previews/547/547136_12184473",
    "duration": 635.985,
    "category": "snowmelt-water",
    "region": "see source page",
    "description": "This sound was recorded on the 6 December 2020 having the small water stream partially frozen right before entering a big lake up in Transilvania,Romania."
  },
  {
    "slug": "winter-574552",
    "source_url": "https://freesound.org/people/TRP/sounds/574552/",
    "author": "TRP",
    "sound_id": 574552,
    "preview_base": "https://cdn.freesound.org/previews/574/574552_97550",
    "duration": 126.421,
    "category": "winter-ambience",
    "region": "see source page",
    "description": "Wind, snow, cold. Sony M10."
  },
  {
    "slug": "winter-519339",
    "source_url": "https://freesound.org/people/itsnotfair/sounds/519339/",
    "author": "itsnotfair",
    "sound_id": 519339,
    "preview_base": "https://cdn.freesound.org/previews/519/519339_728640",
    "duration": 429,
    "category": "snowmelt-water",
    "region": "see source page",
    "description": "Recorded on 20.05.2020 On Schneealpe in Styria, Austria. Its funny - and a bit scary - that one can see the exact crevice the recording took place from a satellite. \nWater drops in a small crevice from the ceiling to the rock below in different speeds. \nRecorded with 2 KM184 into sounddevices 744, normalized and converted from 96k to 48k in audacity. i could not fit the microphones sideways into the crevice, so one mic (left) is a bit deeper in then the other."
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
    result={"schema":"wnc.elite-winter-cc0-batch03.v1",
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
                    provenance_key="asset-library/provenance/elite-winter-batch03-20261129/"+item["slug"]+"-"+sha+".json"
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
