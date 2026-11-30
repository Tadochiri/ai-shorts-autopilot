import os
import sys
import json
import re
import time
import random
import urllib.request
import urllib.parse
import urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta

# ==========================================
# KONFIGURASI UTAMA & AFFILIATE
# ==========================================
SHOPEE_AFFILIATE_ID = "11306282099"
SHOPEE_FALLBACK_LINK = "https://s.shopee.co.id/7KybqAzX0C"

HISTORY_FILE = "history.txt"
COUNTER_FILE = "counter.json"
OUTPUT_SCRIPT_FILE = "script.json"

RSS_FEEDS = {
    "tech": [
        "https://www.scmp.com/rss/320663/feed",
        "https://technode.com/feed/",
        "https://pandaily.com/feed/",
        "https://36kr.com/feed",
        "https://news.google.com/rss/search?q=China+tech+AI+robotics+when:2d&hl=en-US&gl=US&ceid=US:en"
    ],
    "ai": [
        "https://techcrunch.com/category/artificial-intelligence/feed/",
        "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",
        "https://venturebeat.com/category/ai/feed/",
        "https://news.google.com/rss/search?q=open+source+AI+tool+release+when:2d&hl=en-US&gl=US&ceid=US:en"
    ]
}

# ==========================================
# HELPER FILE & STATE
# ==========================================
def load_history():
    if not os.path.exists(HISTORY_FILE):
        return set()
    with open(HISTORY_FILE, "r", encoding="utf-8") as f:
        return set(line.strip() for line in f if line.strip())

def save_history(url):
    with open(HISTORY_FILE, "a", encoding="utf-8") as f:
        f.write(url.strip() + "\n")

