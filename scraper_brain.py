import json
import os
import re
import sys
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

def get_next_episode(topic):
    counter_file = "counter.json"
    counts = {"tech": 0, "ai": 0}
    if os.path.exists(counter_file):
        try:
            with open(counter_file, "r", encoding="utf-8") as f:
                counts = json.load(f)
        except Exception:
            pass
    counts[topic] = counts.get(topic, 0) + 1
    with open(counter_file, "w", encoding="utf-8") as f:
        json.dump(counts, f, indent=2)
    return counts[topic]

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
                desc = (item.findtext("description") or "").strip()
                desc = re.sub(r"<[^>]+>", " ", desc)
                if link and link not in history and title:
                    return {"title": title, "link": link, "summary": desc[:1500]}
        except Exception:
            continue
    return None

def generate_script(article, topic, episode_num):
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY tidak ditemukan di environment variables.")

    client = genai.Client(api_key=api_key)
    prefix = f"[Tech China #{episode_num:02d}]" if topic == "tech" else f"[AI Gratis #{episode_num:02d}]"

    prompt = f"""
Buat naskah video pendek (YouTube Shorts / Reels / TikTok) berbahasa Indonesia yang padat, menarik, dan informatif berdasarkan berita berikut:
Judul: {article['title']}
Ringkasan: {article['summary']}
URL: {article['link']}

Kembalikan HANYA JSON valid dengan struktur persis seperti ini:
{{
  "series_title": "{prefix} Judul Clickbait Singkat Maksimal 55 Karakter",
  "hook": "Kalimat pembuka 3 detik pertama yang bikin penasaran",
  "script": "Narasi lengkap 45-55 detik (sekitar 100-120 kata), bahasa santai, langsung ke inti teknologi/fiturnya tanpa salam pembuka.",
  "caption": "Caption singkat 2 kalimat + 5 hashtag relevan",
  "image_keywords": ["kata kunci visual 1", "kata kunci visual 2", "kata kunci visual 3"],
  "shopee_keyword": "2-3 kata kunci barang fisik terkait di Shopee (misal: mini proyektor 4k, smart ring, powerbank), atau kosongkan jika berita murni software",
  "source_url": "{article['link']}"
}}
"""
    response = client.models.generate_content(
        model="gemini-3.8-flash",
        contents=prompt,
        config=types.GenerateContentConfig(response_mime_type="application/json"),
    )
    data = json.loads(response.text)
    data["source_url"] = article["link"]
    return data

if __name__ == "__main__":
    topic = sys.argv[1] if len(sys.argv) > 1 else "tech"
    history = load_history()
    article = fetch_latest_article(topic, history)
    if not article:
        raise RuntimeError(f"Tidak ada artikel baru ditemukan untuk topik: {topic}")

    ep = get_next_episode(topic)
    script_data = generate_script(article, topic, ep)
    with open("script.json", "w", encoding="utf-8") as f:
        json.dump(script_data, f, ensure_ascii=False, indent=2)
    save_history(article["link"])
    print(f"Berhasil membuat naskah: {script_data['series_title']}")