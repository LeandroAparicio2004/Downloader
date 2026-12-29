import json
import os
import queue
import threading
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk
import yt_dlp
from yt_dlp.utils import DownloadCancelled

BLANCO, VERDE, ROJO, AMARILLO = "#ffffff", "#2ecc71", "#e74c3c", "#f1c40f"


class YdlLogger:
    """Muestra en la app los avisos de error de yt-dlp."""

    def __init__(self, on_error):
        self.on_error = on_error

    def debug(self, msg):
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        print(msg)

    def error(self, msg):
        print(msg)
        self.on_error(msg)


class MusicDownloaderApp(ctk.CTk):
    def __init__(self):
        ctk.set_appearance_mode("dark")
        super().__init__()
        self.title("Downloader")
        self.geometry("800x680")
        self.minsize(640, 560)

        self.config_file = Path(__file__).resolve().parent / "config.json"
        self.cancel_event = threading.Event()
        self.ui_queue = queue.Queue()
        self.is_downloading = False

        config = self.load_config()
        self.download_folder = ctk.StringVar(value=config.get("path", str(Path.home() / "Downloads")))
        self.audio_format = ctk.StringVar(value=config.get("format", "mp3"))
        self.full_playlist = ctk.BooleanVar(value=False)
        self.skip_repeated = ctk.BooleanVar(value=config.get("skip_repeated", True))

        self.create_widgets()
        self.after(100, self.process_queue)

    # ---------- Configuracion ----------
    def load_config(self):
        try:
            with open(self.config_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def save_config(self):
        data = {
            "path": self.download_folder.get(),
            "format": self.audio_format.get(),
            "skip_repeated": self.skip_repeated.get(),
        }
        try:
            with open(self.config_file, "w", encoding="utf-8") as f:
                json.dump(data, f)
        except OSError:
            pass

    # ---------- Interfaz ----------
    def create_widgets(self):
        main = ctk.CTkFrame(self)
        main.pack(fill="both", expand=True, padx=15, pady=15)

        ctk.CTkLabel(main, text="Downloader - Descarga tu musica", font=("Arial", 22, "bold")).pack(pady=8)

        folder_frame = ctk.CTkFrame(main)
        folder_frame.pack(fill="x", padx=10, pady=5)
        ctk.CTkEntry(folder_frame, textvariable=self.download_folder).pack(side="left", fill="x", expand=True, padx=5)
        ctk.CTkButton(folder_frame, text="Abrir", width=70, command=self.open_folder).pack(side="right", padx=5)
        ctk.CTkButton(folder_frame, text="Carpeta", width=80, command=self.select_folder).pack(side="right", padx=5)

        self.songs_textbox = ctk.CTkTextbox(main, height=150)
        self.songs_textbox.pack(fill="both", expand=True, padx=10, pady=8)

        options = ctk.CTkFrame(main, fg_color="transparent")
        options.pack(fill="x", padx=10)
        ctk.CTkOptionMenu(options, values=["mp3", "m4a"], variable=self.audio_format, width=90).pack(side="left", padx=5)
        ctk.CTkCheckBox(options, text="Bajar playlist entera", variable=self.full_playlist).pack(side="left", padx=10)
        ctk.CTkCheckBox(options, text="No repetir", variable=self.skip_repeated).pack(side="left", padx=10)

        buttons = ctk.CTkFrame(main, fg_color="transparent")
        buttons.pack(fill="x", padx=10, pady=8)
        self.btn_start = ctk.CTkButton(buttons, text="Iniciar Descarga", command=self.start)
        self.btn_start.pack(side="left", fill="x", expand=True, padx=5)
        self.btn_stop = ctk.CTkButton(buttons, text="Cancelar", command=self.stop, fg_color="#c0392b", state="disabled")
        self.btn_stop.pack(side="right", fill="x", expand=True, padx=5)

        self.status = ctk.CTkLabel(main, text="")
        self.status.pack(fill="x", padx=10)
        self.progress = ctk.CTkProgressBar(main)
        self.progress.set(0)
        self.progress.pack(fill="x", padx=15, pady=4)

        self.console = ctk.CTkTextbox(main, height=150, state="disabled", fg_color="#1a1a1a")
        self.console.pack(fill="both", expand=True, padx=10, pady=8)
        for color in (BLANCO, VERDE, ROJO, AMARILLO):
            self.console.tag_config(color, foreground=color)

    def select_folder(self):
        path = filedialog.askdirectory()
        if path:
            self.download_folder.set(path)
            self.save_config()

    def open_folder(self):
        folder = self.download_folder.get()
        if os.path.isdir(folder) and hasattr(os, "startfile"):
            os.startfile(folder)

    # El hilo de descarga no toca la ventana: deja pedidos en la cola
    def ui(self, func, *args):
        self.ui_queue.put((func, args))

    def process_queue(self):
        while not self.ui_queue.empty():
            func, args = self.ui_queue.get()
            func(*args)
        self.after(100, self.process_queue)

    def write_log(self, message, color=BLANCO):
        self.console.configure(state="normal")
        self.console.insert("end", f"> {message}\n", color)
        self.console.see("end")
        self.console.configure(state="disabled")

    def log(self, message, color=BLANCO):
        self.ui(self.write_log, message, color)

    def show_progress(self, value, text):
        self.progress.set(value)
        self.status.configure(text=text)

    # ---------- Descarga ----------
    def start(self):
        if self.is_downloading:
            return
        items = [s.strip() for s in self.songs_textbox.get("1.0", "end").split("\n") if s.strip()]
        folder = self.download_folder.get().strip()
        if not items:
            messagebox.showwarning("Error", "La lista está vacía")
            return
        if not folder:
            messagebox.showwarning("Error", "Elegí una carpeta")
            return

        self.save_config()
        self.is_downloading = True
        self.cancel_event.clear()
        self.btn_start.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        settings = (folder, self.audio_format.get(), self.full_playlist.get(), self.skip_repeated.get())
        threading.Thread(target=self.download, args=(items, *settings), daemon=True).start()

    def stop(self):
        self.cancel_event.set()
        self.write_log("Cancelando...", AMARILLO)

    def check_cancel(self):
        if self.cancel_event.is_set():
            raise DownloadCancelled()

    def download(self, items, folder, audio_format, full_playlist, skip_repeated):
        done, errors, skipped = [], [], 0
        label = ""

        def on_progress(d):
            self.check_cancel()
            title = d.get("info_dict", {}).get("title", "")
            if d["status"] == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate")
                if total:
                    part = min(d.get("downloaded_bytes", 0) / total, 1)
                    self.ui(self.show_progress, part, f"{label} {int(part * 100)}% - {title}")
            elif d["status"] == "finished":
                self.ui(self.show_progress, 1, f"{label} Convirtiendo - {title}")

        def on_postprocess(d):
            self.check_cancel()
            # MoveFiles es el ultimo paso: la cancion ya quedo lista
            if d["status"] == "finished" and d["postprocessor"] == "MoveFiles":
                title = d["info_dict"].get("title", "")
                done.append(title)
                self.log(f"Hecho: {title}", VERDE)

        def on_error(msg):
            errors.append(msg)
            self.log(msg, ROJO)

        ydl_opts = {
            "format": "bestaudio[ext=m4a]/bestaudio/best" if audio_format == "m4a" else "bestaudio/best",
            "paths": {"home": folder},
            "outtmpl": "%(title)s.%(ext)s",
            "noplaylist": not full_playlist,
            "ignoreerrors": "only_download",  # si falla un video de la playlist, sigue
            "writethumbnail": True,
            "postprocessors": [
                {"key": "FFmpegExtractAudio", "preferredcodec": audio_format, "preferredquality": "192"},
                {"key": "FFmpegMetadata"},
                {"key": "FFmpegThumbnailsConvertor", "format": "jpg", "when": "before_dl"},
                {"key": "EmbedThumbnail"},
            ],
            "progress_hooks": [on_progress],
            "postprocessor_hooks": [on_postprocess],
            "logger": YdlLogger(on_error),
            "quiet": True,
            "noprogress": True,
        }
        if skip_repeated:
            ydl_opts["download_archive"] = os.path.join(folder, f"descargadas_{audio_format}.txt")

        try:
            os.makedirs(folder, exist_ok=True)
            for index, item in enumerate(items, start=1):
                self.check_cancel()
                label = f"[{index}/{len(items)}]"
                self.log(f"Descargando: {item}")
                self.ui(self.show_progress, 0, f"{label} Buscando...")

                is_link = item.startswith(("http://", "https://", "www.", "youtube.com/", "youtu.be/"))
                query = item if is_link else f"ytsearch1:{item}"
                before = (len(done), len(errors))
                try:
                    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                        ydl.download([query])
                except DownloadCancelled:
                    raise
                except Exception as e:
                    on_error(f"Error: {item} -> {e}")

                if before == (len(done), len(errors)):
                    skipped += 1
                    self.log(f"No se bajó nada (ya la tenías o no hubo resultados): {item}", AMARILLO)
        except DownloadCancelled:
            self.log("Descarga cancelada", AMARILLO)
        except Exception as e:
            self.log(f"Error: {e}", ROJO)
        finally:
            self.log(f"--- FIN: {len(done)} bajadas, {len(errors)} errores, {skipped} salteadas ---", VERDE)
            self.ui(self.finish)

    def finish(self):
        self.is_downloading = False
        self.show_progress(0, "")
        self.btn_start.configure(state="normal")
        self.btn_stop.configure(state="disabled")


if __name__ == "__main__":
    MusicDownloaderApp().mainloop()