def get_and_increment_counter(topic):
    data = {"tech": 1, "ai": 1}
    if os.path.exists(COUNTER_FILE):
        try:
            with open(COUNTER_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            pass
    ep = data.get(topic, 1)
    data[topic] = ep + 1
    with open(COUNTER_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    return ep

def build_shopee_affiliate_link(keyword):
    if not keyword or not keyword.strip():
        return SHOPEE_FALLBACK_LINK
    encoded_kw = urllib.parse.quote(keyword.strip())
    target_url = f"https://shopee.co.id/search?keyword={encoded_kw}"
    encoded_target = urllib.parse.quote(target_url, safe="")
    return f"https://s.shopee.co.id/an_redir?origin_link={encoded_target}&affiliate_id={SHOPEE_AFFILIATE_ID}&sub_id=shorts_auto"

# ==========================================
# PENGAMBIL BERITA RSS & GITHUB TRENDING REPO
# ==========================================
def fetch_rss_articles(topic, history):
    articles = []
    feeds = RSS_FEEDS.get(topic, RSS_FEEDS["ai"])
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

    for feed_url in feeds:
        try:
            req = urllib.request.Request(feed_url, headers=headers)
            with urllib.request.urlopen(req, timeout=12) as resp:
                xml_data = resp.read()
            root = ET.fromstring(xml_data)
            for item in root.findall(".//item")[:8]:
                title_el = item.find("title")
                link_el = item.find("link")
                desc_el = item.find("description")
                if title_el is None or link_el is None:
                    continue
                title = (title_el.text or "").strip()
                link = (link_el.text or "").strip()
                desc = re.sub(r"<[^>]+>", "", (desc_el.text or "")).strip()[:500]
                if link and link not in history and len(title) > 15:
                    articles.append({
                        "title": title,
                        "url": link,
                        "summary": desc or title,
                        "source_type": "news"
                    })
        except Exception as e:
            print(f"Skip feed {feed_url}: {e}")
    return articles

def fetch_github_trending_repos(history):
    repos = []
    since_date = (datetime.utcnow() - timedelta(days=14)).strftime("%Y-%m-%d")
    queries = [
        f"topic:ai+created:>{since_date}",
        f"topic:llm+created:>{since_date}",
        f"ai+agent+skill+created:>{since_date}"
    ]
    headers = {
        "User-Agent": "Mozilla/5.0",
        "Accept": "application/vnd.github+json"
    }
    for q in queries:
        try:
            url = f"https://api.github.com/search/repositories?q={q}&sort=stars&order=desc&per_page=8"
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            for item in data.get("items", []):
                html_url = item.get("html_url", "")
                if not html_url or html_url in history:
                    continue
                name = item.get("full_name", "")
                desc = item.get("description") or "Open-source AI repository"
                stars = item.get("stargazers_count", 0)
                lang = item.get("language") or "Python"
                repos.append({
                    "title": f"GitHub Open-Source Baru: {name} ({stars} Stars)",
                    "url": html_url,
                    "summary": f"Repository open-source {name} berbasis {lang} dengan {stars} bintang. Deskripsi: {desc}",
                    "source_type": "github"
                })
        except Exception as e:
            print(f"Skip GitHub search {q}: {e}")
    return repos

def pick_best_source(topic, history):
    if topic == "ai":
        candidates = fetch_rss_articles("ai", history)
        if not candidates or random.random() < 0.45:
            gh_repos = fetch_github_trending_repos(history)
            if gh_repos:
                candidates = gh_repos + candidates
    else:
        candidates = fetch_rss_articles("tech", history)
        if not candidates:
            candidates = fetch_rss_articles("ai", history) + fetch_github_trending_repos(history)

    if not candidates:
        raise RuntimeError("Tidak ada artikel berita atau repository GitHub baru yang belum pernah dipakai.")
    return candidates[0]

# ==========================================
# PEMANGGIL AI (GEMINI AUTO-DISCOVERY + GROQ)
# ==========================================
def build_prompt(article, topic):
    angle = "teknologi China terbaru" if topic == "tech" else "perkembangan AI & tool open-source GitHub"
    return f"""Kamu adalah penulis skrip YouTube Shorts / Reels / TikTok viral berbahasa Indonesia tentang {angle}.
Buat skrip video pendek berdurasi 35-45 detik berdasarkan sumber berikut:

JUDUL SUMBER: {article['title']}
RINGKASAN: {article['summary']}
TIPE SUMBER: {article['source_type']}

ATURAN WAJIB:
1. Hook 3 detik pertama harus memicu rasa penasaran tinggi (tanpa basa-basi sapaan seperti "Halo guys").
2. Bahasa Indonesia lugas, padat, informatif, mudah dipahami penonton umum.
3. Judul YouTube wajib memancing klik (high CTR), mengandung kata kunci SEO, maksimal 68 karakter, DILARANG memakai nomor seri kurung siku seperti [Ep. 1] atau #1.
4. Sertakan kata kunci produk fisik relevan yang dijual di Shopee Indonesia (contoh: "mini pc", "webcam hd", "microphone clip on", "keyboard mechanical", "powerbank fast charging") untuk rekomendasi gadget di komentar.
5. Output HANYA JSON valid tanpa markdown ```json atau teks tambahan apa pun dengan struktur persis berikut:
{{
  "title": "Judul YouTube CTR tinggi maksimal 68 karakter",
  "hook": "Kalimat pembuka 1 kalimat tajam",
  "script": "Narasi lengkap voiceover 75-95 kata mengalir alami tanpa simbol aneh atau emoji",
  "visual_keywords": ["keyword inggris 1", "keyword inggris 2", "keyword inggris 3", "keyword inggris 4"],
  "shopee_keyword": "kata kunci produk gadget relevan di shopee",
  "shopee_cta": "Kalimat ajakan singkat 1 baris untuk cek gadget di komentar",
  "tags": ["ai", "teknologi", "shorts", "beritaai", "gadget"]
}}"""

def extract_json_object(raw_text):
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1:
        cleaned = cleaned[start:end + 1]
    return json.loads(cleaned)

def call_gemini_api(prompt, gemini_key):
    if not gemini_key:
        raise RuntimeError("GEMINI_API_KEY kosong.")

    # Deteksi tipe key: Vertex Express (AQ....) vs Google AI Studio (AIza...)
    if gemini_key.startswith("AQ."):
        models = ["gemini-2.5-flash", "gemini-2.0-flash"]
        base_urls = [
            "[https://aiplatform.googleapis.com/v1/publishers/google/models/](https://aiplatform.googleapis.com/v1/publishers/google/models/){model}:generateContent?key={key}",
            "[https://generativelanguage.googleapis.com/v1beta/models/](https://generativelanguage.googleapis.com/v1beta/models/){model}:generateContent?key={key}"
        ]
    else:
        models = ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-2.0-flash-lite"]
        base_urls = [
            "[https://generativelanguage.googleapis.com/v1beta/models/](https://generativelanguage.googleapis.com/v1beta/models/){model}:generateContent?key={key}"
        ]

    payload = json.dumps({
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.7, "maxOutputTokens": 900}
    }).encode("utf-8")

    last_err = None
    for url_tpl in base_urls:
        for model in models:
            url = url_tpl.format(model=model, key=urllib.parse.quote(gemini_key, safe=""))
            try:
                req = urllib.request.Request(
                    url,
                    data=payload,
                    headers={"Content-Type": "application/json"},
                    method="POST"
                )
                with urllib.request.urlopen(req, timeout=25) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                text = data["candidates"][0]["content"]["parts"][0]["text"]
                return extract_json_object(text)
            except urllib.error.HTTPError as e:
                body = e.read().decode("utf-8", errors="ignore")[:200]
                last_err = f"HTTP {e.code}: {body}"
                print(f"Gemini ({model}) gagal: {last_err}")
                if e.code in (401, 403):
                    break
            except Exception as e:
                last_err = str(e)
                print(f"Gemini ({model}) error: {last_err}")
    raise RuntimeError(f"Gemini gagal: {last_err}")

def call_groq_api(prompt, groq_key):
    if not groq_key:
        raise RuntimeError("GROQ_API_KEY kosong.")

    url = "[https://api.groq.com/openai/v1/chat/completions](https://api.groq.com/openai/v1/chat/completions)"
    payload = json.dumps({
        "model": "llama-3.3-70b-versatile",
        "messages": [
            {"role": "system", "content": "Kamu adalah asisten pembuat skrip video pendek yang selalu membalas dalam format JSON valid."},
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.7,
        "max_tokens": 900,
        "response_format": {"type": "json_object"}
    }).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Authorization": f"Bearer {groq_key.strip()}",
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0"
        },
        method="POST"
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    text = data["choices"][0]["message"]["content"]
    return extract_json_object(text)

def generate_script(article, topic, ep):
    prompt = build_prompt(article, topic)
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    groq_key = os.environ.get("GROQ_API_KEY", "").strip()
    last_error = None

    if gemini_key:
        try:
            print("Mencoba generate skrip via Gemini API...")
            result = call_gemini_api(prompt, gemini_key)
            print("Berhasil memakai Gemini API.")
            return result
        except Exception as e:
            last_error = e
            print(f"Beralih ke fallback Groq karena: {e}")

    if groq_key:
        try:
            print("Mencoba fallback ke Groq API (llama-3.3-70b-versatile)...")
            result = call_groq_api(prompt, groq_key)
            print("Berhasil memakai Groq API.")
            return result
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="ignore")[:250]
            last_error = f"Groq HTTP {e.code}: {body}"
            print(last_error)
        except Exception as e:
            last_error = e
            print(f"Fallback Groq gagal: {e}")

    raise RuntimeError(f"Semua model AI gagal merespons. Error terakhir: {last_error}")

