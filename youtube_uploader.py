import json
import os
import pickle
import urllib.parse
from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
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

def upload_video(file_path, title, description, tags=None, category_id="28", privacy_status="public"):
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File video tidak ditemukan: {file_path}")

    default_tags = ["teknologi", "ai", "shorts", "gadget", "china tech", "berita teknologi"]
    final_tags = []
    for t in (tags or []) + default_tags:
        clean_t = str(t).strip()
        if clean_t and clean_t.lower() not in [x.lower() for x in final_tags]:
            final_tags.append(clean_t)

    youtube = get_authenticated_service()
    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:5000],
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
    print(f"Upload berhasil! Video ID: {response.get('id')}")
    return response.get("id")

if __name__ == "__main__":
    with open("script.json", "r", encoding="utf-8") as f:
        data = json.load(f)

    title = data.get("series_title", data.get("hook", "Tech & AI Update"))
    keyword = (data.get("shopee_keyword") or "").strip()
    seo_tags = data.get("seo_tags", [])

    if keyword:
        encoded_kw = urllib.parse.quote(keyword)
        target_url = urllib.parse.quote(f"https://shopee.co.id/search?keyword={encoded_kw}", safe="")
        aff_link = (
            f"https://s.shopee.co.id/an_redir?origin_link={target_url}"
            f"&affiliate_id={SHOPEE_AFFILIATE_ID}&sub_id=ytshorts"
        )
        affiliate_block = f"\n\nRekomendasi Gadget ({keyword}) di Shopee:\n{aff_link}"
    else:
        affiliate_block = f"\n\nPromo Gadget & Elektronik di Shopee:\n{FALLBACK_SHOPEE_LINK}"

    desc = f"{data.get('caption', '')}{affiliate_block}\n\nSumber Berita: {data.get('source_url', '')}"
    upload_video("final_output.mp4", title, desc, tags=seo_tags)