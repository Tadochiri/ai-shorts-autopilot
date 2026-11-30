import os
import sys
import json
import re
import random
import http.client
import urllib.request
import urllib.parse
import urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta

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
        "https://news.google.com/rss/search?q=China+tech+AI+robotics+when:2d&hl=en-US&gl=US&ceid=US:en"
    ],
    "ai": [
        "https://techcrunch.com/category/artificial-intelligence/feed/",
        "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",
        "https://venturebeat.com/category/ai/feed/",
        "https://news.google.com/rss/search?q=open+source+AI+tool+release+when:2d&hl=en-US&gl=US&ceid=US:en"
    ]
}

def clean_url(raw):
    m = re.search(r"https?://[^\s\]\)]+", raw)
    return m.group(0) if m else raw.strip()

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
        return clean_url(SHOPEE_FALLBACK_LINK)
    encoded_kw = urllib.parse.quote(keyword.strip())
    target_url = f"https://shopee.co.id/search?keyword={encoded_kw}"
    encoded_target = urllib.parse.quote(target_url, safe="")
    return f"https://s.shopee.co.id/an_redir?origin_link={encoded_target}&affiliate_id={SHOPEE_AFFILIATE_ID}&sub_id=shorts_auto"

def extract_og_image(article_url):
    try:
        req = urllib.request.Request(
            clean_url(article_url),
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            html = resp.read().decode("utf-8", errors="ignore")[:60000]
        m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', html, re.I)
        if not m:
            m = re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']', html, re.I)
        if m:
            img = m.group(1).strip()
            if img.startswith("http"):
                return img
    except Exception:
        pass
    return ""

def fetch_rss_articles(topic, history):
    articles = []
    feeds = RSS_FEEDS.get(topic, RSS_FEEDS["ai"])
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

    for raw_feed in feeds:
        feed_url = clean_url(raw_feed)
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
            conn = http.client.HTTPSConnection("api.github.com", timeout=12)
            conn.request("GET", f"/search/repositories?q={q}&sort=stars&order=desc&per_page=8", headers=headers)
            resp = conn.getresponse()
            data = json.loads(resp.read().decode("utf-8"))
            conn.close()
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
5. Output HANYA JSON valid dengan struktur persis berikut:
{{
  "title": "Judul YouTube CTR tinggi maksimal 68 karakter",
  "hook": "Kalimat pembuka 1 kalimat tajam",
  "full_script": "Narasi lengkap voiceover 75-95 kata mengalir alami tanpa simbol aneh, tanda kutip ganda, atau emoji",
  "description_summary": "Ringkasan deskripsi YouTube 2-3 kalimat menarik dengan kata kunci SEO",
  "video_keywords": ["keyword inggris 1", "keyword inggris 2", "keyword inggris 3", "keyword inggris 4"],
  "shopee_keyword": "kata kunci produk gadget relevan di shopee",
  "shopee_cta": "Kalimat ajakan singkat 1 baris untuk cek gadget di komentar",
  "hashtags": ["#AI", "#Teknologi", "#Shorts", "#BeritaTeknologi", "#Inovasi"],
  "tags": ["ai", "teknologi", "shorts", "beritaai", "gadget", "inovasi"]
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

def https_request_json(hostname, method, path, headers, payload_dict=None):
    conn = http.client.HTTPSConnection(hostname, timeout=45)
    body = json.dumps(payload_dict).encode("utf-8") if payload_dict is not None else None
    conn.request(method, path, body=body, headers=headers)
    resp = conn.getresponse()
    raw = resp.read().decode("utf-8", errors="ignore")
    status = resp.status
    conn.close()
    if status >= 400:
        raise RuntimeError(f"HTTP {status}: {raw[:240]}")
    return json.loads(raw)

def discover_gemini_models(encoded_key):
    default_models = [
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-3.5-flash",
        "gemini-3.6-flash",
        "gemini-3.8-flash"
    ]
    try:
        data = https_request_json(
            "generativelanguage.googleapis.com",
            "GET",
            f"/v1beta/models?key={encoded_key}",
            {"Content-Type": "application/json"}
        )
        discovered = []
        for m in data.get("models", []):
            methods = m.get("supportedGenerationMethods", [])
            name = m.get("name", "").replace("models/", "")
            if "generateContent" in methods and "flash" in name and not any(x in name for x in ("embedding", "tts", "image")):
                discovered.append(name)
        if discovered:
            prioritized = [m for m in default_models if m in discovered]
            others = [m for m in discovered if m not in prioritized]
            return prioritized + others[:4]
    except Exception as e:
        print(f"Auto-discover Gemini models dilewati: {e}")
    return default_models

def call_gemini_api(prompt, gemini_key):
    if not gemini_key:
        raise RuntimeError("GEMINI_API_KEY kosong.")

    encoded_key = urllib.parse.quote(gemini_key.strip(), safe="")
    models = discover_gemini_models(encoded_key)
    print(f"Model Gemini yang siap dicoba: {models}")

    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.7,
            "maxOutputTokens": 2048,
            "responseMimeType": "application/json"
        }
    }

    last_err = None
    for model in models:
        path = f"/v1beta/models/{model}:generateContent?key={encoded_key}"
        try:
            data = https_request_json("generativelanguage.googleapis.com", "POST", path, {"Content-Type": "application/json"}, payload)
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            return extract_json_object(text)
        except Exception as e:
            last_err = str(e)
            print(f"Gemini ({model}) gagal: {last_err}")
    raise RuntimeError(f"Gemini gagal: {last_err}")

