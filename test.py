import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox, filedialog
from PIL import Image, ImageTk
import speech_recognition as sr
from googletrans import Translator, LANGUAGES
from gtts import gTTS
import os
import threading
import time
import pygame
import nltk
from newspaper import Article
from bs4 import BeautifulSoup as soup
from urllib.request import urlopen
import requests
from io import BytesIO

# Download the punkt tokenizer for nltk
nltk.download('punkt')

# =========================
# Central audio controller (Stop works reliably)
# =========================
class AudioPlayer:
    def __init__(self):
        # initialize pygame mixer once per AudioPlayer instance
        try:
            pygame.mixer.init()
        except Exception:
            pass
        self.stop_event = threading.Event()
        self.current_file = None
        self.lock = threading.Lock()

    def play_mp3(self, path):
        """Play an MP3 (non-blocking). Call stop() to interrupt."""
        def _run():
            try:
                self.stop_event.clear()
                with self.lock:
                    pygame.mixer.music.load(path)
                    pygame.mixer.music.play()
                    self.current_file = path
                while pygame.mixer.music.get_busy():
                    if self.stop_event.is_set():
                        pygame.mixer.music.stop()
                        break
                    time.sleep(0.05)
            finally:
                # ensure file can be removed on Windows
                try:
                    pygame.mixer.music.unload()
                except Exception:
                    pass
                with self.lock:
                    if self.current_file and os.path.exists(self.current_file):
                        try:
                            os.remove(self.current_file)
                        except Exception:
                            pass
                    self.current_file = None

        threading.Thread(target=_run, daemon=True).start()

    def stop(self):
        """Stop immediately."""
        self.stop_event.set()
        try:
            pygame.mixer.music.stop()
        except Exception:
            pass

audio_player = AudioPlayer()

# Convenience wrappers
def speak_text_to_mp3_and_play(text, lang_code, tmp_filename="tts_tmp.mp3"):
    tts = gTTS(text=text, lang=lang_code, slow=False)
    tts.save(tmp_filename)
    audio_player.play_mp3(tmp_filename)

def stop_audio():
    audio_player.stop()

# =========================
# Voice Translator (optional part of your code)
# =========================
class VoiceTranslatorApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Voice Translator")
        self.root.geometry("800x600")

        self.recognizer = sr.Recognizer()
        self.translator = Translator()
        self.setup_gui()
        self.language_options = list(LANGUAGES.values())

    def setup_gui(self):
        self.input_lang_label = tk.Label(self.root, text="Select Input Language")
        self.input_lang_label.pack(pady=5)
        self.input_lang = ttk.Combobox(self.root, values=list(LANGUAGES.values()))
        self.input_lang.set("English")
        self.input_lang.pack(pady=5)

        self.output_lang_label = tk.Label(self.root, text="Select Output Language")
        self.output_lang_label.pack(pady=5)
        self.output_lang = ttk.Combobox(self.root, values=list(LANGUAGES.values()))
        self.output_lang.set("Spanish")
        self.output_lang.pack(pady=5)

        self.input_text = scrolledtext.ScrolledText(self.root, wrap=tk.WORD, width=40, height=10)
        self.input_text.pack(pady=10)

        self.output_text = scrolledtext.ScrolledText(self.root, wrap=tk.WORD, width=40, height=10)
        self.output_text.pack(pady=10)

        self.speak_button = tk.Button(self.root, text="Speak", command=self.speak_input)
        self.speak_button.pack(pady=5)

        self.recognize_button = tk.Button(self.root, text="Recognize", command=self.recognize_speech)
        self.recognize_button.pack(pady=5)

    def speak_input(self):
        input_text = self.input_text.get("1.0", tk.END).strip()
        if input_text:
            self.translate_and_speak(input_text)

    def recognize_speech(self):
        threading.Thread(target=self._recognize_speech_thread, daemon=True).start()

    def _recognize_speech_thread(self):
        with sr.Microphone() as source:
            try:
                audio = self.recognizer.listen(source)
                input_lang_code = self.get_language_code(self.input_lang.get())
                input_text = self.recognizer.recognize_google(audio, language=input_lang_code)
                self.input_text.delete("1.0", tk.END)
                self.input_text.insert(tk.END, input_text)
                self.translate_and_speak(input_text)
            except Exception as e:
                print(f"Error recognizing speech: {e}")

    def get_language_code(self, language_name):
        for code, name in LANGUAGES.items():
            if name.lower() == language_name.lower():
                return code
        return 'en'

    def translate_and_speak(self, text):
        input_lang_code = self.get_language_code(self.input_lang.get())
        output_lang_code = self.get_language_code(self.output_lang.get())
        translated_text = self.translator.translate(text, src=input_lang_code, dest=output_lang_code).text
        self.output_text.delete("1.0", tk.END)
        self.output_text.insert(tk.END, translated_text)
        speak_text_to_mp3_and_play(translated_text, output_lang_code, tmp_filename="translator_tmp.mp3")

