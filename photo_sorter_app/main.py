"""FaceFlow Studio entry point with diagnostics and persistent crash reports."""
from pathlib import Path
import importlib
import logging
from logging.handlers import RotatingFileHandler
import os
import sys

APP_DIR = Path(__file__).resolve().parent
PROJECT_DIR = APP_DIR.parent
DEPENDENCIES = {
    'customtkinter': 'customtkinter', 'PIL': 'Pillow', 'pillow_heif': 'pillow-heif', 'numpy': 'numpy',
    'cv2': 'opencv-python', 'onnxruntime': 'onnxruntime', 'insightface': 'insightface',
    'googleapiclient.discovery': 'google-api-python-client',
    'google_auth_oauthlib.flow': 'google-auth-oauthlib',
    'google_auth_httplib2': 'google-auth-httplib2',
}


def configure_logging():
    folder = Path(os.environ.get('LOCALAPPDATA', str(PROJECT_DIR))) / 'FaceFlowStudio' / 'logs'
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / 'application.log'
    logging.basicConfig(level=logging.INFO, handlers=[
        RotatingFileHandler(path, maxBytes=2_000_000, backupCount=2, encoding='utf-8'),
        logging.StreamHandler(),
    ], format='%(asctime)s %(levelname)s %(message)s')
    return path


def check_dependencies():
    failures = []
    for module, package in DEPENDENCIES.items():
        try:
            importlib.import_module(module)
        except Exception as exc:
            failures.append(f'{package}: {type(exc).__name__}: {exc}')
    if failures:
        raise RuntimeError('Eksik veya bozuk kütüphaneler:\n' + '\n'.join(failures) +
                           '\n\nProje ana klasöründeki KUR.bat dosyasını çalıştırın.')


def main():
    log_path = configure_logging()
    try:
        if sys.version_info < (3, 10):
            raise RuntimeError('Python 3.10 veya üzeri gerekiyor. Windows kurulumu için Python 3.12 önerilir.')
        check_dependencies()
        if '--check' in sys.argv:
            print(f'Bağımlılıklar hazır. Python: {sys.executable}')
            return 0
        from ui import PhotoSorterApp
        app = PhotoSorterApp()
        def callback_error(kind, value, tb):
            logging.error('Arayüz hatası', exc_info=(kind, value, tb))
            from tkinter import messagebox
            messagebox.showerror('FaceFlow Studio', f'{value}\n\nHata kaydı: {log_path}')
        app.report_callback_exception = callback_error
        if '--smoke-ui' in sys.argv:
            app.withdraw()
            app.update_idletasks()
            app.update()
            app.destroy()
            print('UI initialization OK')
            return 0
        app.mainloop()
        return 0
    except Exception as exc:
        logging.exception('Uygulama açılamadı')
        message = f'{exc}\n\nHata kaydı: {log_path}'
        print(message, file=sys.stderr)
        if '--check' not in sys.argv and '--smoke-ui' not in sys.argv:
            try:
                import tkinter as tk
                from tkinter import messagebox
                window = tk.Tk()
                window.withdraw()
                messagebox.showerror('FaceFlow Studio açılamadı', message, parent=window)
                window.destroy()
            except Exception:
                pass
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
