import os
import re
import sys
import json
import feedparser
import requests
from google import genai
from google.genai import types
from dotenv import load_dotenv

load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    raise ValueError("GEMINI_API_KEY tidak ditemukan di file .env")

client = genai.Client(api_key=api_key)

SOURCES = {
    "ai": [
        "https://www.producthunt.com/feed?category=artificial-intelligence",
        "https://www.futuretools.io/rss"
    ],
    "tech": [
        "https://36kr.com/feed",
        "https://pandaily.com/feed/",
        "https://technode.com/feed/",
        "https://www.scmp.com/rss/320663/feed"
    ]
}
HISTORY_FILE = "history.txt"
COUNTER_FILE = "counter.json"

def load_history():
    if not os.path.exists(HISTORY_FILE):
        return set()
    with open(HISTORY_FILE, "r", encoding="utf-8") as f:
        return set(line.strip() for line in f if line.strip())

def save_history(item_id):
    with open(HISTORY_FILE, "a", encoding="utf-8") as f:
        f.write(f"{item_id}\n")

def get_next_episode(topic):
    counts = {"tech": 0, "ai": 0}
    if os.path.exists(COUNTER_FILE):
        with open(COUNTER_FILE, "r", encoding="utf-8") as f:
            counts.update(json.load(f))
    counts[topic] = counts.get(topic, 0) + 1
    with open(COUNTER_FILE, "w", encoding="utf-8") as f:
        json.dump(counts, f, indent=2)
    return counts[topic]

def is_url_working(url):
    try:
        res = requests.head(url, allow_redirects=True, timeout=6, headers={"User-Agent": "Mozilla/5.0"})
        return res.status_code < 400
    except Exception:
        return False

def extract_image_url(entry):
    if "media_content" in entry and entry.media_content:
        url = entry.media_content[0].get("url", "")
        if url.startswith("http"):
            return url
    if "enclosures" in entry and entry.enclosures:
        for enc in entry.enclosures:
            if enc.get("type", "").startswith("image/") and enc.get("href", "").startswith("http"):
                return enc["href"]
    raw_html = entry.get("summary", "") + " " + str(entry.get("content", ""))
    match = re.search(r'<img[^>]+src=["\'](https?://[^"\']+)["\']', raw_html)
    return match.group(1) if match else ""

def fetch_latest_valid_item(topic="ai"):
    history = load_history()
    urls = SOURCES.get(topic, SOURCES["ai"])
    for rss in urls:
        feed = feedparser.parse(rss)
        for entry in feed.entries[:15]:
            link = entry.get("link", "")
            title = entry.get("title", "")
            summary = entry.get("summary", "")[:600]
            if link and link not in history and is_url_working(link):
                return {
                    "title": title,
                    "link": link,
                    "summary": summary,
                    "image_url": extract_image_url(entry),
                    "topic": topic
                }
    return None

def generate_script(item_data):
    if item_data["topic"] == "tech":
        focus_instruction = """
        1. Fokus pada teknologi baru, gadget unik, aplikasi viral, EV/robotika, atau inovasi digital yang sedang ramai/trending di Tiongkok (China) dan berpotensi masuk atau ditiru di Indonesia.
        2. Jelaskan 1 keunggulan utama teknologi tersebut dan dampak atau manfaat praktisnya bagi pengguna sehari-hari.
        """
    else:
        focus_instruction = """
        1. Fokus pada AI gratis/freemium baru atau fitur tersembunyi (seperti update Adobe/Microsoft/Google/startup baru) yang BENAR-BENAR BISA DIPAKAI sehari-hari.
        2. Jelaskan 1 contoh konkret cara pakainya untuk produktivitas atau menghasilkan uang (freelance, konten, desain, efisiensi kerja).
        """

    prompt = f"""
    Kamu adalah kreator konten teknologi & AI viral. Buat naskah video vertikal (Shorts) berdurasi 35-45 detik (sekitar 95-115 kata) dalam Bahasa Indonesia yang kasual, padat, dan tanpa basa-basi.

    Data Terverifikasi:
    Judul: {item_data['title']}
    Deskripsi: {item_data['summary']}
    Link: {item_data['link']}

    Aturan Wajib:
    {focus_instruction}
    3. Struktur:
       - Hook (3 detik pertama): Bikin penasaran tanpa clickbait bohong.
       - Isi: Nama teknologi/AI, fungsi utamanya, dan alasan kenapa ini menarik/berguna.
       - Looping Ending: Kalimat penutup tuntas yang diakhiri tanda titik dan menyambung ke kalimat pembuka.
    4. Pastikan seluruh kalimat selesai dengan utuh dan tidak terpotong.
    5. Keluarkan HANYA format JSON valid dengan kunci:
       - "hook": teks pembuka singkat untuk judul YouTube (maksimal 65 karakter)
       - "full_script": seluruh naskah voiceover lengkap dari awal sampai akhir tanpa emoji
       - "video_keywords": list berisi 4 kata kunci bahasa Inggris (1-2 kata umum per keyword, seperti "china technology", "futuristic robot", "smartphone app", "artificial intelligence") untuk mencari video latar di Pixabay
       - "caption": caption singkat untuk deskripsi + hashtag relevan
    """
    for model_name in ["gemini-3.5-flash-lite", "gemini-3.8-flash"]:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    max_output_tokens=1500
                )
            )
            data = json.loads(response.text)
            script_text = data.get("full_script", "").strip()
            if script_text and script_text[-1] not in ".!?":
                data["full_script"] = script_text + "."
            return data
        except Exception as e:
            if "429" in str(e) or "404" in str(e):
                continue
            raise e
    raise RuntimeError("Semua kuota model Gemini sedang penuh atau nama model tidak tersedia.")

if __name__ == "__main__":
    selected_topic = "ai"
    if len(sys.argv) > 1 and sys.argv[1] in ("tech", "ai"):
        selected_topic = sys.argv[1]

    item = fetch_latest_valid_item(selected_topic)
    if not item:
        print(f"Tidak ada konten baru yang valid untuk topik: {selected_topic}")
        exit()

    ep_num = get_next_episode(selected_topic)
    series_tag = f"[Tech China #{ep_num:02d}]" if selected_topic == "tech" else f"[AI Gratis #{ep_num:02d}]"

    script_data = generate_script(item)
    script_data["series_title"] = f"{series_tag} {script_data['hook']}"
    script_data["source_url"] = item["link"]
    script_data["image_url"] = item["image_url"]
    script_data["topic"] = selected_topic

    with open("script.json", "w", encoding="utf-8") as f:
        json.dump(script_data, f, ensure_ascii=False, indent=2)

    save_history(item["link"])
    print(f"Berhasil membuat naskah: {script_data['series_title']}")