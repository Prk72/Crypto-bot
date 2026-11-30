import os, sys, subprocess, time, json, urllib.request, urllib.parse
from pathlib import Path

VIDEO = Path("output/short.mp4")
MAX_RUNTIME = 27 * 60

def telegram_alert(message):
    token = os.environ.get("TELEGRAM_BOT_TOKEN","").strip()
    chat = os.environ.get("TELEGRAM_CHAT_ID","").strip()
    if not token or not chat:
        print("Alert skipped: Telegram credentials missing")
        return
    data = urllib.parse.urlencode({"chat_id": chat, "text": message}).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=data)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            print("Alert status:", r.status)
    except Exception as e:
        print("Alert send failed:", e)

def validate_video(path):
    if not path.exists() or path.stat().st_size < 100_000:
        return False, "MP4 missing or too small"
    try:
        result = subprocess.run(
            ["ffprobe","-v","error","-show_entries","format=duration",
             "-show_entries","stream=codec_type,width,height","-of","json",str(path)],
            capture_output=True,text=True,timeout=30,check=True)
        info=json.loads(result.stdout)
        streams=info.get("streams",[])
        types={s.get("codec_type") for s in streams}
        duration=float(info.get("format",{}).get("duration",0))
        video_stream=next((s for s in streams if s.get("codec_type")=="video"),None)
        if "video" not in types or "audio" not in types:
            return False, "Audio/video stream missing"
        if not video_stream or video_stream.get("width")!=1080 or video_stream.get("height")!=1920:
            return False, "Unexpected video dimensions (expected 1080x1920)"
        if duration<20 or duration>180:
            return False, f"Duration out of bounds: {duration:.1f}s"
        return True, f"Validated {duration:.1f}s, 1080x1920, audio+video"
    except Exception as e:
        return False, f"ffprobe validation failed: {e}"

def main():
    test = "--test" in sys.argv
    VIDEO.parent.mkdir(parents=True,exist_ok=True)
    # Remove old output so a failed run cannot be mistaken for a fresh video.
    if VIDEO.exists():
        VIDEO.unlink()
    env=os.environ.copy()
    env.setdefault("PRODUCTION_ATTEMPTS","1")
    command=[sys.executable,"main.py"] + (["--test"] if test else [])
    print("Starting one production attempt (no automatic rerun to prevent duplicate Telegram delivery).")
    try:
        proc=subprocess.run(command,env=env,timeout=MAX_RUNTIME)
    except subprocess.TimeoutExpired:
        telegram_alert("⚠️ Alpha Links Bot: production run timed out. No automatic retry was made to avoid duplicate delivery.")
        sys.exit(1)
    if test:
        sys.exit(proc.returncode)
    ok, detail=validate_video(VIDEO)
    print(detail)
    if proc.returncode!=0 or not ok:
        telegram_alert("⚠️ Alpha Links Bot run failed or video validation failed. No automatic rerun was made to avoid duplicate delivery.\n"+detail)
        sys.exit(1)
    print("Run completed. Check Telegram for the generated Short and metadata.")

if __name__=="__main__":
    main()
