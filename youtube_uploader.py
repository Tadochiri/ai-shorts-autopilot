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
        print("Berhasil memposting komentar pertama berisi link sumber & Shopee Affiliate!")
        return True
    except Exception as e:
        print(f"Gagal memposting komentar otomatis (perlu re-auth scope youtube.force-ssl): {e}")
        return False

def upload_video(file_path, title, clean_description, comment_text, tags=None, category_id="28", privacy_status="public"):
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File video tidak ditemukan: {file_path}")

    default_tags = ["teknologi", "ai", "shorts", "gadget", "open source", "aplikasi ringan"]
    final_tags = []
    for t in (tags or []) + default_tags:
        clean_t = str(t).strip()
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
        print("Link sumber & affiliate ditambahkan ke deskripsi sebagai fallback.")

    return video_id

if __name__ == "__main__":
    with open("script.json", "r", encoding="utf-8") as f:
        data = json.load(f)

    title = data.get("series_title", data.get("hook", "Tech & AI Update"))
    keyword = (data.get("shopee_keyword") or "").strip()
    seo_tags = data.get("seo_tags", [])
    source_url = (data.get("source_url") or "").strip()

    if keyword:
        encoded_kw = urllib.parse.quote(keyword)
        target_url = urllib.parse.quote(f"https://shopee.co.id/search?keyword={encoded_kw}", safe="")
        aff_link = (
            f"https://s.shopee.co.id/an_redir?origin_link={target_url}"
            f"&affiliate_id={SHOPEE_AFFILIATE_ID}&sub_id=ytshorts"
        )
        affiliate_line = f"Rekomendasi alat/gadget terkait ({keyword}):\n{aff_link}"
    else:
        affiliate_line = f"Promo gadget & perlengkapan setup:\n{FALLBACK_SHOPEE_LINK}"

    comment_parts = []
    if source_url:
        comment_parts.append(f"Cek langsung sumber berita / repository terkait di sini:\n{source_url}")
    comment_parts.append(affiliate_line)
    comment_text = "\n\n".join(comment_parts)

    clean_desc = data.get("caption", "")
    upload_video("final_output.mp4", title, clean_desc, comment_text, tags=seo_tags)