# ==========================================
# MAIN PIPELINE
# ==========================================
def main():
    topic = sys.argv[1].lower().strip() if len(sys.argv) > 1 else "ai"
    if topic not in ("tech", "ai"):
        topic = "ai"

    history = load_history()
    article = pick_best_source(topic, history)
    ep = get_and_increment_counter(topic)

    print(f"Sumber terpilih [{topic.upper()} #{ep}]: {article['title']}")
    ai_data = generate_script(article, topic, ep)

    shopee_kw = ai_data.get("shopee_keyword", "gadget unik")
    shopee_link = build_shopee_affiliate_link(shopee_kw)

    final_payload = {
        "topic": topic,
        "episode": ep,
        "source_title": article["title"],
        "source_url": article["url"],
        "source_type": article["source_type"],
        "title": ai_data.get("title", article["title"][:68]),
        "hook": ai_data.get("hook", ""),
        "script": ai_data.get("script", ""),
        "visual_keywords": ai_data.get("visual_keywords", ["artificial intelligence", "technology"]),
        "shopee_keyword": shopee_kw,
        "shopee_link": shopee_link,
        "shopee_cta": ai_data.get("shopee_cta", "Cek rekomendasi gadget pilihan di sini:"),
        "tags": ai_data.get("tags", ["ai", "teknologi", "shorts"])
    }

    with open(OUTPUT_SCRIPT_FILE, "w", encoding="utf-8") as f:
        json.dump(final_payload, f, indent=2, ensure_ascii=False)

    save_history(article["url"])
    print(f"Skrip berhasil disimpan ke {OUTPUT_SCRIPT_FILE}: {final_payload['title']}")

if __name__ == "__main__":
    main()