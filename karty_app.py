import ctypes
import json
import os
import random
import subprocess
import sys
import threading
import tkinter as tk
import unicodedata
from ctypes import wintypes
from pathlib import Path
from tkinter import filedialog, messagebox

BG = "#080d1a"
SURFACE = "#0f172a"
PANEL = "#152036"
PANEL_ALT = "#1d2c49"
PANEL_HOVER = "#233558"
BORDER = "#2b3f63"
TEXT = "#f8fafc"
MUTED = "#94a3b8"

ACCENT_BLUE = "#38bdf8"
ACCENT_GREEN = "#22c55e"
ACCENT_RED = "#ef4444"
ACCENT_PURPLE = "#a855f7"
ACCENT_AMBER = "#f59e0b"
ACCENT_PINK = "#ec4899"

SUBJECT_PALETTE = [
    ACCENT_BLUE,
    ACCENT_PURPLE,
    ACCENT_PINK,
    ACCENT_AMBER,
    ACCENT_GREEN,
]

DEFAULT_SUBJECTS = {
    "Chemie": {
        "Prvky": [
            {"q": "Na", "a": "sodík"},
            {"q": "Au", "a": "zlato"},
            {"q": "Fe", "a": "železo"},
            {"q": "Cu", "a": "měď"},
        ],
        "Kyseliny": [
            {"q": "HCl", "a": "kyselina chlorovodíková"},
            {"q": "H2SO4", "a": "kyselina sírová"},
        ],
    },
    "Angličtina": {
        "Slovesa": [
            {"q": "to postpone", "a": "odložit"},
            {"q": "to accomplish", "a": "dokázat, splnit"},
            {"q": "to require", "a": "vyžadovat"},
            {"q": "to avoid", "a": "vyhnout se"},
        ],
        "Přídavná jména": [
            {"q": "reliable", "a": "spolehlivý"},
            {"q": "crucial", "a": "klíčový"},
        ],
    },
}

INSTALL_DIR_NAME = "Karty"
APP_SCRIPT_NAME = "karty_app.py"
DATA_FILE_NAME = "subjects.json"
UNINSTALL_BAT_NAME = "Odinstalovat.bat"
HOTKEY_VK = ord("G")  # Alt + G


