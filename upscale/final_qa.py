#!/usr/bin/env python3
"""Local-only delivery inspection. Sample decode is not visual approval."""
import argparse, json, subprocess, sys, shutil
def run(args):
    p=subprocess.run(args,capture_output=True,text=True)
    if p.returncode or p.stderr.strip():
        raise RuntimeError(p.stderr.strip() or "command failed")
    return p.stdout
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("file")
    ap.add_argument("--hours",type=float,default=10)
    ap.add_argument("--full-decode",action="store_true")
    args=ap.parse_args()
    if not all(shutil.which(x) for x in ("ffmpeg","ffprobe")): raise RuntimeError("Install FFmpeg and FFprobe first")
    if args.hours<=0: raise ValueError("Expected hours must be positive")
    p=json.loads(run(["ffprobe","-v","error","-show_streams","-show_format","-of","json",args.file]))
    videos=[v for v in p["streams"] if v.get("codec_type")=="video" and not v.get("disposition",{}).get("attached_pic")]
    if len(videos)!=1: raise RuntimeError("Expected exactly one video stream")
    v=videos[0]; d=float(v.get("duration") or p["format"]["duration"])
    a=[x for x in p["streams"] if x.get("codec_type")=="audio"]
    def duration_matches(x): return abs(float(x.get("duration") or 0)-d)<=2
    checks={"uhd":v.get("width")==3840 and v.get("height")==2160,"h264":v.get("codec_name")=="h264","yuv420p":v.get("pix_fmt")=="yuv420p","square_pixels":v.get("sample_aspect_ratio") in ("1:1","0:1",None),"expected_duration":abs(d-args.hours*3600)<=2,"audio_present":bool(a),"audio_duration":bool(a) and all(duration_matches(x) for x in a)}
    samples=[]
    for t in sorted(set([0,max(0,d*.25),max(0,d*.5),max(0,d*.75),max(0,d-2)])):
        cmd=["ffmpeg","-v","error","-xerror","-ss",str(t),"-i",args.file,"-t","1","-map","0:v:0","-map","0:a?","-f","null","-"]
        try: run(cmd); samples.append({"seconds":t,"decode":True})
        except RuntimeError as e: samples.append({"seconds":t,"decode":False,"error":str(e)})
    checks["sample_decode"]=all(x["decode"] for x in samples)
    if args.full_decode:
        try: run(["ffmpeg","-v","error","-xerror","-i",args.file,"-map","0:v:0","-map","0:a?","-f","null","-"]); checks["full_decode"]=True
        except RuntimeError: checks["full_decode"]=False
    ok=all(checks.values())
    print(json.dumps({"technical_pass":ok,"coverage":"full_decode" if args.full_decode else "metadata_and_5_sample_windows","duration_seconds":d,"fps":v.get("avg_frame_rate"),"color":{k:v.get(k) for k in ("color_range","color_space","color_transfer","color_primaries")},"checks":checks,"samples":samples,"visual_qa":"manual_required","youtube_4k_badge":"not_verified"},indent=2))
    return 0 if ok else 1
if __name__=="__main__":
    try: sys.exit(main())
    except Exception as e: print(str(e),file=sys.stderr);sys.exit(2)
