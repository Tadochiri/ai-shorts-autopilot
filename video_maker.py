import os
import re
import json
import math
import random
import asyncio
import subprocess
import urllib.parse
import requests
import edge_tts

VOICE = "id-ID-GadisNeural"
WIKI_USER_AGENT = "AIShortsAutopilot/1.0 (https://github.com/Tadochiri/ai-shorts-autopilot; admin@aislopgenz.local)"
BROWSER_USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"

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

def image_to_ken_burns_clip(img_path, out_clip, motion_idx=0):
    motions = [
        "zoompan=z='min(zoom+0.0018,1.24)':d=120:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps=30",
        "zoompan=z='if(lte(zoom,1.0),1.22,max(1.001,zoom-0.0018))':d=120:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps=30",
        "zoompan=z='1.18':d=120:x='min(iw-iw/zoom,x+1.5)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps=30",
        "zoompan=z='1.18':d=120:x='max(0,(iw-iw/zoom)-on*1.5)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps=30"
    ]
    zp = motions[motion_idx % len(motions)]
    vf_zoom = (
        f"scale=2160:3840:flags=lanczos:force_original_aspect_ratio=increase,crop=2160:3840,"
        f"{zp},eq=brightness=-0.05:contrast=1.08:saturation=1.12,unsharp=5:5:0.8:3:3:0.4"
    )
    cmd = [
        "ffmpeg", "-y", "-loop", "1", "-i", img_path,
        "-vf", vf_zoom, "-t", "4", "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", out_clip
    ]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    return out_clip

def download_image_file(url, save_path):
    if not url or not url.startswith("http"):
        return False
    ua = WIKI_USER_AGENT if ("wikimedia.org" in url or "wikipedia.org" in url) else BROWSER_USER_AGENT
    try:
        res = requests.get(url, timeout=15, headers={"User-Agent": ua})
        ctype = res.headers.get("Content-Type", "").lower()
        if res.status_code == 200 and ctype.startswith("image/") and "svg" not in ctype and len(res.content) > 10000:
            with open(save_path, "wb") as f:
                f.write(res.content)
            return True
    except Exception as e:
        print(f"Skip download gambar {url[:60]}: {e}")
    return False

def fetch_openverse_images(keywords, max_images=5):
    image_urls = []
    search_terms = list(keywords[:3]) + ["artificial intelligence", "microchip", "technology"]
    for kw in search_terms:
        if len(image_urls) >= max_images:
            break
        q = urllib.parse.quote(kw)
        api_url = f"https://api.openverse.org/v1/images/?q={q}&page_size=6&mature=false"
        try:
            r = requests.get(api_url, timeout=15, headers={"User-Agent": WIKI_USER_AGENT})
            if r.status_code != 200:
                continue
            for item in r.json().get("results", []):
                img_url = item.get("url", "")
                w = item.get("width") or 0
                if img_url.startswith("http") and w >= 700 and img_url not in image_urls:
                    image_urls.append(img_url)
                    if len(image_urls) >= max_images:
                        break
        except Exception as e:
            print(f"Skip Openverse '{kw}': {e}")
    print(f"Openverse images ditemukan: {len(image_urls)}")
    return image_urls

def fetch_wikimedia_images(keywords, max_images=5):
    image_urls = []
    search_terms = list(keywords[:4]) + ["Semiconductor", "Supercomputer", "Robotics", "Artificial intelligence"]
    for kw in search_terms:
        if len(image_urls) >= max_images:
            break
        q = urllib.parse.quote(kw)
        api_url = (
            f"https://commons.wikimedia.org/w/api.php?action=query&generator=search"
            f"&gsrsearch={q}&gsrnamespace=6&gsrlimit=8&prop=imageinfo&iiprop=url|size|mime&iiurlwidth=1280&format=json"
        )
        try:
            r = requests.get(api_url, timeout=15, headers={"User-Agent": WIKI_USER_AGENT})
            if r.status_code != 200:
                print(f"Wikimedia status {r.status_code}")
                continue
            pages = r.json().get("query", {}).get("pages", {})
            for p in pages.values():
                info = (p.get("imageinfo") or [{}])[0]
                mime = info.get("mime", "").lower()
                w = info.get("width", 0)
                h = info.get("height", 0)
                img_url = info.get("thumburl") or info.get("url", "")
                if mime in ("image/jpeg", "image/png", "image/webp") and w >= 640 and h >= 480 and img_url and img_url not in image_urls:
                    image_urls.append(img_url)
                    if len(image_urls) >= max_images:
                        break
        except Exception as e:
            print(f"Skip Wikimedia query '{kw}': {e}")
    print(f"Wikimedia images ditemukan: {len(image_urls)}")
    return image_urls