def _norm(s: str) -> str:
    s = s.lower().strip()
    s = unicodedata.normalize("NFD", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return " ".join(s.split())


def _is_answer_correct(user_input: str, expected_answer: str) -> bool:
    u = _norm(user_input)
    if not u:
        return False

    variants = []
    for part in expected_answer.replace("/", ",").split(","):
        cleaned = part.strip()
        if cleaned:
            variants.append(_norm(cleaned))
            without_parens = " ".join(
                w for w in cleaned.split() if not (w.startswith("(") and w.endswith(")"))
            ).strip()
            if without_parens:
                variants.append(_norm(without_parens))

    return u in variants


def _get_python_launcher() -> str:
    exe = sys.executable
    if exe.lower().endswith("python.exe"):
        pythonw = Path(exe).with_name("pythonw.exe")
        if pythonw.exists():
            return str(pythonw)
    return exe


def _create_desktop_shortcut(target_exe: str, script_path: Path, work_dir: Path) -> tuple[bool, str]:
    desktop = Path(os.path.join(os.path.expanduser("~"), "Desktop"))
    lnk_path = desktop / f"{INSTALL_DIR_NAME}.lnk"

    lnk_esc = str(lnk_path).replace("'", "''")
    target_esc = str(target_exe).replace("'", "''")
    args_esc = f'"{script_path}"'.replace("'", "''")
    work_esc = str(work_dir).replace("'", "''")

    ps_script = (
        "$ErrorActionPreference = 'Stop'; "
        "$shell = New-Object -ComObject WScript.Shell; "
        f"$shortcut = $shell.CreateShortcut('{lnk_esc}'); "
        f"$shortcut.TargetPath = '{target_esc}'; "
        f"$shortcut.Arguments = '{args_esc}'; "
        f"$shortcut.WorkingDirectory = '{work_esc}'; "
        f"$shortcut.Description = '{INSTALL_DIR_NAME}'; "
        "$shortcut.Save()"
    )

    result = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
        capture_output=True,
        text=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    err = (result.stderr or result.stdout or "").strip()
    return result.returncode == 0, err


def _write_uninstaller(install_dir: Path):
    desktop_lnk = Path(os.path.join(os.path.expanduser("~"), "Desktop")) / f"{INSTALL_DIR_NAME}.lnk"
    bat_path = install_dir / UNINSTALL_BAT_NAME

    content = (
        "@echo off\r\n"
        "chcp 65001 >nul\r\n"
        "setlocal\r\n"
        'set "TARGET_DIR=%~dp0"\r\n'
        f'set "DESKTOP_LNK=%USERPROFILE%\\Desktop\\{INSTALL_DIR_NAME}.lnk"\r\n'
        "cd /d %TEMP%\r\n"
        'if exist "%DESKTOP_LNK%" del /f /q "%DESKTOP_LNK%" >nul 2>&1\r\n'
        "timeout /t 1 /nobreak >nul\r\n"
        'if "%TARGET_DIR:~-1%"=="\\" set "TARGET_DIR=%TARGET_DIR:~0,-1%"\r\n'
        'if exist "%TARGET_DIR%" rmdir /s /q "%TARGET_DIR%" >nul 2>&1\r\n'
        "endlocal\r\n"
    )
    bat_path.write_text(content, encoding="utf-8")


def _build_installed_app_code() -> str:
    default_json = json.dumps(DEFAULT_SUBJECTS, indent=4, ensure_ascii=False)
    return f'''import ctypes
import json
import random
import sys
import threading
import tkinter as tk
import unicodedata
from ctypes import wintypes
from pathlib import Path
from tkinter import messagebox

BG = "#080d1a"
SURFACE = "#0f172a"
PANEL = "#152036"
PANEL_ALT = "#1d2c49"
PANEL_HOVER = "#233558"
BORDER = "#2b3f63"
TEXT = "#f8fafc"
MUTED = "#94a3b8"

ACCENT_BLUE = "#38bdf8"
ACCENT_GREEN = "#22c55e"
ACCENT_RED = "#ef4444"
ACCENT_PURPLE = "#a855f7"
ACCENT_AMBER = "#f59e0b"
ACCENT_PINK = "#ec4899"

SUBJECT_PALETTE = [
    ACCENT_BLUE,
    ACCENT_PURPLE,
    ACCENT_PINK,
    ACCENT_AMBER,
    ACCENT_GREEN,
]

DEFAULT_SUBJECTS = {default_json}

APP_DIR = Path(__file__).resolve().parent
DATA_FILE = APP_DIR / "{DATA_FILE_NAME}"
HOTKEY_VK = {HOTKEY_VK}


def _norm(s: str) -> str:
    s = s.lower().strip()
    s = unicodedata.normalize("NFD", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return " ".join(s.split())


def _is_answer_correct(user_input: str, expected_answer: str) -> bool:
    u = _norm(user_input)
    if not u:
        return False

    variants = []
    for part in expected_answer.replace("/", ",").split(","):
        cleaned = part.strip()
        if cleaned:
            variants.append(_norm(cleaned))
            without_parens = " ".join(
                w for w in cleaned.split() if not (w.startswith("(") and w.endswith(")"))
            ).strip()
            if without_parens:
                variants.append(_norm(without_parens))

    return u in variants


class ActiveAppHotkeyListener:
    """Globální Alt+G aktivní jen dokud běží aplikace; přepíná okno popředí / pozadí."""

    MOD_ALT = 0x0001
    MOD_NOREPEAT = 0x4000
    WM_HOTKEY = 0x0312
    WM_QUIT = 0x0012
    HOTKEY_ID = 1

    def __init__(self, on_hotkey_callback):
        self._on_hotkey_callback = on_hotkey_callback
        self._thread_id = None
        self._thread = None
        self._stop_event = threading.Event()

    def start(self):
        if sys.platform != "win32" or self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop_event.set()
        if sys.platform == "win32" and self._thread_id:
            try:
                ctypes.windll.user32.PostThreadMessageW(self._thread_id, self.WM_QUIT, 0, 0)
            except Exception:
                pass
        if self._thread is not None:
            self._thread.join(timeout=0.5)
            self._thread = None

    def _run(self):
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        self._thread_id = kernel32.GetCurrentThreadId()

        registered = user32.RegisterHotKey(None, self.HOTKEY_ID, self.MOD_ALT | self.MOD_NOREPEAT, HOTKEY_VK)
        if not registered:
            registered = user32.RegisterHotKey(None, self.HOTKEY_ID, self.MOD_ALT, HOTKEY_VK)
        if not registered:
            return

        msg = wintypes.MSG()
        try:
            while not self._stop_event.is_set():
                ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if ret == 0 or ret == -1:
                    break
                if msg.message == self.WM_HOTKEY and msg.wParam == self.HOTKEY_ID:
                    self._on_hotkey_callback()
        finally:
            user32.UnregisterHotKey(None, self.HOTKEY_ID)


class FlashcardsApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("{INSTALL_DIR_NAME}")
        self.root.geometry("760x580")
        self.root.minsize(620, 470)
        self.root.configure(bg=BG)

        self.always_on_top = False
        self.root.attributes("-topmost", False)
        self.topmost_btn = None
        self._in_foreground = True

        self._hotkey_listener = ActiveAppHotkeyListener(self._trigger_hotkey_from_thread)
        self._hotkey_listener.start()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self.subjects = self._load_subjects()
        self.subject_colors = {{}}
        self._ensure_colors()

        self.current_subject = None
        self.current_deck = None
        self.current_mode = None
        self.current_card = None
        self.draw_queue = []
        self.answered_current = False
        self.option_buttons = []

        self.card_box = None
        self.card_top_bar = None
        self.badge_lbl = None
        self.progress_lbl = None
        self.word_lbl = None
        self.sub_lbl = None
        self.options_frame = None
        self.test_input_frame = None
        self.answer_entry = None
        self.next_btn_wrap = None

        self.main_container = tk.Frame(self.root, bg=BG, padx=24, pady=18)
        self.main_container.pack(fill="both", expand=True)

        self.root.bind("1", lambda _e: self._on_hotkey(0))
        self.root.bind("2", lambda _e: self._on_hotkey(1))
        self.root.bind("3", lambda _e: self._on_hotkey(2))
        self.root.bind("<Return>", self._handle_return_key)

        self.show_subjects_screen()

    def _trigger_hotkey_from_thread(self):
        try:
            self.root.after(0, self.toggle_foreground_background)
        except Exception:
            pass

    def _get_hwnd(self):
        try:
            self.root.update_idletasks()
            hwnd = self.root.winfo_id()
            if sys.platform == "win32" and hwnd:
                return ctypes.windll.user32.GetAncestor(hwnd, 2) or hwnd
        except Exception:
            pass
        return None

    def _is_window_active_foreground(self) -> bool:
        if sys.platform != "win32":
            return self._in_foreground
        try:
            if self.root.state() == "iconic" or not self.root.winfo_viewable():
                return False
            fg = ctypes.windll.user32.GetForegroundWindow()
            hwnd = self._get_hwnd()
            return bool(fg and hwnd and fg == hwnd)
        except Exception:
            return self._in_foreground

    def bring_to_foreground(self):
        try:
            if self.root.state() == "iconic":
                self.root.deiconify()
            self.root.lift()
            self.root.attributes("-topmost", True)
            self.root.focus_force()
            if not self.always_on_top:
                self.root.after(150, lambda: self.root.attributes("-topmost", False))
            if sys.platform == "win32":
                hwnd = self._get_hwnd()
                if hwnd:
                    user32 = ctypes.windll.user32
                    SW_RESTORE = 9
                    user32.ShowWindow(hwnd, SW_RESTORE)
                    user32.SetForegroundWindow(hwnd)
            self._in_foreground = True
        except Exception:
            pass

    def send_to_background(self):
        try:
            if not self.always_on_top:
                self.root.attributes("-topmost", False)
            if sys.platform == "win32":
                hwnd = self._get_hwnd()
                if hwnd:
                    SW_MINIMIZE = 6
                    ctypes.windll.user32.ShowWindow(hwnd, SW_MINIMIZE)
            else:
                self.root.iconify()
            self._in_foreground = False
        except Exception:
            pass

    def toggle_foreground_background(self):
        if self._is_window_active_foreground():
            self.send_to_background()
        else:
            self.bring_to_foreground()

    def _on_close(self):
        self._hotkey_listener.stop()
        self.root.destroy()

    def toggle_topmost(self):
        self.always_on_top = not self.always_on_top
        self.root.attributes("-topmost", self.always_on_top)
        self._sync_topmost_btn()

    def _sync_topmost_btn(self):
        if self.topmost_btn is not None:
            if self.always_on_top:
                self.topmost_btn.config(
                    text="Navrch: ZAP",
                    bg="#0e2942",
                    fg=ACCENT_BLUE,
                    activebackground="#153b5e",
                    activeforeground=TEXT,
                )
                self._add_hover(self.topmost_btn, "#0e2942", "#153b5e")
            else:
                self.topmost_btn.config(
                    text="Navrch: VYP",
                    bg=PANEL_ALT,
                    fg=MUTED,
                    activebackground=PANEL_HOVER,
                    activeforeground=TEXT,
                )
                self._add_hover(self.topmost_btn, PANEL_ALT, PANEL_HOVER)

    def _make_topmost_btn(self, parent):
        btn = tk.Button(
            parent,
            text="",
            command=self.toggle_topmost,
            relief="flat",
            bd=0,
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=5,
            cursor="hand2",
            takefocus=0,
        )
        self.topmost_btn = btn
        self._sync_topmost_btn()
        return btn

    def _default_copy(self):
        return {{
            subj: {{deck: [dict(card) for card in cards] for deck, cards in decks.items()}}
            for subj, decks in DEFAULT_SUBJECTS.items()
        }}

    def _load_subjects(self):
        if DATA_FILE.exists():
            try:
                data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except (OSError, json.JSONDecodeError):
                messagebox.showwarning(
                    "Načtení dat",
                    f"Soubor {{DATA_FILE.name}} se nepodařilo načíst. Použijí se výchozí data.",
                )

        initial = self._default_copy()
        self._save_subjects(initial)
        return initial

    def _save_subjects(self, data=None):
        target = self.subjects if data is None else data
        APP_DIR.mkdir(parents=True, exist_ok=True)
        DATA_FILE.write_text(
            json.dumps(target, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def _ensure_colors(self):
        for idx, name in enumerate(self.subjects.keys()):
            if name not in self.subject_colors:
                self.subject_colors[name] = SUBJECT_PALETTE[idx % len(SUBJECT_PALETTE)]

    def _get_subject_color(self, name: str) -> str:
        self._ensure_colors()
        return self.subject_colors.get(name, ACCENT_BLUE)

    def _add_hover(self, widget: tk.Widget, normal_bg: str, hover_bg: str):
        widget.bind("<Enter>", lambda _e: widget.config(bg=hover_bg) if str(widget.cget("state")) != "disabled" else None)
        widget.bind("<Leave>", lambda _e: widget.config(bg=normal_bg) if str(widget.cget("state")) != "disabled" else None)

    def _clear_screen(self):
        self.topmost_btn = None
        self.card_box = None
        self.card_top_bar = None
        self.badge_lbl = None
        self.progress_lbl = None
        self.word_lbl = None
        self.sub_lbl = None
        self.options_frame = None
        self.test_input_frame = None
        self.answer_entry = None
        self.next_btn_wrap = None
        self.option_buttons = []
        for widget in self.main_container.winfo_children():
            widget.destroy()

    def _make_btn(self, parent, text, cmd, bg=PANEL, fg=TEXT, hover_bg=None, font_size=11, padx=16, pady=10, highlight=None):
        wrap = tk.Frame(parent, bg=highlight or BORDER, padx=1 if highlight else 0, pady=1 if highlight else 0)
        actual_hover = hover_bg or (PANEL_HOVER if bg == PANEL else bg)
        btn = tk.Button(
            wrap,
            text=text,
            command=cmd,
            bg=bg,
            fg=fg,
            activebackground=actual_hover,
            activeforeground=fg,
            relief="flat",
            bd=0,
            font=("Segoe UI", font_size, "bold"),
            padx=padx,
            pady=pady,
            cursor="hand2",
            takefocus=0,
        )
        btn.pack(fill="both", expand=True)
        self._add_hover(btn, bg, actual_hover)
        wrap.button = btn
        return wrap

    def _make_stat_pill(self, parent, text: str, accent: str = ACCENT_BLUE):
        pill = tk.Frame(parent, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1, padx=10, pady=4)
        dot = tk.Frame(pill, bg=accent, width=7, height=7)
        dot.pack(side="left", padx=(0, 7))
        tk.Label(pill, text=text, bg=SURFACE, fg=TEXT, font=("Segoe UI", 9, "bold")).pack(side="left")
        return pill

    def _add_placeholder(self, entry: tk.Entry, placeholder: str):
        entry.placeholder = placeholder
        entry.has_placeholder = True
        entry.delete(0, "end")
        entry.insert(0, placeholder)
        entry.config(fg=MUTED)

        def clear_placeholder(_e=None):
            if str(entry.cget("state")) == "disabled":
                return
            if entry.has_placeholder:
                entry.delete(0, "end")
                entry.config(fg=TEXT)
                entry.has_placeholder = False

        def restore_placeholder(_e=None):
            if str(entry.cget("state")) == "disabled":
                return
            if not entry.get().strip():
                entry.delete(0, "end")
                entry.insert(0, placeholder)
                entry.config(fg=MUTED)
                entry.has_placeholder = True

        entry.bind("<FocusIn>", clear_placeholder)
        entry.bind("<Button-1>", clear_placeholder)
        entry.bind("<FocusOut>", restore_placeholder)

    def _set_entry_text(self, entry: tk.Entry, text: str):
        entry.delete(0, "end")
        if text:
            entry.insert(0, text)
            entry.config(fg=TEXT)
            entry.has_placeholder = False
        else:
            placeholder = getattr(entry, "placeholder", "")
            if placeholder:
                entry.insert(0, placeholder)
                entry.config(fg=MUTED)
                entry.has_placeholder = True

    def _get_val(self, entry: tk.Entry) -> str:
        return "" if getattr(entry, "has_placeholder", False) else entry.get().strip()

    def _is_typing_in_any_entry(self) -> bool:
        return isinstance(self.root.focus_get(), tk.Entry)

    def _on_hotkey(self, idx: int):
        if (
            self.current_deck
            and self.current_mode == "quiz"
            and not self._is_typing_in_any_entry()
            and not self.answered_current
        ):
            if idx < len(self.option_buttons):
                self.option_buttons[idx].button.invoke()

    def _handle_return_key(self, _event=None):
        if not self.current_deck or not self.current_card:
            return "break"

        if self.current_mode == "test":
            if not self.answered_current:
                self.check_test_answer()
            else:
                self.next_card()
            return "break"

        if self.current_mode == "quiz":
            if self.answered_current:
                self.next_card()
            return "break"

        return None

    def _refill_queue(self, cards: list):
        self.draw_queue = list(cards)
        random.shuffle(self.draw_queue)
        if len(self.draw_queue) > 1 and self.draw_queue[-1] is self.current_card:
            self.draw_queue[-1], self.draw_queue[0] = self.draw_queue[0], self.draw_queue[-1]

    def show_subjects_screen(self):
        self.current_subject = None
        self.current_deck = None
        self.current_mode = None
        self.current_card = None
        self.draw_queue = []
        self._ensure_colors()
        self._clear_screen()

        total_subjects = len(self.subjects)
        total_decks = sum(len(decks) for decks in self.subjects.values())
        total_cards = sum(
            len(cards)
            for decks in self.subjects.values()
            for cards in decks.values()
        )

        header = tk.Frame(self.main_container, bg=BG)
        header.pack(fill="x", pady=(0, 16))

        left_head = tk.Frame(header, bg=BG)
        left_head.pack(side="left", fill="x", expand=True)

        tk.Label(
            left_head,
            text="Předměty",
            bg=BG,
            fg=TEXT,
            font=("Segoe UI", 25, "bold"),
        ).pack(anchor="w")

        tk.Label(
            left_head,
            text="Alt+G přepne popředí / pozadí • Vyber předmět.",
            bg=BG,
            fg=MUTED,
            font=("Segoe UI", 10),
        ).pack(anchor="w", pady=(2, 0))

        right_head = tk.Frame(header, bg=BG)
        right_head.pack(side="right", anchor="n")

        self._make_topmost_btn(right_head).pack(anchor="e", pady=(0, 6))

        stats_row = tk.Frame(right_head, bg=BG)
        stats_row.pack(anchor="e")
        self._make_stat_pill(stats_row, f"{{total_subjects}} předmětů", ACCENT_BLUE).pack(side="left", padx=(0, 6))
        self._make_stat_pill(stats_row, f"{{total_decks}} balíčků", ACCENT_PURPLE).pack(side="left", padx=(0, 6))
        self._make_stat_pill(stats_row, f"{{total_cards}} karet", ACCENT_GREEN).pack(side="left")

        grid = tk.Frame(self.main_container, bg=BG)
        grid.pack(fill="both", expand=True)

        items = list(self.subjects.keys()) + ["__ADD_SUBJECT__"]
        for idx, name in enumerate(items):
            row = idx // 2
            col = idx % 2
            grid.columnconfigure(col, weight=1, uniform="subj")

            if name == "__ADD_SUBJECT__":
                add_wrap = tk.Frame(grid, bg=ACCENT_BLUE, padx=1, pady=1)
                add_btn = tk.Button(
                    add_wrap,
                    text="+  Přidat nový předmět",
                    command=lambda: self._open_inline_creator(add_box, "Např. Dějepis, Fyzika...", self._create_subject),
                    bg="#0e2942",
                    fg=ACCENT_BLUE,
                    activebackground="#153b5e",
                    activeforeground=TEXT,
                    relief="flat",
                    bd=0,
                    font=("Segoe UI", 13, "bold"),
                    pady=22,
                    cursor="hand2",
                    takefocus=0,
                )
                add_btn.pack(fill="both", expand=True)
                self._add_hover(add_btn, "#0e2942", "#153b5e")
                tile = add_wrap
            else:
                color = self._get_subject_color(name)
                decks = self.subjects[name]
                deck_count = len(decks)
                card_count = sum(len(c) for c in decks.values())

                card = tk.Frame(grid, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
                tk.Frame(card, bg=color, height=4).pack(fill="x")

                body = tk.Frame(card, bg=PANEL, padx=16, pady=12)
                body.pack(fill="both", expand=True)

                open_btn = tk.Button(
                    body,
                    text=name,
                    command=lambda s=name: self.show_decks_screen(s),
                    bg=PANEL,
                    fg=TEXT,
                    activebackground=PANEL_HOVER,
                    activeforeground=TEXT,
                    relief="flat",
                    bd=0,
                    font=("Segoe UI", 15, "bold"),
                    anchor="w",
                    cursor="hand2",
                    takefocus=0,
                )
                open_btn.pack(fill="x")
                self._add_hover(open_btn, PANEL, PANEL_HOVER)

                meta_lbl = tk.Label(
                    body,
                    text=f"{{deck_count}} balíčků  •  {{card_count}} karet",
                    bg=PANEL,
                    fg=MUTED,
                    font=("Segoe UI", 10),
                    anchor="w",
                )
                meta_lbl.pack(fill="x", pady=(4, 10))

                foot = tk.Frame(body, bg=PANEL)
                foot.pack(fill="x", side="bottom")

                enter_btn = tk.Button(
                    foot,
                    text="Otevřít →",
                    command=lambda s=name: self.show_decks_screen(s),
                    bg=PANEL_ALT,
                    fg=color,
                    activebackground=PANEL_HOVER,
                    activeforeground=TEXT,
                    relief="flat",
                    bd=0,
                    font=("Segoe UI", 9, "bold"),
                    padx=12,
                    pady=6,
                    cursor="hand2",
                    takefocus=0,
                )
                enter_btn.pack(side="left")
                self._add_hover(enter_btn, PANEL_ALT, PANEL_HOVER)

                del_btn = tk.Button(
                    foot,
                    text="Smazat",
                    command=lambda s=name: self._delete_subject(s),
                    bg=PANEL_ALT,
                    fg=ACCENT_RED,
                    activebackground="#3b1620",
                    activeforeground="#fecaca",
                    relief="flat",
                    bd=0,
                    font=("Segoe UI", 9, "bold"),
                    padx=10,
                    pady=6,
                    cursor="hand2",
                    takefocus=0,
                )
                del_btn.pack(side="right")
                self._add_hover(del_btn, PANEL_ALT, "#3b1620")

                tile = card

            tile.grid(row=row, column=col, sticky="nsew", padx=8, pady=8)

        add_box = tk.Frame(
            self.main_container,
            bg=PANEL,
            highlightbackground=ACCENT_BLUE,
            highlightthickness=1,
            padx=14,
            pady=12,
        )
        add_box.pack(fill="x", padx=8, pady=(12, 0))
        add_box.pack_forget()

    def _delete_subject(self, name: str):
        if name not in self.subjects:
            return
        ok = messagebox.askyesno(
            "Smazat předmět",
            f"Opravdu chceš smazat předmět '{{name}}' včetně všech jeho balíčků a karet?",
            parent=self.root,
        )
        if not ok:
            return
        del self.subjects[name]
        self.subject_colors.pop(name, None)
        self._save_subjects()
        self.show_subjects_screen()

    def _open_inline_creator(self, container: tk.Frame, placeholder: str, on_submit):
        for child in container.winfo_children():
            child.destroy()
        container.pack(fill="x", padx=8, pady=(12, 0))

        entry = tk.Entry(
            container,
            bg=BG,
            fg=TEXT,
            insertbackground=TEXT,
            relief="flat",
            font=("Segoe UI", 11),
        )
        entry.pack(side="left", expand=True, fill="x", ipady=8, padx=(0, 10))
        self._add_placeholder(entry, placeholder)

        def submit(_e=None):
            val = self._get_val(entry)
            if not val:
                return "break"
            on_submit(val)
            return "break"

        self._make_btn(
            container,
            "Přidat",
            submit,
            bg=ACCENT_GREEN,
            fg="#052e16",
            hover_bg="#34d399",
            font_size=10,
            padx=14,
            pady=7,
        ).pack(side="left", padx=(0, 6))

        self._make_btn(
            container,
            "Zrušit",
            container.pack_forget,
            bg=SURFACE,
            fg=MUTED,
            hover_bg=PANEL_ALT,
            font_size=10,
            padx=12,
            pady=7,
        ).pack(side="left")

        entry.focus_set()
        entry.bind("<Return>", submit)

    def _create_subject(self, name: str):
        if name not in self.subjects:
            self.subjects[name] = {{}}
            self._save_subjects()
        self.show_decks_screen(name)

    def show_decks_screen(self, subject_name: str):
        self.current_subject = subject_name
        self.current_deck = None
        self.current_mode = None
        self.current_card = None
        self.draw_queue = []
        self._clear_screen()

        subj_color = self._get_subject_color(subject_name)
        decks = self.subjects[subject_name]
        total_cards = sum(len(c) for c in decks.values())

        top = tk.Frame(self.main_container, bg=BG)
        top.pack(fill="x", pady=(0, 6))

        self._make_btn(
            top,
            "← Předměty",
            self.show_subjects_screen,
            bg=PANEL,
            fg=TEXT,
            font_size=10,
            padx=12,
            pady=6,
        ).pack(side="left")

        title_wrap = tk.Frame(top, bg=subj_color, padx=12, pady=3)
        title_wrap.pack(side="left", padx=(12, 0))
        tk.Label(
            title_wrap,
            text=subject_name,
            bg=subj_color,
            fg="#080d1a",
            font=("Segoe UI", 14, "bold"),
        ).pack()

        right_top = tk.Frame(top, bg=BG)
        right_top.pack(side="right")
        self._make_topmost_btn(right_top).pack(side="left", padx=(0, 8))
        self._make_stat_pill(right_top, f"{{len(decks)}} balíčků  •  {{total_cards}} karet", subj_color).pack(side="left")

        tk.Label(
            self.main_container,
            text="Vyber balíček ke cvičení, uprav jeho karty nebo vytvoř nový.",
            bg=BG,
            fg=MUTED,
            font=("Segoe UI", 10),
        ).pack(anchor="w", pady=(8, 12))

        grid = tk.Frame(self.main_container, bg=BG)
        grid.pack(fill="both", expand=True)

        items = list(decks.keys()) + ["__ADD_DECK__"]
        for idx, deck_name in enumerate(items):
            row = idx // 2
            col = idx % 2
            grid.columnconfigure(col, weight=1, uniform="deck")

            if deck_name == "__ADD_DECK__":
                add_wrap = tk.Frame(grid, bg=ACCENT_GREEN, padx=1, pady=1)
                add_btn = tk.Button(
                    add_wrap,
                    text="+  Vytvořit nový balíček",
                    command=lambda: self._open_inline_creator(add_box, "Název nového balíčku...", self._create_deck),
                    bg="#0c2e1d",
                    fg=ACCENT_GREEN,
                    activebackground="#12452b",
                    activeforeground=TEXT,
                    relief="flat",
                    bd=0,
                    font=("Segoe UI", 13, "bold"),
                    pady=22,
                    cursor="hand2",
                    takefocus=0,
                )
                add_btn.pack(fill="both", expand=True)
                self._add_hover(add_btn, "#0c2e1d", "#12452b")
                tile = add_wrap
            else:
                cnt = len(decks[deck_name])
                card = tk.Frame(grid, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
                tk.Frame(card, bg=subj_color, height=4).pack(fill="x")

                body = tk.Frame(card, bg=PANEL, padx=16, pady=12)
                body.pack(fill="both", expand=True)

                open_btn = tk.Button(
                    body,
                    text=deck_name,
                    command=lambda d=deck_name: self.show_deck_mode_screen(subject_name, d),
                    bg=PANEL,
                    fg=TEXT,
                    activebackground=PANEL_HOVER,
                    activeforeground=TEXT,
                    relief="flat",
                    bd=0,
                    font=("Segoe UI", 14, "bold"),
                    anchor="w",
                    cursor="hand2",
                    takefocus=0,
                )
                open_btn.pack(fill="x")
                self._add_hover(open_btn, PANEL, PANEL_HOVER)

                tk.Label(
                    body,
                    text=f"{{cnt}} karet připraveno",
                    bg=PANEL,
                    fg=MUTED,
                    font=("Segoe UI", 10),
                    anchor="w",
                ).pack(fill="x", pady=(4, 10))

                actions = tk.Frame(body, bg=PANEL)
                actions.pack(fill="x", side="bottom")

                edit_btn = tk.Button(
                    actions,
                    text="Editace karet",
                    command=lambda d=deck_name: self.open_deck_editor(subject_name, d),
                    bg=PANEL_ALT,
                    fg=subj_color,
                    activebackground=PANEL_HOVER,
                    activeforeground=TEXT,
                    relief="flat",
                    bd=0,
                    font=("Segoe UI", 9, "bold"),
                    padx=12,
                    pady=6,
                    cursor="hand2",
                    takefocus=0,
                )
                edit_btn.pack(side="left")
                self._add_hover(edit_btn, PANEL_ALT, PANEL_HOVER)

                del_btn = tk.Button(
                    actions,
                    text="Smazat",
                    command=lambda d=deck_name: self._delete_deck(subject_name, d),
                    bg=PANEL_ALT,
                    fg=ACCENT_RED,
                    activebackground="#3b1620",
                    activeforeground="#fecaca",
                    relief="flat",
                    bd=0,
                    font=("Segoe UI", 9, "bold"),
                    padx=10,
                    pady=6,
                    cursor="hand2",
                    takefocus=0,
                )
                del_btn.pack(side="right")
                self._add_hover(del_btn, PANEL_ALT, "#3b1620")

                tile = card

            tile.grid(row=row, column=col, sticky="nsew", padx=8, pady=8)

        add_box = tk.Frame(
            self.main_container,
            bg=PANEL,
            highlightbackground=ACCENT_GREEN,
            highlightthickness=1,
            padx=14,
            pady=12,
        )
        add_box.pack(fill="x", padx=8, pady=(12, 0))
        add_box.pack_forget()

    def _delete_deck(self, subject_name: str, deck_name: str):
        decks = self.subjects.get(subject_name, {{}})
        if deck_name not in decks:
            return
        ok = messagebox.askyesno(
            "Smazat balíček",
            f"Opravdu chceš smazat balíček '{{deck_name}}' v předmětu '{{subject_name}}'?",
            parent=self.root,
        )
        if not ok:
            return
        del decks[deck_name]
        self._save_subjects()
        self.show_decks_screen(subject_name)

    def _create_deck(self, deck_name: str):
        decks = self.subjects[self.current_subject]
        if deck_name not in decks:
            decks[deck_name] = []
            self._save_subjects()
        self.show_deck_mode_screen(self.current_subject, deck_name)

    def open_deck_editor(self, subject_name: str, deck_name: str):
        subj_color = self._get_subject_color(subject_name)
        cards = self.subjects[subject_name][deck_name]

        win = tk.Toplevel(self.root)
        win.title(f"Editace — {{deck_name}}")
        win.geometry("580x460")
        win.minsize(460, 380)
        win.configure(bg=BG)
        win.attributes("-topmost", self.always_on_top)
        win.transient(self.root)
        win.grab_set()

        wrapper = tk.Frame(win, bg=BG, padx=22, pady=18)
        wrapper.pack(fill="both", expand=True)

        head = tk.Frame(wrapper, bg=BG)
        head.pack(fill="x", pady=(0, 14))

        tk.Label(
            head,
            text=f"{{subject_name}}  /  {{deck_name}}",
            bg=BG,
            fg=subj_color,
            font=("Segoe UI", 16, "bold"),
        ).pack(side="left")

        count_lbl = tk.Label(
            head,
            text="",
            bg=SURFACE,
            fg=TEXT,
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=4,
        )
        count_lbl.pack(side="right")

        add_row = tk.Frame(wrapper, bg=PANEL, highlightbackground=BORDER, highlightthickness=1, padx=12, pady=12)
        add_row.pack(fill="x", pady=(0, 12))

        q_entry = tk.Entry(add_row, bg=BG, fg=TEXT, insertbackground=TEXT, relief="flat", font=("Segoe UI", 10))
        q_entry.pack(side="left", expand=True, fill="x", ipady=7, padx=(0, 8))
        self._add_placeholder(q_entry, "Otázka / slovíčko...")

        a_entry = tk.Entry(add_row, bg=BG, fg=TEXT, insertbackground=TEXT, relief="flat", font=("Segoe UI", 10))
        a_entry.pack(side="left", expand=True, fill="x", ipady=7, padx=(0, 8))
        self._add_placeholder(a_entry, "Odpověď / překlad...")

        listbox = tk.Listbox(
            wrapper,
            bg=PANEL,
            fg=TEXT,
            selectbackground=subj_color,
            selectforeground="#080d1a",
            relief="flat",
            highlightthickness=1,
            highlightbackground=BORDER,
            font=("Segoe UI", 10),
            activestyle="none",
        )
        listbox.pack(fill="both", expand=True, pady=(0, 12))

        def refresh_list():
            listbox.delete(0, "end")
            for idx, c in enumerate(cards, start=1):
                listbox.insert("end", f"  {{idx}}.   {{c['q']}}   →   {{c['a']}}")
            count_lbl.config(text=f"{{len(cards)}} karet")

        def add_item(_e=None):
            q = self._get_val(q_entry)
            a = self._get_val(a_entry)
            if not q or not a:
                return "break"
            cards.append({{"q": q, "a": a}})
            self._save_subjects()
            self._set_entry_text(q_entry, "")
            self._set_entry_text(a_entry, "")
            q_entry.focus_set()
            refresh_list()
            return "break"

        def del_item():
            sel = listbox.curselection()
            if not sel:
                messagebox.showinfo("Výběr", "Vyber položku, kterou chceš smazat.", parent=win)
                return
            card = cards[sel[0]]
            ok = messagebox.askyesno(
                "Smazat kartu",
                f"Opravdu chceš smazat kartu '{{card['q']}} → {{card['a']}}'?",
                parent=win,
            )
            if not ok:
                return
            cards.pop(sel[0])
            self._save_subjects()
            refresh_list()

        def close_editor():
            win.destroy()
            self.show_decks_screen(subject_name)

        self._make_btn(
            add_row,
            "+ Přidat",
            add_item,
            bg=ACCENT_BLUE,
            fg="#06283d",
            hover_bg="#7dd3fc",
            font_size=10,
            padx=14,
            pady=7,
        ).pack(side="left")
        a_entry.bind("<Return>", add_item)

        bottom = tk.Frame(wrapper, bg=BG)
        bottom.pack(fill="x")

        self._make_btn(
            bottom,
            "Smazat vybrané",
            del_item,
            bg=PANEL,
            fg=ACCENT_RED,
            hover_bg="#3b1620",
            font_size=10,
            padx=14,
            pady=8,
            highlight=ACCENT_RED,
        ).pack(side="left")

        self._make_btn(
            bottom,
            "Hotovo",
            close_editor,
            bg=ACCENT_GREEN,
            fg="#052e16",
            hover_bg="#34d399",
            font_size=10,
            padx=18,
            pady=8,
        ).pack(side="right")

        win.protocol("WM_DELETE_WINDOW", close_editor)
        refresh_list()

    def show_deck_mode_screen(self, subject_name: str, deck_name: str):
        self.current_subject = subject_name
        self.current_deck = deck_name
        self.current_mode = None
        self.current_card = None
        self.draw_queue = []
        self._clear_screen()

        subj_color = self._get_subject_color(subject_name)
        cnt = len(self.subjects[subject_name][deck_name])

        top = tk.Frame(self.main_container, bg=BG)
        top.pack(fill="x", pady=(0, 8))

        self._make_btn(
            top,
            "← Balíčky",
            lambda: self.show_decks_screen(subject_name),
            bg=PANEL,
            fg=TEXT,
            font_size=10,
            padx=12,
            pady=6,
        ).pack(side="left")

        tk.Label(
            top,
            text=f"{{subject_name}}  /  {{deck_name}}",
            bg=BG,
            fg=subj_color,
            font=("Segoe UI", 18, "bold"),
        ).pack(side="left", padx=(14, 0))

        right_top = tk.Frame(top, bg=BG)
        right_top.pack(side="right")
        self._make_topmost_btn(right_top).pack(side="left", padx=(0, 8))
        self._make_stat_pill(right_top, f"{{cnt}} karet", subj_color).pack(side="left")

        tk.Label(
            self.main_container,
            text="Vyber, jak si chceš balíček procvičit.",
            bg=BG,
            fg=MUTED,
            font=("Segoe UI", 10),
        ).pack(anchor="w", pady=(6, 16))

        grid = tk.Frame(self.main_container, bg=BG)
        grid.pack(fill="both", expand=True)
        grid.columnconfigure(0, weight=1, uniform="mode")
        grid.columnconfigure(1, weight=1, uniform="mode")
        grid.rowconfigure(0, weight=1)

        quiz_card = tk.Frame(grid, bg=PANEL, highlightbackground=ACCENT_BLUE, highlightthickness=1)
        tk.Frame(quiz_card, bg=ACCENT_BLUE, height=5).pack(fill="x")
        quiz_btn = tk.Button(
            quiz_card,
            text="QUIZ\\n\\nVýběr ze 3 možností\\nKlávesy 1–3 pro rychlou volbu",
            command=lambda: self.show_practice_screen(subject_name, deck_name, "quiz"),
            bg=PANEL,
            fg=TEXT,
            activebackground=PANEL_HOVER,
            activeforeground=TEXT,
            relief="flat",
            bd=0,
            font=("Segoe UI", 13, "bold"),
            cursor="hand2",
            takefocus=0,
        )
        quiz_btn.pack(fill="both", expand=True, padx=16, pady=16)
        self._add_hover(quiz_btn, PANEL, PANEL_HOVER)
        quiz_card.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)

        test_card = tk.Frame(grid, bg=PANEL, highlightbackground=ACCENT_PURPLE, highlightthickness=1)
        tk.Frame(test_card, bg=ACCENT_PURPLE, height=5).pack(fill="x")
        test_btn = tk.Button(
            test_card,
            text="TEST\\n\\nNapíšeš odpověď sám\\nEnter pro kontrolu i další kartu",
            command=lambda: self.show_practice_screen(subject_name, deck_name, "test"),
            bg=PANEL,
            fg=TEXT,
            activebackground=PANEL_HOVER,
            activeforeground=TEXT,
            relief="flat",
            bd=0,
            font=("Segoe UI", 13, "bold"),
            cursor="hand2",
            takefocus=0,
        )
        test_btn.pack(fill="both", expand=True, padx=16, pady=16)
        self._add_hover(test_btn, PANEL, PANEL_HOVER)
        test_card.grid(row=0, column=1, sticky="nsew", padx=8, pady=8)

    def show_practice_screen(self, subject_name: str, deck_name: str, mode: str):
        self.current_subject = subject_name
        self.current_deck = deck_name
        self.current_mode = mode
        self.current_card = None
        self.draw_queue = []
        self.answered_current = False
        self._clear_screen()

        subj_color = self._get_subject_color(subject_name)
        mode_accent = ACCENT_BLUE if mode == "quiz" else ACCENT_PURPLE
        mode_label = "QUIZ" if mode == "quiz" else "TEST"

        top = tk.Frame(self.main_container, bg=BG)
        top.pack(fill="x", pady=(0, 12))

        self._make_btn(
            top,
            "← Režimy",
            lambda: self.show_deck_mode_screen(subject_name, deck_name),
            bg=PANEL,
            fg=TEXT,
            font_size=10,
            padx=12,
            pady=6,
        ).pack(side="left")

        tk.Label(
            top,
            text=f"{{subject_name}}  /  {{deck_name}}",
            bg=BG,
            fg=subj_color,
            font=("Segoe UI", 17, "bold"),
        ).pack(side="left", padx=(14, 0))

        right_top = tk.Frame(top, bg=BG)
        right_top.pack(side="right")
        self._make_topmost_btn(right_top).pack(side="left", padx=(0, 8))
        self._make_stat_pill(right_top, mode_label, mode_accent).pack(side="left")

        self.card_box = tk.Frame(
            self.main_container,
            bg=PANEL,
            highlightbackground=subj_color,
            highlightthickness=2,
        )
        self.card_box.pack(fill="both", expand=True, pady=(0, 12))

        self.card_top_bar = tk.Frame(self.card_box, bg=PANEL, padx=18, pady=10)
        self.card_top_bar.pack(fill="x")

        self.badge_lbl = tk.Label(
            self.card_top_bar,
            text="OTÁZKA",
            bg=SURFACE,
            fg=subj_color,
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=3,
        )
        self.badge_lbl.pack(side="left")

        self.progress_lbl = tk.Label(
            self.card_top_bar,
            text="",
            bg=PANEL,
            fg=MUTED,
            font=("Segoe UI", 9, "bold"),
        )
        self.progress_lbl.pack(side="right")

        self.word_lbl = tk.Label(
            self.card_box,
            text="",
            bg=PANEL,
            fg=TEXT,
            font=("Segoe UI", 25, "bold"),
            wraplength=660,
            justify="center",
        )
        self.word_lbl.pack(expand=True, padx=24)

        self.sub_lbl = tk.Label(
            self.card_box,
            text="",
            bg=PANEL,
            fg=MUTED,
            font=("Segoe UI", 11, "bold"),
            wraplength=660,
            justify="center",
        )
        self.sub_lbl.pack(pady=(0, 16))

        self.options_frame = tk.Frame(self.main_container, bg=BG)
        self.options_frame.pack(fill="x")

        self.test_input_frame = tk.Frame(
            self.main_container,
            bg=PANEL,
            highlightbackground=BORDER,
            highlightthickness=1,
            padx=12,
            pady=10,
        )
        self.answer_entry = tk.Entry(
            self.test_input_frame,
            bg=BG,
            fg=TEXT,
            insertbackground=TEXT,
            relief="flat",
            font=("Segoe UI", 11),
        )
        self.answer_entry.pack(side="left", expand=True, fill="x", ipady=8, padx=(0, 10))
        self._add_placeholder(self.answer_entry, "Napiš odpověď...")

        self._make_btn(
            self.test_input_frame,
            "Zkontrolovat",
            self.check_test_answer,
            bg=ACCENT_BLUE,
            fg="#06283d",
            hover_bg="#7dd3fc",
            font_size=10,
            padx=16,
            pady=8,
        ).pack(side="left")

        if mode == "test":
            self.test_input_frame.pack(fill="x")

        self.next_btn_wrap = self._make_btn(
            self.main_container,
            "Další karta →",
            self.next_card,
            bg=ACCENT_BLUE,
            fg="#06283d",
            hover_bg="#7dd3fc",
            font_size=11,
            pady=10,
        )

        self.next_card()

    def _get_cards(self):
        return self.subjects[self.current_subject][self.current_deck]

    def _build_options_for_card(self, target_card: dict, all_cards: list):
        for w in self.options_frame.winfo_children():
            w.destroy()
        self.option_buttons = []

        subj_color = self._get_subject_color(self.current_subject)
        num_choices = min(3, len(all_cards))

        other_answers = []
        seen = {{_norm(target_card["a"])}}
        others = [c for c in all_cards if c is not target_card]
        random.shuffle(others)

        for c in others:
            n = _norm(c["a"])
            if n not in seen:
                seen.add(n)
                other_answers.append(c["a"])
            if len(other_answers) >= num_choices - 1:
                break

        choices = [target_card["a"]] + other_answers
        random.shuffle(choices)

        for idx, ans_text in enumerate(choices):
            wrap = self._make_btn(
                self.options_frame,
                f"[{{idx + 1}}]   {{ans_text}}",
                lambda _c=None: None,
                bg=PANEL,
                fg=TEXT,
                hover_bg=PANEL_HOVER,
                font_size=11,
                pady=10,
                highlight=subj_color,
            )
            wrap.button.config(command=lambda chosen=ans_text, w_ref=wrap: self._choose_option(chosen, w_ref))
            wrap.pack(fill="x", pady=4)
            self.option_buttons.append(wrap)

    def _choose_option(self, chosen_text: str, chosen_wrap):
        if not self.current_card or self.answered_current:
            return

        self.answered_current = True
        correct_ans = self.current_card["a"]
        is_right = _is_answer_correct(chosen_text, correct_ans)

        for wrap in self.option_buttons:
            wrap.button.config(state="disabled", cursor="arrow")
            btn_txt = wrap.button.cget("text")
            raw_ans = btn_txt.split("]   ", 1)[1] if "]   " in btn_txt else btn_txt

            if _is_answer_correct(raw_ans, correct_ans):
                wrap.config(bg=ACCENT_GREEN)
                wrap.button.config(bg="#14532d", fg="#dcfce7", disabledforeground="#dcfce7")
            elif wrap is chosen_wrap and not is_right:
                wrap.config(bg=ACCENT_RED)
                wrap.button.config(bg="#7f1d1d", fg="#fee2e2", disabledforeground="#fee2e2")
            else:
                wrap.config(bg=BORDER)
                wrap.button.config(bg=PANEL, fg=MUTED, disabledforeground=MUTED)

        self._apply_result_visuals(
            is_right=is_right,
            correct_ans=correct_ans,
            detail_text=f"Tvoje volba: {{chosen_text}}",
        )

    def check_test_answer(self):
        if not self.current_card or self.answered_current or not self.answer_entry:
            return

        user_ans = self._get_val(self.answer_entry)
        if not user_ans:
            return

        self.answered_current = True
        correct_ans = self.current_card["a"]
        is_right = _is_answer_correct(user_ans, correct_ans)
        self.answer_entry.config(state="disabled")

        self._apply_result_visuals(
            is_right=is_right,
            correct_ans=correct_ans,
            detail_text=f"Tvoje odpověď: {{user_ans}}",
        )

    def _apply_result_visuals(self, is_right: bool, correct_ans: str, detail_text: str):
        if is_right:
            self.card_box.config(bg=PANEL_ALT, highlightbackground=ACCENT_GREEN)
            self.card_top_bar.config(bg=PANEL_ALT)
            self.badge_lbl.config(bg="#14532d", fg="#86efac", text="SPRÁVNĚ")
            self.progress_lbl.config(bg=PANEL_ALT, fg=ACCENT_GREEN)
            self.word_lbl.config(bg=PANEL_ALT, fg=TEXT, text=correct_ans)
            self.sub_lbl.config(bg=PANEL_ALT, fg="#86efac", text=f"Otázka: {{self.current_card['q']}}  •  {{detail_text}}")
        else:
            self.card_box.config(bg=PANEL_ALT, highlightbackground=ACCENT_RED)
            self.card_top_bar.config(bg=PANEL_ALT)
            self.badge_lbl.config(bg="#7f1d1d", fg="#fca5a5", text="ŠPATNĚ")
            self.progress_lbl.config(bg=PANEL_ALT, fg=ACCENT_RED)
            self.word_lbl.config(bg=PANEL_ALT, fg=TEXT, text=f"Správně: {{correct_ans}}")
            self.sub_lbl.config(bg=PANEL_ALT, fg="#fca5a5", text=detail_text)

        if self.next_btn_wrap:
            self.next_btn_wrap.pack(fill="x", pady=(10, 0))

    def next_card(self):
        cards = self._get_cards()
        self.answered_current = False

        if self.next_btn_wrap:
            self.next_btn_wrap.pack_forget()

        if self.answer_entry:
            self.answer_entry.config(state="normal")
            self._set_entry_text(self.answer_entry, "")

        if not cards:
            self.current_card = None
            self.draw_queue = []
            for w in self.options_frame.winfo_children():
                w.destroy()
            self.option_buttons = []
            if self.test_input_frame:
                self.test_input_frame.pack_forget()
            self.card_box.config(bg=PANEL, highlightbackground=BORDER)
            self.card_top_bar.config(bg=PANEL)
            self.badge_lbl.config(bg=SURFACE, fg=MUTED, text="PRÁZDNÝ BALÍČEK")
            self.progress_lbl.config(bg=PANEL, text="")
            self.word_lbl.config(bg=PANEL, fg=TEXT, text="Přidej karty přes tlačítko Editace karet u balíčku.")
            self.sub_lbl.config(bg=PANEL, text="")
            return

        valid_queue = [c for c in self.draw_queue if c in cards]
        if not valid_queue:
            self._refill_queue(cards)
            valid_queue = self.draw_queue

        self.current_card = valid_queue.pop()
        self.draw_queue = valid_queue
        remaining_in_round = len(self.draw_queue) + 1

        subj_color = self._get_subject_color(self.current_subject)
        self.card_box.config(bg=PANEL, highlightbackground=subj_color)
        self.card_top_bar.config(bg=PANEL)
        self.badge_lbl.config(bg=SURFACE, fg=subj_color, text="OTÁZKA")
        self.progress_lbl.config(bg=PANEL, fg=MUTED, text=f"Zbývá v kole: {{remaining_in_round}} / {{len(cards)}}")
        self.word_lbl.config(bg=PANEL, fg=TEXT, text=self.current_card["q"])
        self.sub_lbl.config(bg=PANEL, text="")

        if self.current_mode == "quiz":
            self._build_options_for_card(self.current_card, cards)
        elif self.current_mode == "test" and self.answer_entry:
            self.answer_entry.focus_set()


if __name__ == "__main__":
    root = tk.Tk()
    FlashcardsApp(root)
    root.mainloop()
'''


def install_app():
    root = tk.Tk()
    root.withdraw()

    messagebox.showinfo(
        INSTALL_DIR_NAME,
        f"Vyber složku, kam se nainstaluje aplikace '{INSTALL_DIR_NAME}'.",
        parent=root,
    )

    selected = filedialog.askdirectory(
        title=f"Vyber cílovou složku pro instalaci ({INSTALL_DIR_NAME})",
        initialdir=str(Path.home() / "Documents"),
        parent=root,
    )

    if not selected:
        messagebox.showinfo(INSTALL_DIR_NAME, "Instalace byla zrušena.", parent=root)
        root.destroy()
        return

    parent_dir = Path(selected).resolve()
    install_dir = parent_dir if parent_dir.name == INSTALL_DIR_NAME else parent_dir / INSTALL_DIR_NAME
    install_dir.mkdir(parents=True, exist_ok=True)

    app_script_path = install_dir / APP_SCRIPT_NAME
    app_script_path.write_text(_build_installed_app_code(), encoding="utf-8")

    data_file_path = install_dir / DATA_FILE_NAME
    if not data_file_path.exists():
        data_file_path.write_text(
            json.dumps(
                {
                    subj: {deck: [dict(card) for card in cards] for deck, cards in decks.items()}
                    for subj, decks in DEFAULT_SUBJECTS.items()
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    _write_uninstaller(install_dir)

    want_shortcut = messagebox.askyesno(
        INSTALL_DIR_NAME,
        f"Aplikace se nainstaluje do:\n{install_dir}\n\n"
        f"Chceš vytvořit zástupce '{INSTALL_DIR_NAME}' na ploše?",
        parent=root,
    )

    python_exe = _get_python_launcher()
    shortcut_status = ""
    if want_shortcut:
        ok, err = _create_desktop_shortcut(python_exe, app_script_path, install_dir)
        if ok:
            shortcut_status = f"\nZástupce '{INSTALL_DIR_NAME}' byl vytvořen na ploše."
        else:
            shortcut_status = f"\nZástupce se nepodařilo vytvořit ({err or 'chyba'})."

    messagebox.showinfo(
        INSTALL_DIR_NAME,
        f"Instalace dokončena:\n{install_dir}{shortcut_status}\n\n"
        f"Pro snadné odinstalování stačí zavřít aplikaci a spustit:\n{install_dir / UNINSTALL_BAT_NAME}",
        parent=root,
    )
    root.destroy()


if __name__ == "__main__":
    install_app()