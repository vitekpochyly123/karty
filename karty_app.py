import ctypes, json, random, shutil, subprocess, sys, threading, time, unicodedata
from ctypes import wintypes
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog

BG, SURFACE, PANEL, PANEL_ALT, PANEL_HOVER, BORDER = "#080d1a", "#0f172a", "#152036", "#1d2c49", "#233558", "#2b3f63"
TEXT, MUTED = "#f8fafc", "#94a3b8"
BLUE, GREEN, RED, PURPLE, AMBER, PINK = "#38bdf8", "#22c55e", "#ef4444", "#a855f7", "#f59e0b", "#ec4899"
PALETTE = [BLUE, PURPLE, PINK, AMBER, GREEN]

DEFAULT_SUBJECTS = {
    "Chemie": {
        "Prvky": [{"q": "Na", "a": "sodík"}, {"q": "Au", "a": "zlato"}, {"q": "Fe", "a": "železo"}, {"q": "Cu", "a": "měď"}],
        "Kyseliny": [{"q": "HCl", "a": "kyselina chlorovodíková"}, {"q": "H2SO4", "a": "kyselina sírová"}],
    },
    "Angličtina": {
        "Slovesa": [{"q": "to postpone", "a": "odložit"}, {"q": "to accomplish", "a": "dokázat, splnit"}, {"q": "to require", "a": "vyžadovat"}, {"q": "to avoid", "a": "vyhnout se"}],
        "Přídavná jména": [{"q": "reliable", "a": "spolehlivý"}, {"q": "crucial", "a": "klíčový"}],
    },
}

APP_TITLE, FOLDER_NAME, SCRIPT_NAME = "Karty", "KARTY", "karty_app.py"
DATA_FILE, CFG_FILE = "subjects.json", "karty_config.json"
SRC_SCRIPT = Path(__file__).resolve()


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower().strip())
    return " ".join("".join(c for c in s if unicodedata.category(c) != "Mn").split())


def _is_correct(user_in: str, expected: str) -> bool:
    u = _norm(user_in)
    if not u:
        return False
    variants = []
    for part in expected.replace("/", ",").split(","):
        p = part.strip()
        if p:
            variants.append(_norm(p))
            no_par = " ".join(w for w in p.split() if not (w.startswith("(") and w.endswith(")"))).strip()
            if no_par:
                variants.append(_norm(no_par))
    return u in variants


def _hint(ans: str) -> str:
    primary = ans.split(",")[0].split("/")[0].strip()
    if not primary:
        return ""
    masked = [w if len(w) <= 1 else w[0] + " ".join("_" for _ in w[1:]) for w in primary.split()]
    return f"{'   '.join(masked)}  ({len(primary)} znaků)"


def _fmt_time(sec: float) -> str:
    m, s = divmod(max(0, int(round(sec))), 60)
    return f"{m:02d}:{s:02d}"


def _make_shortcut(script: Path, workdir: Path) -> bool:
    if sys.platform != "win32":
        return False
    desktop = Path.home() / "Desktop"
    if not desktop.exists():
        od = Path.home() / "OneDrive" / "Desktop"
        desktop = od if od.exists() else desktop
    desktop.mkdir(parents=True, exist_ok=True)
    lnk = desktop / f"{APP_TITLE}.lnk"
    exe = Path(sys.executable)
    pw = exe.with_name("pythonw.exe")
    target = pw if pw.exists() else exe
    q = lambda p: str(p).replace("'", "''")
    ps = (
        f"$ws=New-Object -ComObject WScript.Shell;$sc=$ws.CreateShortcut('{q(lnk)}');"
        f"$sc.TargetPath='{q(target)}';$sc.Arguments='\"{q(script)}\" --run';"
        f"$sc.WorkingDirectory='{q(workdir)}';$sc.Save()"
    )
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps], capture_output=True, text=True, timeout=10)
        return r.returncode == 0 and lnk.exists()
    except Exception:
        return False


