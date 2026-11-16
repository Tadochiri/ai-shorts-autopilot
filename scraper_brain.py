import os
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

RSS_URLS = [
    "https://www.producthunt.com/feed?category=artificial-intelligence",
    "https://www.futuretools.io/rss"
]
HISTORY_FILE = "history.txt"

def load_history():
    if not os.path.exists(HISTORY_FILE):
        return set()
    with open(HISTORY_FILE, "r", encoding="utf-8") as f:
        return set(line.strip() for line in f if line.strip())

def save_history(item_id):
    with open(HISTORY_FILE, "a", encoding="utf-8") as f:
        f.write(f"{item_id}\n")

def is_url_working(url):
    try:
        res = requests.head(url, allow_redirects=True, timeout=5, headers={"User-Agent": "Mozilla/5.0"})
        return res.status_code < 400
    except Exception:
        return False

def fetch_latest_valid_ai():
    history = load_history()
    for rss in RSS_URLS:
        feed = feedparser.parse(rss)
        for entry in feed.entries[:15]:
            link = entry.get("link", "")
            title = entry.get("title", "")
            summary = entry.get("summary", "")[:500]
            if link and link not in history and is_url_working(link):
                return {"title": title, "link": link, "summary": summary}
    return None

def generate_script(ai_data):
    prompt = f"""
    Kamu adalah kreator konten teknologi & AI viral. Buat naskah video vertikal (Shorts/Reels/TikTok) berdurasi 35-45 detik (sekitar 95-115 kata) dalam Bahasa Indonesia yang kasual, padat, dan tanpa basa-basi.

    Data AI Baru yang Terverifikasi:
    Nama/Judul: {ai_data['title']}
    Deskripsi: {ai_data['summary']}
    Link: {ai_data['link']}

    Aturan Wajib:
    1. Fokus pada AI gratis/freemium baru atau fitur tersembunyi (seperti update Adobe/Microsoft/Google/startup baru) yang BENAR-BENAR BISA DIPAKAI sehari-hari.
    2. Jelaskan 1 contoh konkret cara pakainya untuk produktivitas atau menghasilkan uang (freelance, konten, desain, efisiensi kerja).
    3. Struktur:
       - Hook (3 detik pertama): Bikin penasaran tanpa clickbait bohong.
       - Isi: Nama AI, fungsi utamanya, dan cara monetisasi/pakainya.
       - Looping Ending: Kalimat penutup yang tuntas, diakhiri tanda titik, dan menyambung ke kalimat pembuka.
    4. Pastikan seluruh kalimat selesai dengan utuh dan tidak terpotong.
    5. Keluarkan HANYA format JSON valid dengan kunci:
       - "hook": teks pembuka
       - "full_script": seluruh naskah voiceover lengkap dari awal sampai akhir tanpa emoji
       - "video_keywords": list berisi 4 kata kunci bahasa Inggris (1-2 kata umum per keyword, seperti "artificial intelligence", "coding laptop", "digital art", "typing workspace") untuk mencari video latar di Pixabay
       - "caption": caption singkat untuk posting + hashtag relevan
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
    ai_item = fetch_latest_valid_ai()
    if not ai_item:
        print("Tidak ada AI baru yang valid hari ini.")
        exit()

    script_data = generate_script(ai_item)
    script_data["source_url"] = ai_item["link"]

    with open("script.json", "w", encoding="utf-8") as f:
        json.dump(script_data, f, ensure_ascii=False, indent=2)

    save_history(ai_item["link"])
    print(f"Berhasil membuat naskah utuh untuk: {ai_item['title']}")