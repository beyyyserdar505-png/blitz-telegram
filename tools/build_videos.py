"""Builds bank/videos/vNN.mp4 from bank/videos.json (run locally; needs ffmpeg + edge-tts)."""
import os, ssl, json, asyncio, subprocess, textwrap, sys, tempfile
import edge_tts, edge_tts.communicate as c
from PIL import Image, ImageDraw, ImageFont
ca = os.environ.get("TTS_CA")
if ca:
    c._SSL_CTX = c.SSL_CTX = ssl.create_default_context(cafile=ca)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
F = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
f34, f40 = ImageFont.truetype(F, 34), ImageFont.truetype(F, 40)
items = json.load(open(f"{ROOT}/bank/videos.json"))
only = set(int(x) for x in sys.argv[1:])
for i, it in enumerate(items):
    if only and i not in only: continue
    out = f"{ROOT}/bank/videos/v{i:02d}.mp4"
    d = tempfile.mkdtemp()
    asyncio.run(edge_tts.Communicate(it["voice"], "uz-UZ-SardorNeural", rate="+8%", pitch="+6Hz").save(f"{d}/a.mp3"))
    dur = float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",f"{d}/a.mp3"]).decode())
    lines = []
    for k, (h, b) in enumerate(it["slides"]):
        im = Image.new("RGB", (640, 640), (18, 38, 92)); dr = ImageDraw.Draw(im)
        dr.ellipse((60, 60, 580, 580), outline=(255, 196, 0), width=6)
        dr.text((320, 175), h, font=f34, fill=(255, 196, 0), anchor="mm")
        ls = textwrap.wrap(b, 14); y0 = 345 - (len(ls) - 1) * 25
        for j, l in enumerate(ls):
            dr.text((320, y0 + j * 50), l, font=f40, fill=(255, 255, 255), anchor="mm")
        im.save(f"{d}/s{k}.png")
        lines += [f"file '{d}/s{k}.png'", f"duration {dur/5:.3f}"]
    lines.append(f"file '{d}/s4.png'")
    open(f"{d}/l.txt", "w").write("\n".join(lines) + "\n")
    subprocess.check_call(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",f"{d}/l.txt","-i",f"{d}/a.mp3",
        "-vf","fps=25,format=yuv420p","-s","640x640","-c:v","libx264","-preset","veryfast","-crf","30","-c:a","aac","-b:a","64k","-shortest",out])
    it["duration"] = round(dur)
    print(i, round(dur, 1), os.path.getsize(out)//1024, "KB", it["topic"], flush=True)
json.dump(items, open(f"{ROOT}/bank/videos.json", "w"), ensure_ascii=False, indent=1)
