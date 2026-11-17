import json
import os
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from google import genai
from google.genai import types

RSS_FEEDS = {
    "tech": [
        "https://technode.com/feed/",
        "https://www.scmp.com/rss/320663/feed",
        "https://www.gizmochina.com/feed/",
    ],
    "ai": [
        "https://techcrunch.com/category/artificial-intelligence/feed/",
        "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",
    ],
}

def load_history():
    if not os.path.exists("history.txt"):
        return set()
    with open("history.txt", "r", encoding="utf-8") as f:
        return {line.strip() for line in f if line.strip()}

def save_history(url):
    with open("history.txt", "a", encoding="utf-8") as f:
        f.write(url + "\n")

def peek_next_episode(topic):
    counter_file = "counter.json"
    counts = {"tech": 0, "ai": 0}
    if os.path.exists(counter_file):
        try:
            with open(counter_file, "r", encoding="utf-8") as f:
                counts = json.load(f)
        except Exception:
            pass
    return counts.get(topic, 0) + 1

def commit_episode(topic, episode_num):
    counter_file = "counter.json"
    counts = {"tech": 0, "ai": 0}
    if os.path.exists(counter_file):
        try:
            with open(counter_file, "r", encoding="utf-8") as f:
                counts = json.load(f)
        except Exception:
            pass
    counts[topic] = episode_num
    with open(counter_file, "w", encoding="utf-8") as f:
        json.dump(counts, f, indent=2)

def extract_image_from_item(item, raw_desc):
    for elem in item.iter():
        tag = elem.tag.split("}")[-1].lower()
        if tag in ("content", "thumbnail", "enclosure"):
            url = elem.attrib.get("url", "")
            if url and any(ext in url.lower() for ext in (".jpg", ".jpeg", ".png", ".webp")):
                return url
    match = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', raw_desc, re.IGNORECASE)
    if match:
        return match.group(1)
    return ""

def fetch_latest_article(topic, history):
    feeds = RSS_FEEDS.get(topic, RSS_FEEDS["tech"])
    headers = {"User-Agent": "Mozilla/5.0"}
    for feed_url in feeds:
        try:
            req = urllib.request.Request(feed_url, headers=headers)
            with urllib.request.urlopen(req, timeout=15) as resp:
                xml_data = resp.read()
            root = ET.fromstring(xml_data)
            for item in root.findall(".//item"):
                title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                raw_desc = (item.findtext("description") or "").strip()
                image_url = extract_image_from_item(item, raw_desc)
                desc = re.sub(r"<[^>]+>", " ", raw_desc)
                if link and link not in history and title:
                    return {
                        "title": title,
                        "link": link,
                        "summary": desc[:1500],
                        "image_url": image_url,
                    }
        except Exception:
            continue
    return None

def get_available_flash_models(client):
    candidates = ["gemini-3.1-flash-lite", "gemini-3.5-flash", "gemini-3.8-flash"]
    try:
        for m in client.models.list():
            name = getattr(m, "name", "")
            if name.startswith("models/"):
                name = name.replace("models/", "", 1)
            if name.startswith("gemini-2."):
                continue
            actions = getattr(m, "supported_actions", []) or []
            if "generateContent" in actions and "gemini" in name and ("flash" in name or "pro" in name):
                if "embedding" not in name and "image" not in name and "tts" not in name and "robotics" not in name:
                    if name not in candidates:
                        candidates.append(name)
    except Exception as e:
        print(f"Gagal mengambil daftar model otomatis: {e}")
    return candidates[:6]

