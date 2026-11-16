import os
import json
import pickle
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]

def get_authenticated_service():
    creds = None
    if os.path.exists("token.pickle"):
        with open("token.pickle", "rb") as token:
            creds = pickle.load(token)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists("client_secrets.json"):
                raise FileNotFoundError("File client_secrets.json tidak ditemukan di folder proyek.")
            flow = InstalledAppFlow.from_client_secrets_file("client_secrets.json", SCOPES)
            creds = flow.run_local_server(port=0)
        with open("token.pickle", "wb") as token:
            pickle.dump(creds, token)
    return build("youtube", "v3", credentials=creds)

def upload_video(file_path, title, description):
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Video {file_path} tidak ditemukan.")
    youtube = get_authenticated_service()
    clean_title = title.strip()[:88] + " #Shorts"
    body = {
        "snippet": {
            "title": clean_title,
            "description": description,
            "tags": ["AI", "Teknologi", "ChinaTech", "AITools", "Shorts"],
            "categoryId": "28"
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False
        }
    }
    media = MediaFileUpload(file_path, chunksize=-1, resumable=True, mimetype="video/mp4")
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = request.execute()
    print(f"Berhasil upload ke YouTube! Video ID: {response['id']}")
    print(f"Link: https://youtube.com/shorts/{response['id']}")

if __name__ == "__main__":
    with open("script.json", "r", encoding="utf-8") as f:
        data = json.load(f)
    title = data.get("series_title", data["hook"])
    desc = f"{data['caption']}\n\nSumber & Link: {data['source_url']}"
    upload_video("final_output.mp4", title, desc)