def _setup_folder() -> bool:
    chosen = filedialog.askdirectory(title="Vyber umístění pro složku KARTY", initialdir=str(Path.home() / "Documents"))
    if not chosen:
        return False
    base = Path(chosen).expanduser().resolve()
    app_dir = base if base.name.upper() == FOLDER_NAME else base / FOLDER_NAME
    app_dir.mkdir(parents=True, exist_ok=True)

    installed = app_dir / SCRIPT_NAME
    if SRC_SCRIPT != installed:
        shutil.copy2(SRC_SCRIPT, installed)

    data_path = app_dir / DATA_FILE
    if not data_path.exists():
        data_path.write_text(json.dumps(DEFAULT_SUBJECTS, indent=2, ensure_ascii=False), encoding="utf-8")

    shortcut = _make_shortcut(installed, app_dir) if messagebox.askyesno(APP_TITLE, "Vytvořit zástupce na ploše?") else False
    (app_dir / CFG_FILE).write_text(
        json.dumps({"app_dir": str(app_dir), "app_script": str(installed), "data_file": str(data_path), "desktop_shortcut": shortcut}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    messagebox.showinfo(APP_TITLE, f"Uloženo do:\n{app_dir}\n\nSpusť přes zástupce na ploše.")
    return True


def _resolve_data() -> Path:
    here = Path(__file__).resolve().parent
    cfg = here / CFG_FILE
    if cfg.exists():
        try:
            d = json.loads(cfg.read_text(encoding="utf-8")).get("data_file")
            if isinstance(d, str) and d.strip():
                p = Path(d).expanduser().resolve()
                p.parent.mkdir(parents=True, exist_ok=True)
                return p
        except Exception:
            pass
    return here / DATA_FILE


class AltGHook:
    MOD_ALT, MOD_NOREPEAT, WM_HOTKEY, WM_QUIT = 0x0001, 0x4000, 0x0312, 0x0012

    def __init__(self, cb):
        self.cb, self.tid, self.thread, self.stop_ev = cb, None, None, threading.Event()

    def start(self):
        if sys.platform == "win32" and not self.thread:
            self.thread = threading.Thread(target=self._loop, daemon=True)
            self.thread.start()

    def stop(self):
        self.stop_ev.set()
        if sys.platform == "win32" and self.tid:
            try:
                ctypes.windll.user32.PostThreadMessageW(self.tid, self.WM_QUIT, 0, 0)
            except Exception:
                pass
        if self.thread:
            self.thread.join(timeout=0.5)
            self.thread = None

    def _loop(self):
        u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
        self.tid = k32.GetCurrentThreadId()
        vk = ord("G")
        if not (u32.RegisterHotKey(None, 1, self.MOD_ALT | self.MOD_NOREPEAT, vk) or u32.RegisterHotKey(None, 1, self.MOD_ALT, vk)):
            return
        msg = wintypes.MSG()
        try:
            while not self.stop_ev.is_set() and u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == self.WM_HOTKEY and msg.wParam == 1:
                    self.cb()
        finally:
            u32.UnregisterHotKey(None, 1)


class FlashcardsApp:
    def __init__(self, root: tk.Tk, data_file: Path):
        self.root, self.data_file = root, data_file
        self.root.title(APP_TITLE)
        self.root.geometry("800x650")
        self.root.minsize(640, 520)
        self.root.configure(bg=BG)

        self.always_on_top = self.reverse_dir = self.ordered = False
        self.topmost_btn = self.dir_btn = self.order_btn = self.timer_lbl = self.hint_btn = None
        self.round_start = None
        self.elapsed = 0.0
        self._timer_job = None
        self.hint_used = False

        self.subjects = self._load_data()
        self.colors = {n: PALETTE[i % len(PALETTE)] for i, n in enumerate(self.subjects)}
        self.subj = self.deck = self.mode = self.card = None
        self.queue, self.wrong_cards, self.opt_btns = [], [], []
        self.answered = self.finished = False
        self.good = self.bad = self.total_round = 0

        self.main = tk.Frame(self.root, bg=BG, padx=24, pady=18)
        self.main.pack(fill="both", expand=True)

        for k, fn in [("1", lambda _e: self._opt_key(0)), ("2", lambda _e: self._opt_key(1)), ("3", lambda _e: self._opt_key(2)),
                      ("<Return>", self._on_return), ("<space>", self._on_next), ("n", self._on_next), ("N", self._on_next),
                      ("h", self._on_hint), ("H", self._on_hint), ("<Escape>", self._on_esc)]:
            self.root.bind(k, fn)

        self._hook = AltGHook(lambda: self.root.after(0, self._toggle_fg_bg))
        self._hook.start()
        self.root.protocol("WM_DELETE_WINDOW", self._close)
        self.show_subjects()

    # --- data & window ---
    def _load_data(self):
        if self.data_file.exists():
            try:
                d = json.loads(self.data_file.read_text(encoding="utf-8"))
                if isinstance(d, dict):
                    return d
            except Exception:
                messagebox.showwarning("Data", f"Nelze načíst {self.data_file.name}, použijí se výchozí.", parent=self.root)
        init = json.loads(json.dumps(DEFAULT_SUBJECTS))
        self._save_data(init)
        return init

    def _save_data(self, d=None):
        self.data_file.parent.mkdir(parents=True, exist_ok=True)
        self.data_file.write_text(json.dumps(self.subjects if d is None else d, indent=2, ensure_ascii=False), encoding="utf-8")

    def _color(self, s: str) -> str:
        if s not in self.colors:
            self.colors[s] = PALETTE[len(self.colors) % len(PALETTE)]
        return self.colors[s]

    def _hwnd(self):
        if sys.platform != "win32":
            return None
        self.root.update_idletasks()
        h = self.root.winfo_id()
        return (ctypes.windll.user32.GetAncestor(h, 2) or h) if h else None

    def _toggle_fg_bg(self):
        if sys.platform != "win32":
            return
        u32, h = ctypes.windll.user32, self._hwnd()
        if not h:
            return
        if self.root.state() != "iconic" and self.root.winfo_viewable() and u32.GetForegroundWindow() == h:
            if not self.always_on_top:
                self.root.attributes("-topmost", False)
            u32.ShowWindow(h, 6)
        else:
            if self.root.state() == "iconic":
                self.root.deiconify()
            self.root.lift()
            self.root.attributes("-topmost", True)
            self.root.focus_force()
            if not self.always_on_top:
                self.root.after(150, lambda: self.root.attributes("-topmost", False))
            u32.ShowWindow(h, 9)
            u32.SetForegroundWindow(h)

    def _close(self):
        self._stop_timer()
        self._hook.stop()
        self.root.destroy()

    # --- ui helpers ---
    def _clear(self):
        self._stop_timer()
        self.topmost_btn = self.dir_btn = self.order_btn = self.timer_lbl = self.hint_btn = None
        self.good_lbl = self.bad_lbl = self.acc_lbl = self.summary_fr = None
        self.card_box = self.card_top = self.badge_lbl = self.prog_lbl = self.word_lbl = self.sub_lbl = None
        self.opts_fr = self.input_fr = self.ans_entry = self.next_wrap = None
        self.opt_btns = []
        for w in self.main.winfo_children():
            w.destroy()

    def _hover(self, w, bg, hbg):
        w.bind("<Enter>", lambda _e: w.config(bg=hbg) if str(w.cget("state")) != "disabled" else None)
        w.bind("<Leave>", lambda _e: w.config(bg=bg) if str(w.cget("state")) != "disabled" else None)

    def _btn(self, parent, text, cmd, bg=PANEL, fg=TEXT, hbg=None, sz=10, px=14, py=8, border=None):
        hbg = hbg or (PANEL_HOVER if bg == PANEL else bg)
        wrap = tk.Frame(parent, bg=border or BORDER, padx=1 if border else 0, pady=1 if border else 0)
        b = tk.Button(wrap, text=text, command=cmd, bg=bg, fg=fg, activebackground=hbg, activeforeground=fg,
                      relief="flat", bd=0, font=("Segoe UI", sz, "bold"), padx=px, pady=py, cursor="hand2", takefocus=0)
        b.pack(fill="both", expand=True)
        self._hover(b, bg, hbg)
        wrap.button = b
        return wrap

    def _mini_btn(self, parent, text, cmd, fg=TEXT, hbg=PANEL_HOVER, px=9, py=5):
        b = tk.Button(parent, text=text, command=cmd, bg=PANEL_ALT, fg=fg, activebackground=hbg, activeforeground=TEXT,
                      relief="flat", bd=0, font=("Segoe UI", 9, "bold"), padx=px, pady=py, cursor="hand2", takefocus=0)
        self._hover(b, PANEL_ALT, hbg)
        return b

    def _pill(self, parent, text, accent=BLUE):
        p = tk.Frame(parent, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1, padx=10, pady=4)
        tk.Frame(p, bg=accent, width=7, height=7).pack(side="left", padx=(0, 7))
        tk.Label(p, text=text, bg=SURFACE, fg=TEXT, font=("Segoe UI", 9, "bold")).pack(side="left")
        return p

    def _topmost_btn(self, parent):
        b = tk.Button(parent, text="", command=self._toggle_topmost, relief="flat", bd=0, font=("Segoe UI", 9, "bold"), padx=10, pady=5, cursor="hand2", takefocus=0)
        self.topmost_btn = b
        self._sync_topmost()
        return b

    def _toggle_topmost(self):
        self.always_on_top = not self.always_on_top
        self.root.attributes("-topmost", self.always_on_top)
        self._sync_topmost()

    def _sync_topmost(self):
        if self.topmost_btn:
            on = self.always_on_top
            self.topmost_btn.config(text="Navrch: ZAP" if on else "Navrch: VYP", bg="#0e2942" if on else PANEL_ALT, fg=BLUE if on else MUTED)
            self._hover(self.topmost_btn, "#0e2942" if on else PANEL_ALT, "#153b5e" if on else PANEL_HOVER)

    def _ph(self, entry: tk.Entry, text: str):
        entry.ph, entry.is_ph = text, True
        entry.delete(0, "end")
        entry.insert(0, text)
        entry.config(fg=MUTED)

        def on_in(_e=None):
            if str(entry.cget("state")) != "disabled" and entry.is_ph:
                entry.delete(0, "end")
                entry.config(fg=TEXT)
                entry.is_ph = False

        def on_out(_e=None):
            if str(entry.cget("state")) != "disabled" and not entry.get().strip():
                entry.delete(0, "end")
                entry.insert(0, entry.ph)
                entry.config(fg=MUTED)
                entry.is_ph = True

        entry.bind("<FocusIn>", on_in)
        entry.bind("<Button-1>", on_in)
        entry.bind("<FocusOut>", on_out)

    def _set_ph_val(self, entry: tk.Entry, val: str):
        entry.delete(0, "end")
        if val:
            entry.insert(0, val)
            entry.config(fg=TEXT)
            entry.is_ph = False
        else:
            entry.insert(0, entry.ph)
            entry.config(fg=MUTED)
            entry.is_ph = True

    def _val(self, entry: tk.Entry) -> str:
        return "" if getattr(entry, "is_ph", False) else entry.get().strip()

    def _typing(self) -> bool:
        return isinstance(self.root.focus_get(), tk.Entry)

    # --- shortcuts & timer ---
    def _opt_key(self, i):
        if self.deck and self.mode == "quiz" and not self.finished and not self._typing() and not self.answered and i < len(self.opt_btns):
            self.opt_btns[i].button.invoke()

    def _on_return(self, _e=None):
        if not self.deck or self.finished or not self.card:
            return "break"
        if self.mode == "test":
            self._next() if self.answered else self._check_test()
        elif self.mode == "quiz" and self.answered:
            self._next()
        return "break"

    def _on_next(self, _e=None):
        if not self._typing() and self.deck and self.card and self.answered and not self.finished:
            self._next()
            return "break"

    def _on_hint(self, _e=None):
        if not self._typing() and self.deck and self.mode == "test" and self.card and not self.answered:
            self._show_hint()
            return "break"

    def _on_esc(self, _e=None):
        if self.deck and self.mode:
            self.show_modes(self.subj, self.deck)
        elif self.deck and self.subj:
            self.show_decks(self.subj)
        elif self.subj:
            self.show_subjects()
        return "break"

    def _start_timer(self, reset=False):
        self._stop_timer()
        if reset:
            self.elapsed = 0.0
        self.round_start = time.monotonic() - self.elapsed
        self._tick()

    def _pause_timer(self):
        if self.round_start is not None:
            self.elapsed = time.monotonic() - self.round_start
            self.round_start = None
        self._stop_timer()
        self._upd_timer()

    def _stop_timer(self):
        if self._timer_job:
            try:
                self.root.after_cancel(self._timer_job)
            except Exception:
                pass
            self._timer_job = None

    def _upd_timer(self):
        cur = (time.monotonic() - self.round_start) if self.round_start is not None else self.elapsed
        if self.timer_lbl:
            self.timer_lbl.config(text=f"Čas: {_fmt_time(cur)}")

    def _tick(self):
        self._upd_timer()
        if not self.finished and self.deck and self.mode:
            self._timer_job = self.root.after(1000, self._tick)

    # --- screens ---
    def show_subjects(self):
        self.subj = self.deck = self.mode = self.card = None
        self._clear()

        head = tk.Frame(self.main, bg=BG)
        head.pack(fill="x", pady=(0, 16))
        lh = tk.Frame(head, bg=BG)
        lh.pack(side="left", fill="x", expand=True)
        tk.Label(lh, text="Předměty", bg=BG, fg=TEXT, font=("Segoe UI", 25, "bold")).pack(anchor="w")
        tk.Label(lh, text="Alt+G přepne popředí / pozadí • Esc zpět.", bg=BG, fg=MUTED, font=("Segoe UI", 10)).pack(anchor="w", pady=(2, 0))

        rh = tk.Frame(head, bg=BG)
        rh.pack(side="right", anchor="n")
        tc = tk.Frame(rh, bg=BG)
        tc.pack(anchor="e", pady=(0, 6))
        self._mini_btn(tc, "Obnovit výchozí", self._restore_defaults, AMBER).pack(side="left", padx=(0, 6))
        self._mini_btn(tc, "Smazat vše", self._wipe_all, RED, "#3b1620").pack(side="left", padx=(0, 6))
        self._topmost_btn(tc).pack(side="left")
        self._pill(rh, f"{len(self.subjects)} předmětů", BLUE).pack(anchor="e")

        grid = tk.Frame(self.main, bg=BG)
        grid.pack(fill="both", expand=True)
        add_box = tk.Frame(self.main, bg=PANEL, highlightbackground=BLUE, highlightthickness=1, padx=14, pady=12)

        for idx, name in enumerate(list(self.subjects) + ["__ADD__"]):
            grid.columnconfigure(idx % 2, weight=1, uniform="s")
            if name == "__ADD__":
                w = tk.Frame(grid, bg=BLUE, padx=1, pady=1)
                b = tk.Button(w, text="+  Přidat nový předmět", command=lambda: self._inline_add(add_box, "Např. Dějepis, Fyzika...", self._add_subj),
                              bg="#0e2942", fg=BLUE, activebackground="#153b5e", activeforeground=TEXT, relief="flat", bd=0, font=("Segoe UI", 13, "bold"), pady=22, cursor="hand2", takefocus=0)
                b.pack(fill="both", expand=True)
                self._hover(b, "#0e2942", "#153b5e")
                w.grid(row=idx // 2, column=idx % 2, sticky="nsew", padx=8, pady=8)
                continue

            col = self._color(name)
            c = tk.Frame(grid, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
            tk.Frame(c, bg=col, height=4).pack(fill="x")
            body = tk.Frame(c, bg=PANEL, padx=16, pady=12)
            body.pack(fill="both", expand=True)
            ob = tk.Button(body, text=name, command=lambda s=name: self.show_decks(s), bg=PANEL, fg=TEXT, activebackground=PANEL_HOVER, activeforeground=TEXT, relief="flat", bd=0, font=("Segoe UI", 15, "bold"), anchor="w", cursor="hand2", takefocus=0)
            ob.pack(fill="x")
            self._hover(ob, PANEL, PANEL_HOVER)
            tk.Label(body, text=f"{len(self.subjects[name])} balíčků", bg=PANEL, fg=MUTED, font=("Segoe UI", 10), anchor="w").pack(fill="x", pady=(4, 10))
            foot = tk.Frame(body, bg=PANEL)
            foot.pack(fill="x", side="bottom")
            self._mini_btn(foot, "Otevřít →", lambda s=name: self.show_decks(s), col, px=12, py=6).pack(side="left")
            self._mini_btn(foot, "Přejmenovat", lambda s=name: self._ren_subj(s), AMBER, py=6).pack(side="left", padx=(6, 0))
            self._mini_btn(foot, "Smazat", lambda s=name: self._del_subj(s), RED, "#3b1620", px=10, py=6).pack(side="right")
            c.grid(row=idx // 2, column=idx % 2, sticky="nsew", padx=8, pady=8)

    def _restore_defaults(self):
        if not messagebox.askyesno("Obnovit", "Doplnit chybějící výchozí předměty a balíčky?", parent=self.root):
            return
        for s, decks in DEFAULT_SUBJECTS.items():
            if s not in self.subjects:
                self.subjects[s] = json.loads(json.dumps(decks))
            else:
                for d, cards in decks.items():
                    self.subjects[s].setdefault(d, json.loads(json.dumps(cards)))
        self._save_data()
        self.show_subjects()

    def _wipe_all(self):
        if not messagebox.askyesno("Smazat vše", "Smazat VŠECHNY předměty, balíčky a karty?", parent=self.root):
            return
        self.subjects, self.colors = {}, {}
        self._save_data()
        self.show_subjects()

    def _inline_add(self, box: tk.Frame, ph: str, fn):
        for ch in box.winfo_children():
            ch.destroy()
        box.pack(fill="x", padx=8, pady=(12, 0))
        e = tk.Entry(box, bg=BG, fg=TEXT, insertbackground=TEXT, relief="flat", font=("Segoe UI", 11))
        e.pack(side="left", expand=True, fill="x", ipady=8, padx=(0, 10))
        self._ph(e, ph)
        def go(_ev=None):
            v = self._val(e)
            if v:
                fn(v)
            return "break"
        self._btn(box, "Přidat", go, GREEN, "#052e16", "#34d399", 10, 14, 7).pack(side="left", padx=(0, 6))
        self._btn(box, "Zrušit", box.pack_forget, SURFACE, MUTED, PANEL_ALT, 10, 12, 7).pack(side="left")
        e.focus_set()
        e.bind("<Return>", go)

    def _add_subj(self, name: str):
        self.subjects.setdefault(name, {})
        self._save_data()
        self.show_decks(name)

    def _ren_subj(self, old: str):
        new = simpledialog.askstring("Přejmenovat", f"Nový název pro '{old}':", initialvalue=old, parent=self.root)
        c = (new or "").strip()
        if not c or c == old:
            return
        if c in self.subjects:
            return messagebox.showwarning("Duplicita", f"'{c}' už existuje.", parent=self.root)
        self.subjects[c] = self.subjects.pop(old)
        if old in self.colors:
            self.colors[c] = self.colors.pop(old)
        self._save_data()
        self.show_subjects()

    def _del_subj(self, name: str):
        if messagebox.askyesno("Smazat", f"Smazat předmět '{name}'?", parent=self.root):
            self.subjects.pop(name, None)
            self.colors.pop(name, None)
            self._save_data()
            self.show_subjects()

    def show_decks(self, subj: str):
        self.subj, self.deck, self.mode, self.card = subj, None, None, None
        self._clear()
        col, decks = self._color(subj), self.subjects[subj]

        top = tk.Frame(self.main, bg=BG)
        top.pack(fill="x", pady=(0, 6))
        self._btn(top, "← Předměty", self.show_subjects, sz=10, px=12, py=6).pack(side="left")
        tw = tk.Frame(top, bg=col, padx=12, pady=3)
        tw.pack(side="left", padx=(12, 0))
        tk.Label(tw, text=subj, bg=col, fg=BG, font=("Segoe UI", 14, "bold")).pack()
        rt = tk.Frame(top, bg=BG)
        rt.pack(side="right")
        self._mini_btn(rt, "Import balíčku", lambda: self._import_deck(subj), GREEN).pack(side="left", padx=(0, 6))
        self._topmost_btn(rt).pack(side="left", padx=(0, 8))
        self._pill(rt, f"{len(decks)} balíčků", col).pack(side="left")

        tk.Label(self.main, text="Vyber balíček ke cvičení, uprav karty nebo vytvoř nový.", bg=BG, fg=MUTED, font=("Segoe UI", 10)).pack(anchor="w", pady=(8, 12))
        grid = tk.Frame(self.main, bg=BG)
        grid.pack(fill="both", expand=True)
        add_box = tk.Frame(self.main, bg=PANEL, highlightbackground=GREEN, highlightthickness=1, padx=14, pady=12)

        for idx, dname in enumerate(list(decks) + ["__ADD__"]):
            grid.columnconfigure(idx % 2, weight=1, uniform="d")
            if dname == "__ADD__":
                w = tk.Frame(grid, bg=GREEN, padx=1, pady=1)
                b = tk.Button(w, text="+  Vytvořit nový balíček", command=lambda: self._inline_add(add_box, "Název nového balíčku...", self._add_deck),
                              bg="#0c2e1d", fg=GREEN, activebackground="#12452b", activeforeground=TEXT, relief="flat", bd=0, font=("Segoe UI", 13, "bold"), pady=22, cursor="hand2", takefocus=0)
                b.pack(fill="both", expand=True)
                self._hover(b, "#0c2e1d", "#12452b")
                w.grid(row=idx // 2, column=idx % 2, sticky="nsew", padx=8, pady=8)
                continue

            c = tk.Frame(grid, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
            tk.Frame(c, bg=col, height=4).pack(fill="x")
            body = tk.Frame(c, bg=PANEL, padx=16, pady=12)
            body.pack(fill="both", expand=True)
            ob = tk.Button(body, text=dname, command=lambda d=dname: self.show_modes(subj, d), bg=PANEL, fg=TEXT, activebackground=PANEL_HOVER, activeforeground=TEXT, relief="flat", bd=0, font=("Segoe UI", 14, "bold"), anchor="w", cursor="hand2", takefocus=0)
            ob.pack(fill="x")
            self._hover(ob, PANEL, PANEL_HOVER)
            tk.Label(body, text=f"{len(decks[dname])} karet", bg=PANEL, fg=MUTED, font=("Segoe UI", 10), anchor="w").pack(fill="x", pady=(4, 10))
            act = tk.Frame(body, bg=PANEL)
            act.pack(fill="x", side="bottom")
            self._mini_btn(act, "Editace karet", lambda d=dname: self._edit_deck(subj, d), col, py=6).pack(side="left")
            self._mini_btn(act, "Přejmenovat", lambda d=dname: self._ren_deck(subj, d), AMBER, px=8, py=6).pack(side="left", padx=(5, 0))
            self._mini_btn(act, "Export", lambda d=dname: self._export_deck(subj, d), GREEN, px=8, py=6).pack(side="left", padx=(5, 0))
            self._mini_btn(act, "Smazat", lambda d=dname: self._del_deck(subj, d), RED, "#3b1620", px=9, py=6).pack(side="right")
            c.grid(row=idx // 2, column=idx % 2, sticky="nsew", padx=8, pady=8)

    def _add_deck(self, dname: str):
        self.subjects[self.subj].setdefault(dname, [])
        self._save_data()
        self.show_modes(self.subj, dname)

    def _ren_deck(self, subj: str, old: str):
        decks = self.subjects[subj]
        new = simpledialog.askstring("Přejmenovat", f"Nový název pro '{old}':", initialvalue=old, parent=self.root)
        c = (new or "").strip()
        if not c or c == old:
            return
        if c in decks:
            return messagebox.showwarning("Duplicita", f"'{c}' už existuje.", parent=self.root)
        decks[c] = decks.pop(old)
        self._save_data()
        self.show_decks(subj)

    def _del_deck(self, subj: str, dname: str):
        if messagebox.askyesno("Smazat", f"Smazat balíček '{dname}'?", parent=self.root):
            self.subjects[subj].pop(dname, None)
            self._save_data()
            self.show_decks(subj)

    def _import_deck(self, subj: str):
        f = filedialog.askopenfilename(title=f"Import do '{subj}'", filetypes=[("JSON", "*.json"), ("Vše", "*.*")], parent=self.root)
        if not f:
            return
        try:
            raw = json.loads(Path(f).read_text(encoding="utf-8"))
        except Exception as e:
            return messagebox.showerror("Chyba", str(e), parent=self.root)
        name, items = (str(raw.get("deck") or Path(f).stem).strip(), raw.get("cards")) if isinstance(raw, dict) else (Path(f).stem.strip(), raw)
        if not name or not isinstance(items, list):
            return messagebox.showwarning("Formát", "Neplatný balíček.", parent=self.root)
        cards = [{"q": str(x["q"]).strip(), "a": str(x["a"]).strip()} for x in items if isinstance(x, dict) and "q" in x and "a" in x and str(x["q"]).strip() and str(x["a"]).strip()]
        decks = self.subjects[subj]
        final, n = name, 2
        while final in decks:
            final, n = f"{name} ({n})", n + 1
        decks[final] = cards
        self._save_data()
        messagebox.showinfo("Hotovo", f"Importováno '{final}' ({len(cards)} karet).", parent=self.root)
        self.show_decks(subj)

    def _export_deck(self, subj: str, dname: str, win=None):
        p = filedialog.asksaveasfilename(title=f"Export '{dname}'", initialfile=f"{dname}.json", defaultextension=".json", filetypes=[("JSON", "*.json")], parent=win or self.root)
        if p:
            Path(p).write_text(json.dumps({"subject": subj, "deck": dname, "cards": self.subjects[subj][dname]}, indent=2, ensure_ascii=False), encoding="utf-8")
            messagebox.showinfo("Hotovo", f"Uloženo do:\n{p}", parent=win or self.root)

    def _edit_deck(self, subj: str, dname: str):
        col, cards = self._color(subj), self.subjects[subj][dname]
        win = tk.Toplevel(self.root)
        win.title(f"Editace — {dname}")
        win.geometry("640x520")
        win.configure(bg=BG)
        win.attributes("-topmost", self.always_on_top)
        win.transient(self.root)
        win.grab_set()

        wrap = tk.Frame(win, bg=BG, padx=22, pady=18)
        wrap.pack(fill="both", expand=True)
        head = tk.Frame(wrap, bg=BG)
        head.pack(fill="x", pady=(0, 12))
        tk.Label(head, text=f"{subj}  /  {dname}", bg=BG, fg=col, font=("Segoe UI", 16, "bold")).pack(side="left")
        cnt_lbl = tk.Label(head, text="", bg=SURFACE, fg=TEXT, font=("Segoe UI", 9, "bold"), padx=10, pady=4)
        cnt_lbl.pack(side="right")

        sr = tk.Frame(wrap, bg=BG)
        sr.pack(fill="x", pady=(0, 10))
        s_ent = tk.Entry(sr, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat", font=("Segoe UI", 10))
        s_ent.pack(side="left", expand=True, fill="x", ipady=6, padx=(0, 8))
        self._ph(s_ent, "Hledat v kartách...")
        self._mini_btn(sr, "Export JSON", lambda: self._export_deck(subj, dname, win), GREEN, py=6).pack(side="right")

        ar = tk.Frame(wrap, bg=PANEL, highlightbackground=BORDER, highlightthickness=1, padx=12, pady=12)
        ar.pack(fill="x", pady=(0, 12))
        q_ent = tk.Entry(ar, bg=BG, fg=TEXT, insertbackground=TEXT, relief="flat", font=("Segoe UI", 10))
        q_ent.pack(side="left", expand=True, fill="x", ipady=7, padx=(0, 8))
        self._ph(q_ent, "Otázka / slovíčko...")
        a_ent = tk.Entry(ar, bg=BG, fg=TEXT, insertbackground=TEXT, relief="flat", font=("Segoe UI", 10))
        a_ent.pack(side="left", expand=True, fill="x", ipady=7, padx=(0, 8))
        self._ph(a_ent, "Odpověď / překlad...")

        edit_idx, vis = [None], []
        add_b = self._btn(ar, "+ Přidat", lambda: save_card(), BLUE, "#06283d", "#7dd3fc", 10, 14, 7)
        add_b.pack(side="left")

        lb = tk.Listbox(wrap, bg=PANEL, fg=TEXT, selectbackground=col, selectforeground=BG, relief="flat", highlightthickness=1, highlightbackground=BORDER, font=("Segoe UI", 10), activestyle="none")
        lb.pack(fill="both", expand=True, pady=(0, 12))

        def refresh(_e=None):
            q = _norm(self._val(s_ent))
            lb.delete(0, "end")
            vis.clear()
            for i, c in enumerate(cards):
                if not q or q in _norm(f"{c['q']} {c['a']}"):
                    vis.append(i)
                    lb.insert("end", f"  {len(vis)}.   {c['q']}   →   {c['a']}")
            cnt_lbl.config(text=f"{len(vis)} / {len(cards)} karet")

        def sel_real():
            s = lb.curselection()
            return vis[s[0]] if s and 0 <= s[0] < len(vis) else None

        def reset_f():
            edit_idx[0] = None
            add_b.button.config(text="+ Přidat")
            self._set_ph_val(q_ent, "")
            self._set_ph_val(a_ent, "")

        def save_card(_e=None):
            q, a = self._val(q_ent), self._val(a_ent)
            if not q or not a:
                return "break"
            if edit_idx[0] is not None:
                cards[edit_idx[0]] = {"q": q, "a": a}
            else:
                cards.append({"q": q, "a": a})
            self._save_data()
            reset_f()
            q_ent.focus_set()
            refresh()
            return "break"

        def edit_sel(_e=None):
            i = sel_real()
            if i is None:
                return messagebox.showinfo("Výběr", "Vyber kartu.", parent=win)
            edit_idx[0] = i
            add_b.button.config(text="Uložit změnu")
            self._set_ph_val(q_ent, cards[i]["q"])
            self._set_ph_val(a_ent, cards[i]["a"])
            q_ent.focus_set()

        def del_sel():
            i = sel_real()
            if i is None:
                return messagebox.showinfo("Výběr", "Vyber kartu.", parent=win)
            if messagebox.askyesno("Smazat", f"Smazat '{cards[i]['q']} → {cards[i]['a']}'?", parent=win):
                cards.pop(i)
                if edit_idx[0] == i:
                    reset_f()
                self._save_data()
                refresh()

        def close_ed(_e=None):
            win.destroy()
            self.show_decks(subj)

        s_ent.bind("<KeyRelease>", refresh)
        a_ent.bind("<Return>", save_card)
        lb.bind("<Double-Button-1>", edit_sel)
        win.bind("<Escape>", close_ed)
        win.protocol("WM_DELETE_WINDOW", close_ed)

        bot = tk.Frame(wrap, bg=BG)
        bot.pack(fill="x")
        self._btn(bot, "Upravit vybrané", edit_sel, PANEL, AMBER, PANEL_HOVER, 10, 14, 8, AMBER).pack(side="left", padx=(0, 8))
        self._btn(bot, "Smazat vybrané", del_sel, PANEL, RED, "#3b1620", 10, 14, 8, RED).pack(side="left")
        self._btn(bot, "Hotovo", close_ed, GREEN, "#052e16", "#34d399", 10, 18, 8).pack(side="right")
        refresh()

    def show_modes(self, subj: str, dname: str):
        self.subj, self.deck, self.mode, self.card = subj, dname, None, None
        self._clear()
        col = self._color(subj)

        top = tk.Frame(self.main, bg=BG)
        top.pack(fill="x", pady=(0, 8))
        self._btn(top, "← Balíčky", lambda: self.show_decks(subj), sz=10, px=12, py=6).pack(side="left")
        tk.Label(top, text=f"{subj}  /  {dname}", bg=BG, fg=col, font=("Segoe UI", 18, "bold")).pack(side="left", padx=(14, 0))
        rt = tk.Frame(top, bg=BG)
        rt.pack(side="right")
        self._topmost_btn(rt).pack(side="left", padx=(0, 8))
        self._pill(rt, f"{len(self.subjects[subj][dname])} karet", col).pack(side="left")

        tk.Label(self.main, text="Vyber režim procvičování.", bg=BG, fg=MUTED, font=("Segoe UI", 10)).pack(anchor="w", pady=(6, 16))
        grid = tk.Frame(self.main, bg=BG)
        grid.pack(fill="both", expand=True)
        grid.columnconfigure(0, weight=1, uniform="m")
        grid.columnconfigure(1, weight=1, uniform="m")
        grid.rowconfigure(0, weight=1)

        for i, (m, title, desc, ac) in enumerate([
            ("quiz", "QUIZ", "Výběr ze 3 možností\n1–3 volba • Space/N další", BLUE),
            ("test", "TEST", "Napíšeš odpověď sám\nEnter kontrola • H nápověda • Space/N další", PURPLE),
        ]):
            card = tk.Frame(grid, bg=PANEL, highlightbackground=ac, highlightthickness=1)
            tk.Frame(card, bg=ac, height=5).pack(fill="x")
            b = tk.Button(card, text=f"{title}\n\n{desc}", command=lambda mode=m: self.show_practice(subj, dname, mode),
                          bg=PANEL, fg=TEXT, activebackground=PANEL_HOVER, activeforeground=TEXT, relief="flat", bd=0, font=("Segoe UI", 13, "bold"), cursor="hand2", takefocus=0)
            b.pack(fill="both", expand=True, padx=16, pady=16)
            self._hover(b, PANEL, PANEL_HOVER)
            card.grid(row=0, column=i, sticky="nsew", padx=8, pady=8)

    # --- practice ---
    def _qa(self, c):
        return (c["a"], c["q"]) if self.reverse_dir else (c["q"], c["a"])

    def _cards(self):
        return self.subjects[self.subj][self.deck]

    def show_practice(self, subj: str, dname: str, mode: str):
        self.subj, self.deck, self.mode, self.card = subj, dname, mode, None
        self.answered = False
        self._clear()
        col, cards = self._color(subj), self._cards()

        top = tk.Frame(self.main, bg=BG)
        top.pack(fill="x", pady=(0, 8))
        self._btn(top, "← Režimy", lambda: self.show_modes(subj, dname), sz=10, px=12, py=6).pack(side="left")
        tk.Label(top, text=f"{subj}  /  {dname}", bg=BG, fg=col, font=("Segoe UI", 17, "bold")).pack(side="left", padx=(14, 0))
        rt = tk.Frame(top, bg=BG)
        rt.pack(side="right")
        self._topmost_btn(rt).pack(side="left", padx=(0, 8))
        self._pill(rt, f"{len(cards)} karet", col).pack(side="left")

        sb = tk.Frame(self.main, bg=PANEL, highlightbackground=BORDER, highlightthickness=1, padx=12, pady=7)
        sb.pack(fill="x", pady=(0, 10))
        self.good_lbl = tk.Label(sb, text="Správně: 0", bg=PANEL, fg=GREEN, font=("Segoe UI", 10, "bold"))
        self.good_lbl.pack(side="left", padx=(0, 12))
        self.bad_lbl = tk.Label(sb, text="Špatně: 0", bg=PANEL, fg=RED, font=("Segoe UI", 10, "bold"))
        self.bad_lbl.pack(side="left", padx=(0, 12))
        self.acc_lbl = tk.Label(sb, text="Úspěšnost: 0 % (0/0)", bg=PANEL, fg=TEXT, font=("Segoe UI", 10, "bold"))
        self.acc_lbl.pack(side="left", padx=(0, 12))
        self.timer_lbl = tk.Label(sb, text="Čas: 00:00", bg=PANEL, fg=BLUE, font=("Segoe UI", 10, "bold"))
        self.timer_lbl.pack(side="left")

        self._mini_btn(sb, "Vynulovat", self._restart_round, MUTED, py=4).pack(side="right")
        self.order_btn = self._mini_btn(sb, "", self._toggle_order, py=4)
        self.order_btn.pack(side="right", padx=(0, 6))
        self.dir_btn = self._mini_btn(sb, "", self._toggle_dir, py=4)
        self.dir_btn.pack(side="right", padx=(0, 6))
        self._sync_toggles()

        self.card_box = tk.Frame(self.main, bg=PANEL, highlightbackground=col, highlightthickness=2)
        self.card_box.pack(fill="both", expand=True, pady=(0, 10))
        self.card_top = tk.Frame(self.card_box, bg=PANEL, padx=18, pady=10)
        self.card_top.pack(fill="x")
        self.badge_lbl = tk.Label(self.card_top, text="OTÁZKA", bg=SURFACE, fg=col, font=("Segoe UI", 9, "bold"), padx=10, pady=3)
        self.badge_lbl.pack(side="left")
        self.prog_lbl = tk.Label(self.card_top, text="", bg=PANEL, fg=MUTED, font=("Segoe UI", 9, "bold"))
        self.prog_lbl.pack(side="right")
        self.word_lbl = tk.Label(self.card_box, text="", bg=PANEL, fg=TEXT, font=("Segoe UI", 25, "bold"), wraplength=680, justify="center")
        self.word_lbl.pack(expand=True, padx=24)
        self.sub_lbl = tk.Label(self.card_box, text="", bg=PANEL, fg=MUTED, font=("Segoe UI", 11, "bold"), wraplength=680, justify="center")
        self.sub_lbl.pack(pady=(0, 16))

        self.opts_fr = tk.Frame(self.main, bg=BG)
        self.opts_fr.pack(fill="x")

        self.input_fr = tk.Frame(self.main, bg=PANEL, highlightbackground=BORDER, highlightthickness=1, padx=12, pady=10)
        self.ans_entry = tk.Entry(self.input_fr, bg=BG, fg=TEXT, insertbackground=TEXT, relief="flat", font=("Segoe UI", 11))
        self.ans_entry.pack(side="left", expand=True, fill="x", ipady=8, padx=(0, 8))
        self._ph(self.ans_entry, "Napiš odpověď...")
        self.hint_btn = self._mini_btn(self.input_fr, "Nápověda (H)", self._show_hint, AMBER, py=8)
        self.hint_btn.pack(side="left", padx=(0, 8))
        self._btn(self.input_fr, "Zkontrolovat", self._check_test, BLUE, "#06283d", "#7dd3fc", 10, 16, 8).pack(side="left")
        if mode == "test":
            self.input_fr.pack(fill="x")

        self.next_wrap = self._btn(self.main, "Další karta →", self._next, BLUE, "#06283d", "#7dd3fc", 11, 16, 10)
        self.summary_fr = tk.Frame(self.main, bg=BG)

        self._reset_round_state(cards)
        self._start_timer(reset=True)
        self._next()

    def _sync_toggles(self):
        if self.dir_btn:
            self.dir_btn.config(text="Směr: A → Q" if self.reverse_dir else "Směr: Q → A", fg=PURPLE if self.reverse_dir else TEXT)
        if self.order_btn:
            self.order_btn.config(text="Pořadí: Popořadě" if self.ordered else "Pořadí: Náhodně", fg=BLUE if self.ordered else TEXT)

    def _toggle_dir(self):
        self.reverse_dir = not self.reverse_dir
        self._sync_toggles()
        if self.deck and self.mode:
            self._restart_round()

    def _toggle_order(self):
        self.ordered = not self.ordered
        self._sync_toggles()
        if self.deck and self.mode:
            self._restart_round()

    def _build_queue(self, cards, keep_wrong=False):
        if keep_wrong:
            q = [c for c in self.wrong_cards if c in self._cards()]
            self.queue = list(reversed(q)) if self.ordered else random.sample(q, len(q))
        elif self.ordered:
            self.queue = list(reversed(cards))
        else:
            self.queue = list(cards)
            random.shuffle(self.queue)
            if len(self.queue) > 1 and self.queue[-1] is self.card:
                self.queue[-1], self.queue[0] = self.queue[0], self.queue[-1]
        self.total_round = len(self.queue)

    def _reset_round_state(self, cards, keep_wrong=False):
        self.good = self.bad = 0
        self.wrong_cards = []
        self.finished = False
        self.elapsed = 0.0
        self._build_queue(cards, keep_wrong=keep_wrong)
        self._upd_score()

    def _upd_score(self):
        t = self.good + self.bad
        pct = int(round((self.good / t) * 100)) if t else 0
        if self.good_lbl:
            self.good_lbl.config(text=f"Správně: {self.good}")
            self.bad_lbl.config(text=f"Špatně: {self.bad}")
            self.acc_lbl.config(text=f"Úspěšnost: {pct} % ({self.good}/{t})")

    def _restart_round(self, keep_wrong=False):
        self.card = None
        self.answered = False
        self._reset_round_state(self._cards(), keep_wrong=keep_wrong)
        if self.summary_fr:
            self.summary_fr.pack_forget()
            for ch in self.summary_fr.winfo_children():
                ch.destroy()
        if self.mode == "test" and self.input_fr:
            self.input_fr.pack(fill="x")
        self._start_timer(reset=True)
        self._next()

    def _show_hint(self):
        if self.card and self.mode == "test" and not self.answered and not self.finished and not self.hint_used:
            _, exp = self._qa(self.card)
            h = _hint(exp)
            if h and self.sub_lbl:
                self.hint_used = True
                self.sub_lbl.config(fg=AMBER, text=f"Nápověda: {h}")
                if self.hint_btn:
                    self.hint_btn.config(state="disabled", fg=MUTED)

    def _record_result(self, ok: bool, prompt: str, correct: str, detail: str):
        self.answered = True
        if ok:
            self.good += 1
        else:
            self.bad += 1
            if self.card not in self.wrong_cards:
                self.wrong_cards.append(self.card)
        self._upd_score()

        ac = GREEN if ok else RED
        self.card_box.config(bg=PANEL_ALT, highlightbackground=ac)
        self.card_top.config(bg=PANEL_ALT)
        self.badge_lbl.config(bg="#14532d" if ok else "#7f1d1d", fg="#86efac" if ok else "#fca5a5", text="SPRÁVNĚ" if ok else "ŠPATNĚ")
        self.prog_lbl.config(bg=PANEL_ALT, fg=ac)
        self.word_lbl.config(bg=PANEL_ALT, fg=TEXT, text=correct if ok else f"Správně: {correct}")
        self.sub_lbl.config(bg=PANEL_ALT, fg="#86efac" if ok else "#fca5a5", text=(f"Zadání: {prompt}  •  {detail}" if ok else detail))

        if self.next_wrap:
            self.next_wrap.button.config(text="Dokončit kolo →" if not self.queue else "Další karta →")
            self.next_wrap.pack(fill="x", pady=(10, 0))

    def _choose_opt(self, chosen: str, wrap):
        if not self.card or self.answered or self.finished:
            return
        prompt, correct = self._qa(self.card)
        ok = _is_correct(chosen, correct)
        for w in self.opt_btns:
            w.button.config(state="disabled", cursor="arrow")
            raw = w.button.cget("text").split("]   ", 1)[-1]
            if _is_correct(raw, correct):
                w.config(bg=GREEN)
                w.button.config(bg="#14532d", fg="#dcfce7", disabledforeground="#dcfce7")
            elif w is wrap and not ok:
                w.config(bg=RED)
                w.button.config(bg="#7f1d1d", fg="#fee2e2", disabledforeground="#fee2e2")
            else:
                w.config(bg=BORDER)
                w.button.config(bg=PANEL, fg=MUTED, disabledforeground=MUTED)
        self._record_result(ok, prompt, correct, f"Tvoje volba: {chosen}")

    def _check_test(self):
        if not self.card or self.answered or self.finished or not self.ans_entry:
            return
        u = self._val(self.ans_entry)
        if not u:
            return
        prompt, correct = self._qa(self.card)
        self.ans_entry.config(state="disabled")
        if self.hint_btn:
            self.hint_btn.config(state="disabled")
        self._record_result(_is_correct(u, correct), prompt, correct, f"Tvoje odpověď: {u}")

    def _show_summary(self):
        self.finished, self.card, self.answered = True, None, False
        self._pause_timer()
        if self.next_wrap:
            self.next_wrap.pack_forget()
        if self.input_fr:
            self.input_fr.pack_forget()
        for w in self.opts_fr.winfo_children():
            w.destroy()
        self.opt_btns = []

        t = self.good + self.bad
        pct = int(round((self.good / t) * 100)) if t else 0
        avg = (self.elapsed / t) if t else 0.0
        rc = GREEN if pct >= 70 else (AMBER if pct >= 40 else RED)

        self.card_box.config(bg=PANEL_ALT, highlightbackground=rc)
        self.card_top.config(bg=PANEL_ALT)
        self.badge_lbl.config(bg=SURFACE, fg=rc, text="DOKONČENO")
        self.prog_lbl.config(bg=PANEL_ALT, fg=rc, text=f"Skóre {self.good} / {t}")
        self.word_lbl.config(bg=PANEL_ALT, fg=TEXT, text=f"Úspěšnost: {pct} %")
        self.sub_lbl.config(bg=PANEL_ALT, fg=TEXT, text=f"Dobře: {self.good}   •   Špatně: {self.bad}   •   Čas: {_fmt_time(self.elapsed)} (průměr {avg:.1f} s/karta)")

        if self.summary_fr:
            row = tk.Frame(self.summary_fr, bg=PANEL)
            row.pack(fill="x")
            self._btn(row, "Procvičit znovu vše", lambda: self._restart_round(False), BLUE, "#06283d", "#7dd3fc", 10, 14, 9).pack(side="left", expand=True, fill="x", padx=(0, 8 if self.wrong_cards else 0))
            if self.wrong_cards:
                self._btn(row, f"Procvičit chybné ({len(self.wrong_cards)})", lambda: self._restart_round(True), AMBER, "#291702", "#fbbf24", 10, 14, 9).pack(side="left", expand=True, fill="x")
            self.summary_fr.pack(fill="x", pady=(8, 0))

    def _next(self):
        cards = self._cards()
        self.answered = self.hint_used = False
        if self.next_wrap:
            self.next_wrap.pack_forget()

        if not cards:
            self._pause_timer()
            self.card, self.queue = None, []
            if self.input_fr:
                self.input_fr.pack_forget()
            self.card_box.config(bg=PANEL, highlightbackground=BORDER)
            self.card_top.config(bg=PANEL)
            self.badge_lbl.config(bg=SURFACE, fg=MUTED, text="PRÁZDNÝ BALÍČEK")
            self.prog_lbl.config(bg=PANEL, text="")
            self.word_lbl.config(bg=PANEL, fg=TEXT, text="Přidej karty přes Editace karet.")
            self.sub_lbl.config(bg=PANEL, text="")
            return

        valid = [c for c in self.queue if c in cards]
        if not valid and (self.good + self.bad) >= max(1, self.total_round):
            return self._show_summary()
        if not valid:
            self._build_queue(cards)
            valid = self.queue

        if self.ans_entry:
            self.ans_entry.config(state="normal")
            self._set_ph_val(self.ans_entry, "")
        if self.hint_btn:
            self.hint_btn.config(state="normal", fg=AMBER)

        self.card = valid.pop()
        self.queue = valid
        rem = len(self.queue) + 1
        tot = max(rem, self.total_round or rem)

        prompt, ans = self._qa(self.card)
        col = self._color(self.subj)
        self.card_box.config(bg=PANEL, highlightbackground=col)
        self.card_top.config(bg=PANEL)
        self.badge_lbl.config(bg=SURFACE, fg=col, text="ZADÁNÍ (A → Q)" if self.reverse_dir else "OTÁZKA (Q → A)")
        self.prog_lbl.config(bg=PANEL, fg=MUTED, text=f"Karta {tot - rem + 1} / {tot}")
        self.word_lbl.config(bg=PANEL, fg=TEXT, text=prompt)
        self.sub_lbl.config(bg=PANEL, fg=MUTED, text="")

        for w in self.opts_fr.winfo_children():
            w.destroy()
        self.opt_btns = []

        if self.mode == "quiz":
            seen, distractors = {_norm(ans)}, []
            others = [c for c in cards if c is not self.card]
            random.shuffle(others)
            for c in others:
                _, cand = self._qa(c)
                if _norm(cand) not in seen:
                    seen.add(_norm(cand))
                    distractors.append(cand)
                if len(distractors) >= min(3, len(cards)) - 1:
                    break
            choices = [ans] + distractors
            random.shuffle(choices)
            for idx, txt in enumerate(choices):
                w = self._btn(self.opts_fr, f"[{idx + 1}]   {txt}", None, PANEL, TEXT, PANEL_HOVER, 11, 16, 10, col)
                w.button.config(command=lambda ch=txt, wr=w: self._choose_opt(ch, wr))
                w.pack(fill="x", pady=4)
                self.opt_btns.append(w)
        elif self.mode == "test" and self.ans_entry:
            self.ans_entry.focus_set()


if __name__ == "__main__":
    root = tk.Tk()
    root.withdraw()
    if "--run" not in sys.argv:
        _setup_folder()
        root.destroy()
        sys.exit(0)
    data = _resolve_data()
    root.deiconify()
    FlashcardsApp(root, data)
    root.mainloop()