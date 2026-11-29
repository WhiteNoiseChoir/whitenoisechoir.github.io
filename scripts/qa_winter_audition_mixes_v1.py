#!/usr/bin/env python3
"""Read-only offline loudness test of 3 pinned audition mixes, not Studio playback."""
import json,hashlib,os,re,subprocess,tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import boto3
from botocore.config import Config
import ws5_acoustic_intelligence as ws5

def main():
    d=json.loads(Path("audits/winter-audition-mixes-v1.json").read_text())
    assets={a["id"]:a for a in d["assets"]}
    s3=boto3.client("s3",region_name="auto",endpoint_url=ws5.ENDPOINT,
      aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
      aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
      config=Config(signature_version="s3v4",s3={"addressing_style":"path"},max_pool_connections=8))
    reports=[]
    with tempfile.TemporaryDirectory() as td:
        def fetch(a):
            match=ws5.KEY_RE.fullmatch(a["key"])
            if not match or match[1]!=a["sha256"] or a["id"]!="r2-"+a["sha256"]: raise ValueError("Invalid asset mapping")
            path=Path(td)/(a["sha256"]+".mp3")
            s3.download_file(ws5.BUCKET,a["key"],str(path))
            if ws5.digest_file(path)!=a["sha256"]: raise ValueError("Checksum mismatch")
            return a["id"],str(path)
        with ThreadPoolExecutor(max_workers=4) as pool:
            media=dict(pool.map(fetch,assets.values()))
        for entry in d["projects"]:
            p=entry["project"]; tracks=p["tracks"]
            assert p["length"]==600 and 1<=len(tracks)<=32
            args=["ffmpeg","-hide_banner","-nostdin","-v","info","-filter_complex_threads","2"]
            filters=[]
            for i,t in enumerate(tracks):
                a=assets[t["assetRef"]]
                assert not t["loop"] and not t["mute"] and t["pan"]==0
                assert 0<=t["start"] and 0<t["duration"]<=600-t["start"]
                assert 0<=t["offset"] and t["offset"]+t["duration"]<=a["duration"]+.001
                assert .1<=t["gain"]<=1 and 0<=t["fadeIn"] and 0<=t["fadeOut"] and t["fadeIn"]+t["fadeOut"]<t["duration"]
                args+=["-i",media[t["assetRef"]]]
                dur=t["duration"]
                filters.append(f"[{i}:a]atrim=start={t['offset']}:duration={dur},asetpts=PTS-STARTPTS,aformat=sample_rates=48000:channel_layouts=stereo,lowpass=f={t['lowpass']},volume={t['gain']},afade=t=in:st=0:d={t['fadeIn']},afade=t=out:st={dur-t['fadeOut']}:d={t['fadeOut']},adelay={int(t['start']*1000)}:all=1[t{i}]")
            comb="".join(f"[t{i}]" for i in range(len(tracks)))
            filters.append(comb+f"amix=inputs={len(tracks)}:duration=longest:normalize=0:dropout_transition=0,volume={p['master']},atrim=duration=600,loudnorm=I=-27:TP=-2.5:LRA=11:print_format=json[m]")
            run=subprocess.run(args+["-filter_complex",";".join(filters),"-map","[m]","-f","null","-"],capture_output=True,text=True,timeout=240)
            if run.returncode: raise RuntimeError(run.stderr[-2000:])
            matches=list(re.finditer(r'\{\s*"input_i"[\s\S]*?\}',run.stderr))
            if not matches: raise ValueError("Missing measured loudnorm statistics")
            z=json.loads(matches[-1].group())
            i=float(z["input_i"]); tp=float(z["input_tp"])
            r={"slug":entry["slug"],"duration":600,"tracks":len(tracks),"input_lufs":i,"input_true_peak_dbtp":tp,"input_lra":float(z["input_lra"]),"target_guard_lufs":[-30,-24],"target_guard_peak_dbtp":-2.5,"status":"WITHIN_PROVISIONAL_GUARD" if -30<=i<=-24 and tp<=-2.5 else "REVIEW_LEVEL","listening_qa":"PENDING","browser_qa":"NOT_RUN","release_approved":False}
            reports.append(r);print("WINTER_MIX_RESULT "+json.dumps(r,allow_nan=False),flush=True)
    Path("audits/winter-audition-mix-loudness-v1.json").write_text(json.dumps({"method":"FFmpeg 600s approximation, zero pan, unnormalized input stats; no output published","reports":reports},indent=2))
    print("WINTER_MIX_SUMMARY "+json.dumps({"measured":len(reports),"within_guard":sum(r["status"]=="WITHIN_PROVISIONAL_GUARD" for r in reports)}),flush=True)
if __name__=="__main__": main()