# =========================
# FIXED fetch_news with fallback
# =========================
def fetch_news(url):
    try:
        headers = {
            "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                           "AppleWebKit/537.36 (KHTML, like Gecko) "
                           "Chrome/118.0.0.0 Safari/537.36")
        }
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()

        article = Article(url)
        article.download(input_html=response.text)
        article.parse()
        article.nlp()

        pub_date = article.publish_date.strftime('%Y-%m-%d') if article.publish_date else "No date available"

        return {
            'title': article.title,
            'authors': article.authors,
            'publication_date': pub_date,
            'summary': article.summary,
            'top_image': article.top_image,
            'keywords': article.keywords
        }

    except Exception as e:
        print(f"Newspaper3k failed: {e} - using fallback.")
        return fetch_news_fallback(url)

def fetch_news_fallback(url):
    try:
        headers = {"User-Agent": "Mozilla/5.0"}
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        page = soup(response.text, "html.parser")

        title = page.find("title").get_text() if page.find("title") else "No title"
        paragraphs = [p.get_text(" ", strip=True) for p in page.find_all("p")]
        summary = " ".join(paragraphs[:5]) if paragraphs else "No content available"

        return {
            'title': title,
            'authors': [],
            'publication_date': "Unknown",
            'summary': summary,
            'top_image': "",
            'keywords': []
        }
    except Exception as e:
        return {'error': f"Fallback failed: {str(e)}"}

# =========================
# Fetching RSS news
# =========================
def fetch_top_news():
    site = 'https://news.google.com/news/rss'
    op = urlopen(site); rd = op.read(); op.close()
    return soup(rd, 'xml').find_all('item')

def fetch_recent_news():
    site = 'https://news.google.com/news/rss/headlines/section/topic/WORLD'
    op = urlopen(site); rd = op.read(); op.close()
    return soup(rd, 'xml').find_all('item')

def fetch_cinema_news():
    site = 'https://news.google.com/news/rss/headlines/section/entertainment'
    op = urlopen(site); rd = op.read(); op.close()
    return soup(rd, 'xml').find_all('item')

def fetch_sports_news():
    site = 'https://news.google.com/news/rss/headlines/section/sport'
    op = urlopen(site); rd = op.read(); op.close()
    return soup(rd, 'xml').find_all('item')

# =========================
# Summarization + UI helpers
# =========================
def summarize_news(news_list, limit=5):
    summaries = []
    for news in news_list[:limit]:
        news_url = news.link.text
        news_data = fetch_news(news_url)
        if 'error' not in news_data:
            summaries.append(news_data)
    return summaries

def save_summary(news):
    try:
        file_path = filedialog.asksaveasfilename(
            defaultextension=".txt",
            filetypes=[("Text Files", "*.txt")]
        )
        if file_path:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(f"Title: {news['title']}\n")
                f.write(f"Authors: {', '.join(news['authors'])}\n")
                f.write(f"Publication Date: {news['publication_date']}\n")
                f.write(f"Summary: {news['summary']}\n")
                f.write(f"Keywords: {', '.join(news['keywords'])}\n")
            messagebox.showinfo("Success", f"Summary saved to {file_path}")
    except Exception as e:
        messagebox.showerror("Error", f"Could not save summary: {e}")