def generate_clean_gradient_clip(out_clip="trim_clean_bg.mp4"):
    vf = (
        "scale=1080:1920,format=yuv420p,"
        "geq=lum='28+14*sin(2*PI*(X/900+T/6))+10*cos(2*PI*(Y/1200-T/7))':cb='148+12*sin(2*PI*(Y/1000+T/8))':cr='118-10*cos(2*PI*(X/1000-T/8))'"
    )
    cmd = [
        "ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=#0F172A:s=1080x1920:r=30:d=5",
        "-vf", vf, "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", out_clip
    ]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    return out_clip

def build_visual_clips(article_img_url, keywords):
    trimmed_files = []
    clip_idx = 0

    if article_img_url and download_image_file(article_img_url, "raw_art.img"):
        try:
            out_c = f"trim_{clip_idx}.mp4"
            image_to_ken_burns_clip("raw_art.img", out_c, clip_idx)
            trimmed_files.append(out_c)
            clip_idx += 1
        except Exception as e:
            print(f"Skip gambar artikel utama: {e}")

    candidate_urls = fetch_wikimedia_images(keywords, max_images=5)
    if len(candidate_urls) < 3:
        candidate_urls.extend(fetch_openverse_images(keywords, max_images=5))

    random.shuffle(candidate_urls)
    for img_url in candidate_urls:
        if len(trimmed_files) >= 5:
            break
        raw_path = f"raw_img_{clip_idx}.img"
        if download_image_file(img_url, raw_path):
            try:
                out_c = f"trim_{clip_idx}.mp4"
                image_to_ken_burns_clip(raw_path, out_c, clip_idx)
                trimmed_files.append(out_c)
                clip_idx += 1
            except Exception as e:
                print(f"Skip konversi gambar {clip_idx}: {e}")

    if not trimmed_files:
        print("Menggunakan background gradasi gelap bersih...")
        trimmed_files.append(generate_clean_gradient_clip())

    return trimmed_files

def build_final_video(trimmed_files, audio_file="voice.mp3", sub_file="subs.srt", output_file="final_output.mp4"):
    audio_duration = get_media_duration(audio_file)
    total_video_dur = sum(get_media_duration(tf) for tf in trimmed_files)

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
        "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-shortest", output_file
    ]
    subprocess.run(cmd_concat, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

def cleanup_temp_files():
    for fname in os.listdir("."):
        if fname.startswith(("raw_", "trim_", "voice_part_")) or fname in ("voice.mp3", "subs.srt", "concat.txt", "audio_concat.txt"):
            os.remove(fname)

if __name__ == "__main__":
    with open("script.json", "r", encoding="utf-8") as f:
        data = json.load(f)

    print("1. Membuat voiceover wanita ceria & subtitle dinamis...")
    asyncio.run(generate_full_voice_and_subs(data["full_script"]))

    print("2. Mengunduh foto HD Wikimedia & Openverse lalu membuat animasi Ken Burns...")
    keywords = data.get("video_keywords") or ["artificial intelligence", "technology"]
    clips = build_visual_clips(data.get("image_url", ""), keywords)

    print("3. Merender video final Full HD (CRF 18) dengan FFmpeg...")
    build_final_video(clips)
    cleanup_temp_files()
    print("Selesai! Cek file final_output.mp4 di folder proyek.")