def discover_groq_models(groq_key):
    headers = {
        "Authorization": f"Bearer {groq_key.strip()}",
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0"
    }
    try:
        data = https_request_json("api.groq.com", "GET", "/openai/v1/models", headers)
        models = [
            m.get("id", "") for m in data.get("data", [])
            if m.get("id") and not any(x in m.get("id", "") for x in ("whisper", "guard", "tts", "vision", "embed"))
        ]
        preferred = [m for m in models if any(k in m for k in ("llama-3.3", "llama-3.1", "llama-4", "qwen", "gpt-oss"))]
        return preferred + [m for m in models if m not in preferred]
    except Exception as e:
        print(f"Auto-discover Groq models dilewati: {e}")
    return ["llama-3.1-8b-instant", "qwen/qwen3-32b", "meta-llama/llama-4-scout-17b-16e-instruct"]

def call_groq_api(prompt, groq_key):
    if not groq_key:
        raise RuntimeError("GROQ_API_KEY kosong.")

    headers = {
        "Authorization": f"Bearer {groq_key.strip()}",
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0"
    }
    models = discover_groq_models(groq_key)
    print(f"Model Groq yang siap dicoba: {models[:5]}")

    last_err = None
    for model in models[:5]:
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": "Kamu adalah asisten pembuat skrip video pendek yang selalu membalas dalam format JSON valid."},
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.7,
            "max_tokens": 1500,
            "response_format": {"type": "json_object"}
        }
        try:
            data = https_request_json("api.groq.com", "POST", "/openai/v1/chat/completions", headers, payload)
            text = data["choices"][0]["message"]["content"]
            return extract_json_object(text)
        except Exception as e:
            last_err = str(e)
            print(f"Groq ({model}) gagal: {last_err}")
    raise RuntimeError(f"Groq gagal: {last_err}")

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
            print("Mencoba fallback ke Groq API...")
            result = call_groq_api(prompt, groq_key)
            print("Berhasil memakai Groq API.")
            return result
        except Exception as e:
            last_error = e
            print(f"Fallback Groq gagal: {e}")

    raise RuntimeError(f"Semua model AI gagal merespons. Error terakhir: {last_error}")

def main():
    topic = sys.argv[1].lower().strip() if len(sys.argv) > 1 else "ai"
    if topic not in ("tech", "ai"):
        topic = "ai"

    history = load_history()
    article = pick_best_source(topic, history)
    ep = get_and_increment_counter(topic)

    print(f"Sumber terpilih [{topic.upper()} #{ep}]: {article['title']}")
    ai_data = generate_script(article, topic, ep)

    narration = (ai_data.get("full_script") or ai_data.get("script") or "").strip()
    vid_kws = ai_data.get("video_keywords") or ai_data.get("visual_keywords") or ai_data.get("keywords") or ["artificial intelligence", "technology"]
    shopee_kw = ai_data.get("shopee_keyword", "gadget unik")
    shopee_link = build_shopee_affiliate_link(shopee_kw)
    og_img = extract_og_image(article["url"])

    raw_hashtags = ai_data.get("hashtags") or ["#AI", "#Teknologi", "#Shorts", "#BeritaTeknologi", "#Inovasi"]
    clean_hashtags = [h if h.startswith("#") else f"#{h}" for h in raw_hashtags]
    hashtag_line = " ".join(clean_hashtags[:6])

    desc_summary = (ai_data.get("description_summary") or narration[:220]).strip()
    full_description = (
        f"{desc_summary}\n\n"
        f"Sumber Berita: {article['title']}\n"
        f"Rekomendasi Gadget Pilihan ({shopee_kw}): {shopee_link}\n\n"
        f"Jangan lupa Subscribe untuk update AI & Teknologi terbaru setiap hari!\n\n"
        f"{hashtag_line}"
    )

    final_payload = {
        "topic": topic,
        "episode": ep,
        "source_title": article["title"],
        "source_url": article["url"],
        "source_type": article["source_type"],
        "image_url": og_img,
        "title": ai_data.get("title", article["title"][:68]),
        "hook": ai_data.get("hook", ""),
        "full_script": narration,
        "script": narration,
        "description": full_description,
        "hashtags": clean_hashtags,
        "video_keywords": vid_kws,
        "visual_keywords": vid_kws,
        "keywords": vid_kws,
        "shopee_keyword": shopee_kw,
        "shopee_link": shopee_link,
        "shopee_cta": ai_data.get("shopee_cta", "Cek rekomendasi gadget pilihan di sini:"),
        "tags": ai_data.get("tags", ["ai", "teknologi", "shorts", "beritaai", "gadget"])
    }

    with open(OUTPUT_SCRIPT_FILE, "w", encoding="utf-8") as f:
        json.dump(final_payload, f, indent=2, ensure_ascii=False)

    save_history(article["url"])
    print(f"Skrip berhasil disimpan ke {OUTPUT_SCRIPT_FILE}: {final_payload['title']}")

if __name__ == "__main__":
    main()