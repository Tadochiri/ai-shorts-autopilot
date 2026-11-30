import json
import os
import pickle
import urllib.parse
from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]
SHOPEE_AFFILIATE_ID = "11306282099"
FALLBACK_SHOPEE_LINK = "https://s.shopee.co.id/7KybqAzX0C"

def get_authenticated_service():
    creds = None
    if os.path.exists("token.pickle"):
        with open("token.pickle", "rb") as token:
            creds = pickle.load(token)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists("client_secret.json"):
                raise FileNotFoundError("client_secret.json tidak ditemukan.")
            flow = InstalledAppFlow.from_client_secrets_file("client_secret.json", SCOPES)
            creds = flow.run_local_server(port=0)
        with open("token.pickle", "wb") as token:
            pickle.dump(creds, token)

    return build("youtube", "v3", credentials=creds)

def post_first_comment(youtube, video_id, comment_text):
    try:
        body = {
            "snippet": {
                "videoId": video_id,
                "topLevelComment": {
                    "snippet": {
                        "textOriginal": comment_text[:9500]
                    }
                }
            }
        }
        youtube.commentThreads().insert(part="snippet", body=body).execute()
        print("Berhasil memposting komentar pertama berisi sumber & info gadget!")
        return True
    except Exception as e:
        print(f"Gagal memposting komentar otomatis: {e}")
        return False

def upload_video(file_path, title, clean_description, comment_text, tags=None, category_id="28", privacy_status="public"):
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File video tidak ditemukan: {file_path}")

    default_tags = ["teknologi", "ai", "shorts", "gadget", "open source", "aplikasi ringan"]
    final_tags = []
    for t in (tags or []) + default_tags:
        clean_t = str(t).strip().lstrip("#")
        if clean_t and clean_t.lower() not in [x.lower() for x in final_tags]:
            final_tags.append(clean_t)

    youtube = get_authenticated_service()
    body = {
        "snippet": {
            "title": title[:100],
            "description": clean_description[:5000],
            "tags": final_tags[:15],
            "categoryId": category_id,
        },
        "status": {
            "privacyStatus": privacy_status,
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(file_path, chunksize=-1, resumable=True, mimetype="video/mp4")
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    while response is None:
        status, response = request.next_chunk()
    video_id = response.get("id")
    print(f"Upload berhasil! Video ID: {video_id}")

    comment_ok = post_first_comment(youtube, video_id, comment_text)
    if not comment_ok:
        fallback_desc = f"{clean_description}\n\n{comment_text}"[:5000]
        youtube.videos().update(
            part="snippet",
            body={
                "id": video_id,
                "snippet": {
                    "title": title[:100],
                    "description": fallback_desc,
                    "tags": final_tags[:15],
                    "categoryId": category_id,
                },
            },
        ).execute()
        print("Info sumber & gadget ditambahkan ke deskripsi sebagai fallback.")

    return video_id

if __name__ == "__main__":
    with open("script.json", "r", encoding="utf-8") as f:
        data = json.load(f)

    title = (data.get("title") or data.get("series_title") or data.get("hook") or "Tech & AI Update").strip()
    keyword = (data.get("shopee_keyword") or "").strip()
    seo_tags = data.get("tags") or data.get("seo_tags") or []
    source_url = (data.get("source_url") or "").strip()
    source_title = (data.get("source_title") or "").strip()
    hashtags = data.get("hashtags") or ["#AI", "#Teknologi", "#Shorts", "#BeritaTeknologi", "#Inovasi"]
    hashtag_str = " ".join([h if h.startswith("#") else f"#{h}" for h in hashtags[:6]])

    if keyword:
        encoded_kw = urllib.parse.quote(keyword)
        target_url = urllib.parse.quote(f"https://shopee.co.id/search?keyword={encoded_kw}", safe="")
        aff_link = (
            data.get("shopee_link")
            or f"https://s.shopee.co.id/an_redir?origin_link={target_url}&affiliate_id={SHOPEE_AFFILIATE_ID}&sub_id=ytshorts"
        )
        affiliate_line = (
            f"Rekomendasi gadget terkait ({keyword}) — cek klik langsung di link Bio Profil @aislopgenz "
            f"atau salin tautan berikut:\n{aff_link}"
        )
    else:
        affiliate_line = f"Rekomendasi gadget pilihan — cek klik langsung di Bio Profil @aislopgenz:\n{FALLBACK_SHOPEE_LINK}"

    clean_desc = (data.get("description") or data.get("caption") or "").strip()
    if not clean_desc:
        narration = (data.get("full_script") or data.get("script") or "").strip()
        clean_desc = (
            f"{narration}\n\n"
            f"Sumber: {source_title}\n"
            f"{affiliate_line}\n\n"
            f"Subscribe untuk update AI & Teknologi terbaru setiap hari!\n\n"
            f"{hashtag_str}"
        )

    comment_parts = []
    if source_url:
        comment_parts.append(f"Sumber artikel / repository:\n{source_url}")
    comment_parts.append(affiliate_line)
    comment_text = "\n\n".join(comment_parts)

    upload_video("final_output.mp4", title, clean_desc, comment_text, tags=seo_tags)