def display_summaries(summaries, frame):
    for widget in frame.winfo_children():
        widget.destroy()

    for idx, news in enumerate(summaries, start=1):
        if news['top_image']:
            try:
                response = requests.get(news['top_image'])
                img = Image.open(BytesIO(response.content)).resize((200, 150), Image.LANCZOS)
                photo = ImageTk.PhotoImage(img)
                img_label = tk.Label(frame, image=photo, bg='#e0f7fa')
                img_label.image = photo
                img_label.grid(row=idx, column=0, padx=10, pady=10, sticky='n')
            except Exception as e:
                print(f"Could not load image: {e}")

        text_widget = tk.Text(frame, wrap=tk.WORD, width=80, height=15, bg='#f5f5f5', font=('Helvetica', 10))
        text_widget.grid(row=idx, column=1, padx=10, pady=10)

        text_widget.insert(tk.END, f"News {idx}:\n", 'title')
        text_widget.insert(tk.END, f"Title: {news['title']}\n", 'heading')
        text_widget.insert(tk.END, f"Authors: {', '.join(news['authors'])}\n", 'text')
        text_widget.insert(tk.END, f"Publication Date: {news['publication_date']}\n", 'text')
        text_widget.insert(tk.END, f"Summary: {news['summary']}\n", 'summary')
        text_widget.insert(tk.END, f"Keywords: {', '.join(news['keywords'])}\n", 'keywords')
        text_widget.insert(tk.END, "\n" + "="*50 + "\n\n", 'separator')

        text_widget.config(state=tk.DISABLED)
        text_widget.tag_config('title', font=('Helvetica', 14, 'bold'), foreground='blue')
        text_widget.tag_config('heading', font=('Helvetica', 12, 'bold'), foreground='#D32F2F')
        text_widget.tag_config('text', font=('Helvetica', 10), foreground='#616161')
        text_widget.tag_config('summary', font=('Helvetica', 10, 'italic'), foreground='#388E3C')
        text_widget.tag_config('keywords', font=('Helvetica', 10, 'bold'), foreground='#1976D2')
        text_widget.tag_config('separator', font=('Helvetica', 8), foreground='grey')

        # Buttons: Read, Stop, Save
        btn_frame = tk.Frame(frame, bg="#e0f7fa")
        btn_frame.grid(row=idx, column=2, padx=10, pady=10, sticky="n")

        tk.Button(btn_frame, text="Read", command=lambda n=news: read_summary(n['summary'])).pack(pady=2, fill="x")
        tk.Button(btn_frame, text="Stop", command=stop_audio, bg="red", fg="white").pack(pady=2, fill="x")
        tk.Button(btn_frame, text="Save", command=lambda n=news: save_summary(n), bg="lightblue").pack(pady=2, fill="x")

def read_summary(summary):
    try:
        speak_text_to_mp3_and_play(summary, 'en', tmp_filename="summary_tmp.mp3")
    except Exception as e:
        messagebox.showerror("Error", f"TTS failed: {e}")

def fetch_and_display_news(news_type, frame):
    if news_type == 'top':
        news_list = fetch_top_news()
    elif news_type == 'recent':
        news_list = fetch_recent_news()
    elif news_type == 'cinema':
        news_list = fetch_cinema_news()
    else:
        news_list = fetch_sports_news()
    display_summaries(summarize_news(news_list, limit=5), frame)

def summarize_article(url, frame):
    news_data = fetch_news(url)
    if 'error' not in news_data:
        display_summaries([news_data], frame)
    else:
        messagebox.showerror("Error", news_data['error'])

# =========================
# Main GUI
# =========================
def main():
    root = tk.Tk()
    root.title("News Summarizer")
    root.geometry("1200x800")
    root.configure(bg="#e0f7fa")

    style = ttk.Style()
    style.configure("TFrame", background="#e0f7fa")
    style.configure("TButton", font=("Helvetica", 12), padding=10)
    style.configure("TLabel", background="#e0f7fa", font=("Helvetica", 16, "bold"))

    frame = ttk.Frame(root, padding="10")
    frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

    ttk.Label(frame, text="News Summarizer", foreground="blue").grid(row=0, column=0, pady=10)

    button_frame = ttk.Frame(frame); button_frame.grid(row=1, column=0, pady=5)
    tk.Button(button_frame, text="Fetch Top News",
              command=lambda: fetch_and_display_news('top', news_frame),
              bg="#4CAF50", fg="white", font=("Helvetica", 12, "bold")).grid(row=0, column=0, padx=5)
    tk.Button(button_frame, text="Fetch Recent News",
              command=lambda: fetch_and_display_news('recent', news_frame),
              bg="#2196F3", fg="white", font=("Helvetica", 12, "bold")).grid(row=0, column=1, padx=5)
    tk.Button(button_frame, text="Fetch Cinema News",
              command=lambda: fetch_and_display_news('cinema', news_frame),
              bg="#FF9800", fg="white", font=("Helvetica", 12, "bold")).grid(row=0, column=2, padx=5)
    tk.Button(button_frame, text="Fetch Sports News",
              command=lambda: fetch_and_display_news('sports', news_frame),
              bg="#9C27B0", fg="white", font=("Helvetica", 12, "bold")).grid(row=0, column=3, padx=5)

    news_frame = ttk.Frame(frame); news_frame.grid(row=2, column=0, pady=5)

    url_frame = ttk.Frame(frame); url_frame.grid(row=3, column=0, pady=5)
    ttk.Label(url_frame, text="Enter Article URL: ").grid(row=0, column=0, padx=5)
    url_entry = ttk.Entry(url_frame, width=80); url_entry.grid(row=0, column=1, padx=5)
    tk.Button(url_frame, text="Summarize Article",
              command=lambda: summarize_article(url_entry.get(), news_frame),
              bg="#FF5722", fg="white", font=("Helvetica", 12, "bold")).grid(row=0, column=2, padx=5)

    root.mainloop()

if __name__ == "__main__":
    main()
