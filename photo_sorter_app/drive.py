"""OAuth Drive client; streaming downloads and resumable chunk uploads."""
from pathlib import Path
import json
import re
from domain import checkpoint

APP_DIR = Path(__file__).resolve().parent
# Arbitrary existing folders entered by ID require full Drive access.
SCOPES = ['https://www.googleapis.com/auth/drive']
CHUNK_SIZE = 8 * 1024 * 1024


def folder_id(value):
    value = value.strip()
    match = re.search(r'/folders/([\w-]+)|[?&]id=([\w-]+)', value)
    result = next((x for x in match.groups() if x), '') if match else value
    if not re.fullmatch(r'[A-Za-z0-9_-]{10,}', result):
        raise ValueError('Geçerli bir Drive klasör bağlantısı veya Folder ID girin.')
    return result


class DriveClient:
    def __init__(self, service):
        self.service = service

    @classmethod
    def connect(cls, interactive=False):
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.auth.transport.requests import Request
        from google.auth.exceptions import RefreshError
        from googleapiclient.discovery import build
        import google_auth_httplib2
        import httplib2
        token = APP_DIR / 'token.json'
        creds = None
        if token.exists():
            try:
                data = json.loads(token.read_text(encoding='utf-8'))
                # Do not relabel an old read-only token with wider scopes.
                if set(SCOPES).issubset(set(data.get('scopes', []))):
                    creds = Credentials.from_authorized_user_info(data)
            except (ValueError, KeyError):
                pass
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except RefreshError:
                creds = None
        if not creds or not creds.valid:
            if not interactive:
                raise RuntimeError('Google Drive bağlantısını kurun veya yeniden yetkilendirin.')
            credentials = APP_DIR / 'credentials.json'
            if not credentials.is_file():
                raise FileNotFoundError('Uygulama klasörüne credentials.json dosyasını ekleyin.')
            creds = InstalledAppFlow.from_client_secrets_file(str(credentials), SCOPES).run_local_server(port=0, timeout_seconds=180)
        if not creds.has_scopes(SCOPES):
            raise RuntimeError('Drive okuma/yazma izni verilmedi.')
        temporary = token.with_suffix('.json.tmp')
        temporary.write_text(creds.to_json(), encoding='utf-8')
        temporary.replace(token)
        http = google_auth_httplib2.AuthorizedHttp(creds, http=httplib2.Http(timeout=30))
        return cls(build('drive', 'v3', http=http, cache_discovery=False))

    def check_folder(self, ident, writable=False):
        data = self.service.files().get(fileId=ident, fields='id,mimeType,trashed,capabilities(canAddChildren)', supportsAllDrives=True).execute(num_retries=3)
        if data.get('trashed') or data.get('mimeType') != 'application/vnd.google-apps.folder':
            raise ValueError('Drive hedefi mevcut bir klasör olmalıdır.')
        if writable and not data.get('capabilities', {}).get('canAddChildren'):
            raise PermissionError('Bu Drive klasörüne dosya ekleme izniniz yok.')

    def list_media(self, ident, stop):
        result, page = [], None
        while True:
            checkpoint(stop)
            data = self.service.files().list(q=f"'{ident}' in parents and trashed=false and (mimeType contains 'image/' or mimeType contains 'video/')", fields='nextPageToken,files(id,name,mimeType)', pageToken=page, pageSize=1000, supportsAllDrives=True, includeItemsFromAllDrives=True).execute(num_retries=3)
            result.extend(data.get('files', []))
            page = data.get('nextPageToken')
            if not page:
                return result

    def download(self, ident, destination, stop, progress):
        from googleapiclient.http import MediaIoBaseDownload
        with open(destination, 'wb') as output:
            download = MediaIoBaseDownload(output, self.service.files().get_media(fileId=ident, supportsAllDrives=True), chunksize=CHUNK_SIZE)
            done = False
            while not done:
                checkpoint(stop)
                status, done = download.next_chunk(num_retries=3)
                if status:
                    progress(status.progress())

    def upload(self, source, name, parent, stop, progress):
        from googleapiclient.http import MediaFileUpload
        import mimetypes
        media = MediaFileUpload(str(source), mimetype=mimetypes.guess_type(name)[0] or 'application/octet-stream', chunksize=CHUNK_SIZE, resumable=True)
        try:
            request = self.service.files().create(body={'name': name, 'parents': [parent]}, media_body=media, fields='id', supportsAllDrives=True)
            response = None
            while response is None:
                checkpoint(stop)
                status, response = request.next_chunk(num_retries=3)
                if status:
                    progress(status.progress())
            progress(1.)
            return response['id']
        finally:
            media.stream().close()