def generate_script(article, topic, episode_num):
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY tidak ditemukan di environment variables.")

    client = genai.Client(api_key=api_key)
    prefix = f"[Tech China #{episode_num:02d}]" if topic == "tech" else f"[AI Gratis #{episode_num:02d}]"
    models_to_try = get_available_flash_models(client)
    print(f"Daftar model yang akan dicoba: {models_to_try}")

    prompt = f"""
Kamu adalah YouTube Growth & SEO Strategist spesialis konten teknologi dan AI viral (YouTube Shorts, Reels, TikTok).
Tugasmu mengubah berita berikut menjadi naskah video pendek berdaya retensi tinggi dengan optimasi CTR & SEO YouTube maksimal.

Data Berita:
Judul: {article['title']}
Ringkasan: {article['summary']}
URL: {article['link']}

Aturan Optimasi Wajib:
1. JUDUL (series_title): Gunakan formula Curiosity Gap + angka/kontras kuat, maksimal 55 karakter setelah prefix "{prefix} ". Hindari clickbait kosong; tonjolkan manfaat atau dampak langsung ke penonton Indonesia.
2. HOOK & RETENTION LOOP (full_script):
   - Kalimat pertama (0-3 detik) wajib langsung memancing rasa penasaran atau menyebut masalah/fakta mengejutkan tanpa basa-basi ("Halo guys", "Selamat datang", dll).
   - Isi narasi padat 45-55 detik (105-125 kata), kalimat pendek-pendek ritmis, mudah dibaca voiceover Indonesia.
   - Kalimat terakhir dibuat sebagai *seamless loop* atau pertanyaan pemicu komentar singkat agar penonton mengulang video atau berkomentar.
3. SEO DESCRIPTION (caption):
   - Kalimat 1-2 mengandung kata kunci pencarian utama secara alami (natural keyword placement).
   - Tambahkan ajakan diskusi 1 baris singkat + 5 hashtag pencarian spesifik (bukan hashtag umum).
4. SEO TAGS (seo_tags): 8-10 kata kunci pencarian YouTube Bahasa Indonesia & Inggris yang relevan dengan topik berita.
5. MONETISASI (shopee_keyword): WAJIB isi 2-3 kata kunci produk fisik nyata di Shopee yang paling relevan dengan konten ini (jika berita gadget isi nama gadgetnya; jika berita AI/software isi perangkat pendukung kerja/HP seperti: mini pc, mic clip on wireless, holder hp meja, powerbank fast charging, lampu monitor). Dilarang kosong.

Kembalikan HANYA JSON valid dengan struktur persis seperti ini:
{{
  "series_title": "{prefix} Judul CTR Tinggi Maksimal 55 Karakter",
  "hook": "Kalimat pembuka 3 detik pertama yang bikin penasaran",
  "full_script": "Narasi lengkap 45-55 detik diawali hook, bahasa santai, ritmis, diakhiri pemicu komentar/loop.",
  "caption": "Deskripsi SEO 2 kalimat kaya kata kunci + pertanyaan pemicu komentar + 5 hashtag relevan",
  "seo_tags": ["tag seo 1", "tag seo 2", "tag seo 3", "tag seo 4", "tag seo 5", "tag seo 6", "tag seo 7", "tag seo 8"],
  "video_keywords": ["english stock video keyword 1", "english stock video keyword 2", "english stock video keyword 3"],
  "shopee_keyword": "2-3 kata kunci produk fisik Shopee",
  "source_url": "{article['link']}"
}}
"""
    last_error = None
    retry_delays = [5, 15]
    for model_name in models_to_try:
        for attempt, delay in enumerate(retry_delays):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(response_mime_type="application/json"),
                )
                data = json.loads(response.text)
                script_text = data.get("full_script") or data.get("script") or ""
                keywords = data.get("video_keywords") or data.get("image_keywords") or ["artificial intelligence technology", "futuristic gadget", "data center server"]
                shopee_kw = (data.get("shopee_keyword") or "").strip() or "gadget unik viral"
                seo_tags = data.get("seo_tags") or ["teknologi", "ai", "shorts", "gadget", "china tech"]

                data["full_script"] = script_text
                data["script"] = script_text
                data["video_keywords"] = keywords
                data["image_keywords"] = keywords
                data["shopee_keyword"] = shopee_kw
                data["seo_tags"] = seo_tags
                data["image_url"] = article.get("image_url", "")
                data["source_url"] = article["link"]
                print(f"Sukses menggunakan model: {model_name} | Shopee keyword: {shopee_kw}")
                return data
            except Exception as e:
                last_error = e
                err_str = str(e)
                print(f"Model {model_name} percobaan {attempt + 1} gagal: {err_str[:160]}")
                if "404" in err_str or "NOT_FOUND" in err_str or "429" in err_str or "RESOURCE_EXHAUSTED" in err_str:
                    break
                time.sleep(delay)

    raise RuntimeError(f"Semua model Gemini gagal merespons. Error terakhir: {last_error}")

if __name__ == "__main__":
    topic = sys.argv[1] if len(sys.argv) > 1 else "tech"
    history = load_history()
    article = fetch_latest_article(topic, history)
    if not article:
        raise RuntimeError(f"Tidak ada artikel baru ditemukan untuk topik: {topic}")

    ep = peek_next_episode(topic)
    script_data = generate_script(article, topic, ep)
    with open("script.json", "w", encoding="utf-8") as f:
        json.dump(script_data, f, ensure_ascii=False, indent=2)
    commit_episode(topic, ep)
    save_history(article["link"])
    print(f"Berhasil membuat naskah: {script_data['series_title']}")