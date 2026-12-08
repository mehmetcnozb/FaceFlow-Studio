"""Dark desktop UI. Worker threads never read or mutate Tk widgets."""
from pathlib import Path
import queue
import threading
from tkinter import filedialog, messagebox
import customtkinter as ctk
from domain import Job, PROFILES, result_counts
from drive import DriveClient, folder_id
from worker import SortWorker

HARDWARE = {'Otomatik (Önerilen)': 'auto', 'Sadece GPU (CUDA)': 'cuda', 'Sadece CPU': 'cpu'}
TARGETS = {'Sadece Yerel Klasör': 'local', "Sadece Google Drive": 'drive', 'Yerel + Google Drive': 'both'}
MEDIA = {'Fotoğraf + Video': 'both', 'Yalnızca Fotoğraf': 'photos', 'Yalnızca Video': 'videos'}
SPEEDS = {'Dengeli': 'balanced', 'Hızlı': 'fast', 'Hassas': 'accurate'}


class PhotoSorterApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode('dark')
        ctk.set_default_color_theme('blue')
        self.title('FaceFlow Studio · Yüz ile medya ayıklama')
        self.geometry('1180x850')
        self.minsize(980, 700)
        self.configure(fg_color='#0b1120')
        self.events = queue.Queue(maxsize=256)
        self.stop = threading.Event()
        self.not_found = 0
        self.busy = False
        self.closing = False
        self.controls = []
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        header = ctk.CTkFrame(self, fg_color='#111b2e', corner_radius=0)
        header.grid(row=0, column=0, sticky='ew')
        ctk.CTkLabel(header, text='FACEFLOW STUDIO', font=ctk.CTkFont(size=25, weight='bold')).pack(side='left', padx=24, pady=20)
        self.hardware_badge = ctk.CTkLabel(header, text='Donanım · Bekliyor', text_color='#5eead4')
        self.hardware_badge.pack(side='right', padx=24)
        self.drive_badge = ctk.CTkLabel(header, text='Drive · Bağlı değil', text_color='#94a3b8')
        self.drive_badge.pack(side='right', padx=12)
        body = ctk.CTkFrame(self, fg_color='transparent')
        body.grid(row=1, column=0, sticky='nsew', padx=20, pady=16)
        body.grid_columnconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(0, weight=1)
        settings = ctk.CTkScrollableFrame(body, fg_color='#111b2e', corner_radius=16)
        settings.grid(row=0, column=0, sticky='nsew', padx=(0, 10))
        settings.grid_columnconfigure(0, weight=1)
        self.row = 0
        self.heading(settings, '01  Referans ve kaynak')
        self.reference = self.entry(settings, 'Aranan kişinin fotoğrafı', browse='image')
        self.source_mode = self.choice(settings, 'Kaynak türü', ['Yerel Klasör', 'Google Drive'])
        self.source = self.entry(settings, 'Kaynak klasör / Drive bağlantısı', browse='folder')
        self.media_mode = self.choice(settings, 'Aranacak dosya türü', list(MEDIA))
        self.heading(settings, '02  Analiz ayarları')
        self.hardware = self.choice(settings, 'Donanım modu', list(HARDWARE))
        self.profile = self.choice(settings, 'Tarama profili', list(SPEEDS))
        self.profile.configure(command=self.change_profile)
        self.similarity = self.entry(settings, 'Yüz benzerlik eşiği (0–1)', value='0.45')
        self.minimum = self.entry(settings, 'Minimum görünme süresi (saniye)', value='3')
        self.fps = self.entry(settings, 'Saniyede analiz edilecek kare', value='3')
        self.duration = self.choice(settings, 'Görünme süresi hesabı', ['Toplam', 'Kesintisiz'])
        self.adaptive = self.toggle(settings, 'Akıllı video taraması (kısa görünümleri kaçırabilir)', True)
        self.use_cache = self.toggle(settings, 'Değişmeyen yerel dosyalarda önceki analizi kullan', True)
        self.label(settings, 'Hızlı profil: küçük / uzaktaki yüzlerde doğruluk azalabilir.')
        self.heading(settings, '03  Kayıt ve senkronizasyon')
        self.target = self.choice(settings, 'Kayıt modu', list(TARGETS))
        self.output = self.entry(settings, 'Yerel çıktı klasörü', browse='folder')
        self.drive_folder = self.entry(settings, 'Hedef Drive klasör bağlantısı / ID')
        self.auth = ctk.CTkButton(settings, text="Google Drive'a bağlan", command=self.authenticate, height=38)
        self.auth.grid(row=self.row, column=0, sticky='ew', padx=16, pady=16)
        self.controls.append(self.auth)
        panel = ctk.CTkFrame(body, fg_color='#111b2e', corner_radius=16)
        panel.grid(row=0, column=1, sticky='nsew', padx=(10, 0))
        panel.grid_columnconfigure(0, weight=1)
        panel.grid_rowconfigure(9, weight=1)
        ctk.CTkLabel(panel, text='İşlem merkezi', font=ctk.CTkFont(size=22, weight='bold')).grid(row=0, column=0, sticky='w', padx=24, pady=(24, 12))
        self.stage = ctk.CTkLabel(panel, text='Başlamak için ayarları tamamlayın', anchor='w')
        self.stage.grid(row=1, column=0, sticky='ew', padx=24)
        self.filename = ctk.CTkLabel(panel, text='—', anchor='w', wraplength=400, text_color='#94a3b8')
        self.filename.grid(row=2, column=0, sticky='ew', padx=24, pady=10)
        self.overall = ctk.CTkProgressBar(panel, height=10, progress_color='#2dd4bf')
        self.overall.grid(row=3, column=0, sticky='ew', padx=24, pady=8)
        self.overall.set(0)
        self.stats = ctk.CTkLabel(panel, text=result_counts(0, 0, 0, 0))
        self.stats.grid(row=4, column=0, padx=24)
        self.eta = ctk.CTkLabel(panel, text='Tahmini kalan süre: hesaplanıyor', text_color='#94a3b8')
        self.eta.grid(row=5, column=0, padx=24, pady=(0, 16))
        self.detail = ctk.CTkProgressBar(panel, height=6)
        self.detail.grid(row=6, column=0, sticky='ew', padx=24)
        self.detail.set(0)
        self.detail_text = ctk.CTkLabel(panel, text='Dosya ilerlemesi', text_color='#94a3b8')
        self.detail_text.grid(row=7, column=0, padx=24, pady=(8, 55))
        self.performance_label = ctk.CTkLabel(panel, text='Performans · Bekliyor', wraplength=430, text_color='#94a3b8')
        self.performance_label.grid(row=7, column=0, sticky='s', padx=24, pady=(30, 0))
        self.metrics = {}
        self.inference = (0, 0.)
        buttons = ctk.CTkFrame(panel, fg_color='transparent')
        buttons.grid(row=8, column=0, sticky='ew', padx=24, pady=12)
        self.start = ctk.CTkButton(buttons, text='Ayıklamayı başlat', command=self.start_job, height=44)
        self.start.pack(side='left', expand=True, fill='x', padx=(0, 8))
        self.cancel = ctk.CTkButton(buttons, text='Durdur', command=self.cancel_job, state='disabled', width=90, height=44, fg_color='#334155')
        self.cancel.pack(side='right')
        self.log_box = ctk.CTkTextbox(panel, fg_color='#0b1120', font=ctk.CTkFont(size=12))
        self.log_box.grid(row=9, column=0, sticky='nsew', padx=24, pady=(8, 24))
        self.log_box.configure(state='disabled')
        self.result_label = ctk.CTkLabel(panel, text='Sonuç bekleniyor', wraplength=420, justify='left', text_color='#94a3b8')
        self.result_label.grid(row=10, column=0, sticky='ew', padx=24, pady=(0, 16))
        self.after(80, self.drain)
        self.protocol('WM_DELETE_WINDOW', self.close)

    def heading(self, parent, text):
        ctk.CTkLabel(parent, text=text, font=ctk.CTkFont(size=17, weight='bold')).grid(row=self.row, column=0, sticky='w', padx=16, pady=(20, 8))
        self.row += 1

    def toggle(self, parent, text, enabled):
        widget = ctk.CTkCheckBox(parent, text=text, font=ctk.CTkFont(size=12))
        widget.grid(row=self.row, column=0, sticky='w', padx=16, pady=10)
        self.row += 1
        if enabled:
            widget.select()
        self.controls.append(widget)
        return widget

    def change_profile(self, label):
        fps = PROFILES[SPEEDS[label]][2]
        self.fps.delete(0, 'end')
        self.fps.insert(0, str(fps))

    def show_performance(self):
        m = self.metrics
        count, seconds = self.inference
        self.performance_label.configure(text=(
            f'{count} kare · {seconds*1000:.0f} ms/kare · Geçmişten: {m.get("cached", 0)}\n'
            f'İndirme {m.get("download", 0):.1f} sn · Analiz {m.get("analysis", 0):.1f} sn · '
            f'Yükleme {m.get("upload", 0):.1f} sn · Kopya {m.get("copy", 0):.1f} sn'))

    def label(self, parent, text):
        ctk.CTkLabel(parent, text=text, text_color='#94a3b8').grid(row=self.row, column=0, sticky='w', padx=16, pady=(8, 2))
        self.row += 1

    def entry(self, parent, label, value='', browse=None):
        self.label(parent, label)
        frame = ctk.CTkFrame(parent, fg_color='transparent')
        frame.grid(row=self.row, column=0, sticky='ew', padx=16)
        self.row += 1
        field = ctk.CTkEntry(frame, height=36)
        field.pack(side='left', fill='x', expand=True)
        field.insert(0, value)
        self.controls.append(field)
        if browse:
            def choose():
                path = filedialog.askdirectory() if browse == 'folder' else filedialog.askopenfilename(filetypes=[('Fotoğraf', '*.jpg *.jpeg *.png *.webp *.bmp *.heic *.heif')])
                if path:
                    field.delete(0, 'end')
                    field.insert(0, path)
            button = ctk.CTkButton(frame, text='Seç', width=55, height=36, command=choose)
            button.pack(side='right', padx=(6, 0))
            self.controls.append(button)
        return field

    def choice(self, parent, label, values):
        self.label(parent, label)
        menu = ctk.CTkOptionMenu(parent, values=values, height=36)
        menu.grid(row=self.row, column=0, sticky='ew', padx=16)
        self.row += 1
        self.controls.append(menu)
        return menu

    def emit(self, kind, value):
        self.events.put((kind, value))

    def lock(self, busy):
        self.busy = busy
        for widget in self.controls + [self.start]:
            widget.configure(state='disabled' if busy else 'normal')
        self.cancel.configure(state='normal' if busy else 'disabled')

    def authenticate(self):
        self.lock(True)
        self.cancel.configure(state='disabled')
        self.stage.configure(text='Google yetkilendirmesi bekleniyor…')
        def connect():
            try:
                DriveClient.connect(interactive=True)
                self.emit('drive', 'Bağlı · Okuma/yazma')
            except Exception as exc:
                self.emit('drive', 'Bağlantı başarısız')
                self.emit('log', str(exc))
            finally:
                self.emit('auth_done', None)
        threading.Thread(target=connect, daemon=True).start()

    def start_job(self):
        try:
            job = Job(reference=Path(self.reference.get().strip()), source=self.source.get().strip(), source_mode='local' if self.source_mode.get() == 'Yerel Klasör' else 'drive', target_mode=TARGETS[self.target.get()], output=self.output.get().strip(), drive_folder=self.drive_folder.get().strip(), hardware=HARDWARE[self.hardware.get()], similarity=float(self.similarity.get()), sample_fps=float(self.fps.get()), minimum_seconds=float(self.minimum.get()), duration_mode='total' if self.duration.get() == 'Toplam' else 'continuous', media_mode=MEDIA[self.media_mode.get()], profile=SPEEDS[self.profile.get()], adaptive=bool(self.adaptive.get()), use_cache=bool(self.use_cache.get()))
            job.validate()
            if job.source_mode == 'drive':
                folder_id(job.source)
            if job.target_mode != 'local':
                folder_id(job.drive_folder)
        except Exception as exc:
            messagebox.showerror('Ayarları kontrol edin', str(exc))
            return
        self.metrics = {}
        self.inference = (0, 0.)
        self.show_performance()
        self.not_found = 0
        self.result_label.configure(text='Sonuç bekleniyor', text_color='#94a3b8')
        self.stop.clear()
        self.lock(True)
        self.overall.set(0)
        self.detail.set(0)
        self.stage.configure(text='Hazırlanıyor…')
        self.stats.configure(text=result_counts(0, 0, 0, 0))
        self.eta.configure(text='Tahmini kalan süre: ilk dosyadan sonra hesaplanacak')
        threading.Thread(target=SortWorker(job, self.stop, self.emit).run, daemon=True).start()

    def cancel_job(self):
        self.stop.set()
        self.stage.configure(text='Durduruluyor… mevcut kare veya aktarım parçası bekleniyor')
        self.cancel.configure(state='disabled')

    def log(self, text):
        self.log_box.configure(state='normal')
        self.log_box.insert('end', text + '\n')
        if int(self.log_box.index('end-1c').split('.')[0]) > 1000:
            self.log_box.delete('1.0', '101.0')
        self.log_box.see('end')
        self.log_box.configure(state='disabled')

    def drain(self):
        for _ in range(100):
            try:
                kind, value = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == 'log':
                self.log(value)
            elif kind == 'performance':
                self.metrics = value
                self.show_performance()
            elif kind == 'inference':
                self.inference = value
                self.show_performance()
            elif kind == 'hardware':
                self.hardware_badge.configure(text=f'Donanım · {value}')
            elif kind == 'drive':
                self.drive_badge.configure(text=f'Drive · {value}')
            elif kind == 'stage':
                self.stage.configure(text=value)
            elif kind == 'file':
                self.filename.configure(text=value)
            elif kind == 'detail':
                self.detail.set(value[0])
                self.detail_text.configure(text=f'{value[1]} · %{value[0]*100:.0f}')
            elif kind == 'counts':
                scanned, saved, self.not_found, errors = value
                self.stats.configure(text=result_counts(scanned, saved, self.not_found, errors))
            elif kind == 'result':
                name, outcome, reason = value
                labels = {'saved': 'Kaydedildi', 'not_found': 'Bulunamadı', 'error': 'Hata'}
                colors = {'saved': '#5eead4', 'not_found': '#fbbf24', 'error': '#f87171'}
                self.result_label.configure(text=f'{labels[outcome]} · {name}\n{reason}', text_color=colors[outcome])
            elif kind == 'progress':
                fraction, scanned, matched, errors, eta = value
                self.overall.set(fraction)
                self.stats.configure(text=result_counts(scanned, matched, self.not_found, errors))
                self.eta.configure(text=f'Tahmini kalan: {int(eta)//60} dk {int(eta)%60} sn')
            elif kind == 'done':
                status, scanned, matched, errors = value
                self.stage.configure(text=status)
                self.stats.configure(text=result_counts(scanned, matched, self.not_found, errors))
                self.eta.configure(text='İşlem sonlandı')
                if status in {'Tamamlandı', 'Hatalarla tamamlandı'}:
                    self.overall.set(1)
                self.log(f'{status} · {matched} kayıt · {errors} hata')
                self.lock(False)
            elif kind == 'auth_done':
                self.lock(False)
                self.stage.configure(text='Yetkilendirme işlemi sonlandı')
        if self.closing and not self.busy:
            self.destroy()
            return
        self.after(80, self.drain)

    def close(self):
        if self.busy:
            self.closing = True
            self.cancel_job()
        else:
            self.destroy()
