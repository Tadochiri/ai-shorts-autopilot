import os
import re
import json
import math
import asyncio
import subprocess
import requests
import edge_tts
from dotenv import load_dotenv

load_dotenv()
PIXABAY_API_KEY = os.getenv("PIXABAY_API_KEY")
if not PIXABAY_API_KEY:
    raise ValueError("PIXABAY_API_KEY tidak ditemukan di file .env")

VOICE = "id-ID-GadisNeural"

def sec_to_srt_time(sec):
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    ms = int(round((sec - int(sec)) * 1000))
    if ms >= 1000:
        s += 1
        ms = 0
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

def get_media_duration(file_path):
    cmd = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", file_path
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(res.stdout.strip())

def split_sentences(text):
    clean = re.sub(r"\s+", " ", text).strip()
    parts = re.split(r"(?<=[.!?])\s+", clean)
    return [p.strip() for p in parts if p.strip()]

async def generate_full_voice_and_subs(text, audio_out="voice.mp3", sub_out="subs.srt"):
    sentences = split_sentences(text)
    part_files = []
    srt_entries = []
    current_time = 0.0
    sub_idx = 1

    for i, sentence in enumerate(sentences):
        part_mp3 = f"voice_part_{i}.mp3"
        communicate = edge_tts.Communicate(sentence, VOICE, rate="+12%", pitch="+18Hz")
        await communicate.save(part_mp3)

        dur = get_media_duration(part_mp3)
        part_files.append(part_mp3)

        words = sentence.split()
        chunks = [" ".join(words[j:j + 3]) for j in range(0, len(words), 3)]
        if chunks:
            step = dur / len(chunks)
            for k, ch in enumerate(chunks):
                c_start = current_time + k * step
                c_end = current_time + (k + 1) * step
                srt_entries.append(
                    f"{sub_idx}\n{sec_to_srt_time(c_start)} --> {sec_to_srt_time(c_end)}\n{ch.upper()}"
                )
                sub_idx += 1

        current_time += dur

    with open("audio_concat.txt", "w", encoding="utf-8") as f:
        for pf in part_files:
            f.write(f"file '{pf}'\n")

    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "audio_concat.txt", "-c", "copy", audio_out],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True
    )

    with open(sub_out, "w", encoding="utf-8") as f:
        f.write("\n\n".join(srt_entries) + "\n")

def create_ken_burns_clip(image_url, out_clip="trim_article.mp4"):
    if not image_url:
        return None
    try:
        res = requests.get(image_url, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
        if res.status_code != 200 or not res.headers.get("Content-Type", "").startswith("image/"):
            return None
        with open("article_img.jpg", "wb") as f:
            f.write(res.content)

        vf_zoom = (
            "scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840,"
            "zoompan=z='min(zoom+0.0015,1.25)':d=120:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps=30,"
            "eq=brightness=-0.06:contrast=1.08"
        )
        cmd = [
            "ffmpeg", "-y", "-loop", "1", "-i", "article_img.jpg",
            "-vf", vf_zoom, "-t", "4", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", out_clip
        ]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        return out_clip
    except Exception:
        return None

def download_pixabay_videos(keywords):
    video_files = []
    for idx, kw in enumerate(keywords[:4]):
        url = f"https://pixabay.com/api/videos/?key={PIXABAY_API_KEY}&q={requests.utils.quote(kw)}&orientation=vertical&per_page=3"
        res = requests.get(url, timeout=15).json()
        hits = res.get("hits", [])
        if not hits:
            url_fallback = f"https://pixabay.com/api/videos/?key={PIXABAY_API_KEY}&q=technology&orientation=vertical&per_page=3"
            hits = requests.get(url_fallback, timeout=15).json().get("hits", [])
        if hits:
            video_url = hits[0]["videos"]["medium"]["url"]
            fname = f"clip_{idx}.mp4"
            with open(fname, "wb") as f:
                f.write(requests.get(video_url, timeout=30).content)
            video_files.append(fname)
    return video_files

def build_final_video(video_files, article_clip=None, audio_file="voice.mp3", sub_file="subs.srt", output_file="final_output.mp4"):
    if not video_files and not article_clip:
        raise RuntimeError("Gagal mendapatkan visual video maupun gambar artikel.")

    audio_duration = get_media_duration(audio_file)
    trimmed_files = []
    total_video_dur = 0.0

    if article_clip and os.path.exists(article_clip):
        trimmed_files.append(article_clip)
        total_video_dur += get_media_duration(article_clip)

    for idx, vf in enumerate(video_files):
        out_trim = f"trim_{idx}.mp4"
        cmd_trim = [
            "ffmpeg", "-y", "-i", vf, "-t", "3.5",
            "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,eq=brightness=-0.06:contrast=1.08",
            "-c:v", "libx264", "-preset", "ultrafast", "-an", out_trim
        ]
        subprocess.run(cmd_trim, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        trimmed_files.append(out_trim)
        total_video_dur += get_media_duration(out_trim)

    repeat_count = math.ceil((audio_duration + 2.0) / max(total_video_dur, 1.0))
    with open("concat.txt", "w", encoding="utf-8") as f:
        for _ in range(repeat_count):
            for tf in trimmed_files:
                f.write(f"file '{tf}'\n")

    sub_style = (
        "PlayResX=1080,PlayResY=1920,Alignment=2,WrapStyle=1,"
        "Fontname=Arial,Fontsize=54,Bold=1,"
        "PrimaryColour=&H0000FFFF,OutlineColour=&H00000000,"
        "BorderStyle=1,Outline=4,Shadow=2,MarginL=90,MarginR=90,MarginV=380"
    )
    filter_complex = (
        f"[0:v]subtitles={sub_file}:force_style='{sub_style}'[vsub];"
        f"color=c=#FFD700:s=1080x14[bar];"
        f"[vsub][bar]overlay=x='-W+(W*t/{audio_duration:.3f})':y=0:shortest=1[vout]"
    )
    cmd_concat = [
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "concat.txt",
        "-i", audio_file,
        "-filter_complex", filter_complex,
        "-map", "[vout]", "-map", "1:a",
        "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", output_file
    ]
    subprocess.run(cmd_concat, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

def cleanup_temp_files():
    for fname in os.listdir("."):
        if fname.startswith(("clip_", "trim_", "voice_part_")) or fname in ("voice.mp3", "subs.srt", "concat.txt", "audio_concat.txt", "article_img.jpg"):
            os.remove(fname)

if __name__ == "__main__":
    with open("script.json", "r", encoding="utf-8") as f:
        data = json.load(f)

    print("1. Membuat voiceover wanita ceria & subtitle dinamis...")
    asyncio.run(generate_full_voice_and_subs(data["full_script"]))

    print("2. Memproses gambar asli artikel (Ken Burns) & klip Pixabay...")
    art_clip = create_ken_burns_clip(data.get("image_url", ""))
    clips = download_pixabay_videos(data["video_keywords"])

    print("3. Merender video final dengan progress bar & FFmpeg...")
    build_final_video(clips, article_clip=art_clip)
    cleanup_temp_files()
    print("Selesai! Cek file final_output.mp4 di folder proyek.")