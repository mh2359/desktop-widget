# -*- coding: utf-8 -*-
"""أداة سطح المكتب: ساعة، تاريخ هجري/ميلادي، أداء الجهاز، أوقات الصلاة، اختصارات."""
import ctypes, json, math, os, socket, subprocess, sys, threading, time, webbrowser, winsound
import tkinter as tk
from tkinter import messagebox, simpledialog
from datetime import datetime, timedelta, date

import psutil
from PIL import Image, ImageDraw, ImageTk

APP_NAME = "Desktop Widget"
VERSION = "1.0.0"
FROZEN = getattr(sys, "frozen", False)                       # نسخة exe
HERE = os.path.dirname(sys.executable if FROZEN else os.path.abspath(__file__))
RES = getattr(sys, "_MEIPASS", HERE)                         # ملفات البرنامج المرفقة (الخطوط…)
DATA_DIR = os.path.join(os.path.expanduser("~"), ".desktop_widget")   # بيانات المستخدم
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")

sys.path.insert(0, HERE)
from tasks_view import TasksView

# ---------------------------------------------------------------- الإعدادات
CITIES = {
    "الرياض": (24.7136, 46.6753), "مكة المكرمة": (21.4225, 39.8262),
    "المدينة المنورة": (24.4672, 39.6111), "جدة": (21.5433, 39.1728),
    "الدمام": (26.4207, 50.0888), "الخبر": (26.2172, 50.1971),
    "الطائف": (21.2703, 40.4158), "تبوك": (28.3835, 36.5662),
    "بريدة": (26.3260, 43.9750), "أبها": (18.2164, 42.5053),
    "خميس مشيط": (18.3000, 42.7333), "حائل": (27.5114, 41.7208),
    "جازان": (16.8892, 42.5511), "نجران": (17.4924, 44.1277),
    "الأحساء": (25.3800, 49.5880), "ينبع": (24.0895, 38.0618),
    "الجبيل": (27.0046, 49.6460), "عرعر": (30.9753, 41.0381),
    "سكاكا": (29.9697, 40.2064), "الباحة": (20.0129, 41.4677),
}

DEFAULT_CONFIG = {
    "city": "الرياض",
    "lat": 24.7136, "lon": 46.6753,
    "fajr_angle": 18.5,        # أم القرى
    "isha_minutes": 90,        # بعد المغرب (120 في رمضان)
    "offsets": {"fajr": 0, "sunrise": 0, "dhuhr": 0, "asr": 0, "maghrib": 0, "isha": 0},
    "adhan_enabled": True,
    "adhan_file": "adhan.mp3",
    "adhan_fajr_file": "adhan_fajr.mp3",
    "idle_opacity": 0.6,
    "theme": "auto",           # auto | light | dark
    "size_ratio": 0.5,         # 1 = ربع الشاشة، 0.5 = نصفه
    "x": None, "y": None,
    "links": [],
}


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    old = os.path.join(HERE, "config.json")       # الإصدارات القديمة كانت تحفظه بجانب البرنامج
    if not os.path.exists(CONFIG_PATH) and os.path.exists(old):
        os.makedirs(DATA_DIR, exist_ok=True)
        import shutil
        shutil.copyfile(old, CONFIG_PATH)
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass
    for link in cfg.get("links") or []:          # رابط صفحة المواعيد القديمة صار داخل الأداة
        if "claude.ai/artifact" in str(link.get("url", "")):
            link["url"] = TASKS_URL
    return cfg


def save_config(cfg):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------- التاريخ
_k32 = ctypes.windll.kernel32


def win_date(fmt, d=None):
    """تنسيق التاريخ عبر ويندوز بتقويم أم القرى (الافتراضي للغة ar-SA)."""
    buf = ctypes.create_unicode_buffer(128)
    st = None
    if d is not None:
        class SYSTEMTIME(ctypes.Structure):
            _fields_ = [(n, ctypes.c_ushort) for n in
                        ("wYear", "wMonth", "wDayOfWeek", "wDay", "wHour", "wMinute", "wSecond", "wMs")]
        st = ctypes.byref(SYSTEMTIME(d.year, d.month, 0, d.day, 0, 0, 0, 0))
    _k32.GetDateFormatEx("ar-SA", 0, st, fmt, buf, 128, None)
    return buf.value.replace("\xa0", " ")


G_MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو",
            "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
TASKS_URL = "widget:tasks"        # رابط خاص: يفتح صفحة مواعيدي داخل الأداة
APPT_COUNT = 5
DAYS = ["الإثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]


class RtlText(tk.Frame):
    """نص من اليمين لليسار: كل كلمة/رقم في عنصر مستقل مرتب من اليمين.
    (Tk يرتب السطر خطأ إذا بدأ برقم، مثل: ٢٧ جمادى…)"""

    def __init__(self, parent, font, fg, bg, binder=None, gap=4):
        super().__init__(parent, bg=bg)
        self._font, self._fg, self._bg, self._gap = font, fg, bg, gap
        self._binder, self._text, self._parts = binder, None, []
        if binder:
            binder(self)

    def configure(self, cnf=None, **kw):
        if "fg" in kw:
            self._fg = kw.pop("fg")
            for l in self._parts:
                l.configure(fg=self._fg)
        if "bg" in kw:
            self._bg = kw["bg"]
            for l in self._parts:
                l.configure(bg=self._bg)
        text = kw.pop("text", None)
        if kw or cnf:
            super().configure(cnf, **kw)
        if text is not None and text != self._text:
            self._text = text
            words = text.split()
            while len(self._parts) > len(words):
                self._parts.pop().destroy()
            while len(self._parts) < len(words):
                l = tk.Label(self, font=self._font, fg=self._fg, bg=self._bg, padx=0, bd=0)
                l.pack(side="right", padx=(0, self._gap))
                if self._binder:
                    self._binder(l)
                self._parts.append(l)
            for l, w in zip(self._parts, words):
                l.configure(text=w)

    config = configure

    def cget(self, key):
        return self._text or "" if key == "text" else super().cget(key)


_AR = str.maketrans("0123456789.%", "٠١٢٣٤٥٦٧٨٩,٪")


def ar(s):
    """تحويل الأرقام إلى أرقام عربية (٠١٢٣…)."""
    return str(s).translate(_AR)


def hijri_month(d):
    try:
        return int(win_date("M", d))
    except ValueError:
        return 0


# ---------------------------------------------------------------- أوقات الصلاة
def _fix(a, b): a = a - b * math.floor(a / b); return a + b if a < 0 else a
def _sin(d): return math.sin(math.radians(d))
def _cos(d): return math.cos(math.radians(d))
def _tan(d): return math.tan(math.radians(d))
def _asin(x): return math.degrees(math.asin(x))
def _acos(x): return math.degrees(math.acos(max(-1.0, min(1.0, x))))
def _atan2(y, x): return math.degrees(math.atan2(y, x))
def _acot(x): return math.degrees(math.atan(1.0 / x))


def _julian(y, m, d):
    if m <= 2:
        y -= 1; m += 12
    a = y // 100; b = 2 - a + a // 4
    return int(365.25 * (y + 4716)) + int(30.6001 * (m + 1)) + d + b - 1524.5


def _sun(jd):
    D = jd - 2451545.0
    g = _fix(357.529 + 0.98560028 * D, 360)
    q = _fix(280.459 + 0.98564736 * D, 360)
    L = _fix(q + 1.915 * _sin(g) + 0.020 * _sin(2 * g), 360)
    e = 23.439 - 0.00000036 * D
    ra = _fix(_atan2(_cos(e) * _sin(L), _cos(L)) / 15, 24)
    return _asin(_sin(e) * _sin(L)), q / 15 - ra   # الميل، معادلة الزمن


def prayer_times(day, cfg):
    lat, lon = cfg["lat"], cfg["lon"]
    noon_local = datetime(day.year, day.month, day.day, 12)
    tz = noon_local.astimezone().utcoffset().total_seconds() / 3600
    jd = _julian(day.year, day.month, day.day) - lon / (15 * 24)

    def midday(t):
        return _fix(12 - _sun(jd + t)[1], 24)

    def angle_time(angle, t, before_noon=False):
        decl = _sun(jd + t)[0]
        T = _acos((-_sin(angle) - _sin(decl) * _sin(lat)) / (_cos(decl) * _cos(lat))) / 15
        return midday(t) + (-T if before_noon else T)

    def asr(t):
        decl = _sun(jd + t)[0]
        return angle_time(-_acot(1 + _tan(abs(lat - decl))), t)

    t = {"fajr": 5, "sunrise": 6, "dhuhr": 12, "asr": 13, "maghrib": 18}
    for _ in range(2):
        p = {k: v / 24 for k, v in t.items()}
        t = {"fajr": angle_time(cfg["fajr_angle"], p["fajr"], True),
             "sunrise": angle_time(0.833, p["sunrise"], True),
             "dhuhr": midday(p["dhuhr"]),
             "asr": asr(p["asr"]),
             "maghrib": angle_time(0.833, p["maghrib"])}
    adj = tz - lon / 15
    t = {k: v + adj for k, v in t.items()}
    isha = cfg["isha_minutes"] + (30 if hijri_month(day) == 9 else 0)
    t["isha"] = t["maghrib"] + isha / 60
    base = datetime(day.year, day.month, day.day)
    out = {}
    for k in ("fajr", "sunrise", "dhuhr", "asr", "maghrib", "isha"):
        minutes = round(t[k] * 60) + cfg["offsets"].get(k, 0)
        out[k] = base + timedelta(minutes=minutes)
    return out


PRAYER_NAMES = {"fajr": "الفجر", "sunrise": "الشروق", "dhuhr": "الظهر",
                "asr": "العصر", "maghrib": "المغرب", "isha": "العشاء"}
ADHAN_PRAYERS = ("fajr", "dhuhr", "asr", "maghrib", "isha")


def fmt12(dt, seconds=False):
    h = dt.hour % 12 or 12
    s = f"{h}:{dt.minute:02d}" + (f":{dt.second:02d}" if seconds else "")
    return s, ("ص" if dt.hour < 12 else "م")


# ---------------------------------------------------------------- الصوت
_winmm = ctypes.windll.winmm


def mci(cmd):
    return _winmm.mciSendStringW(cmd, None, 0, None)


# ---------------------------------------------------------------- الألوان
THEMES = {   # نفس ألوان صفحة مواعيدي (بنفسجي على كحلي)
    "dark": dict(BG="#0e0c1d", PANEL="#16132b", CARD2="#1d1938", LINE="#2a2550", TEXT="#eceaf6",
                 MUTED="#9893b8", ACC="#9a7cf4", ACC2="#8466ee", GOLD="#f2ae3a", GOLDBG="#33261a",
                 GREEN="#5cc489", RED="#e0776d", HERO="#271f57", ON_ACC="#ffffff"),
    "light": dict(BG="#f4f2fb", PANEL="#ffffff", CARD2="#ece8fb", LINE="#dcd6f3", TEXT="#1b1830",
                  MUTED="#6e6990", ACC="#6d4fe0", ACC2="#5a3dd0", GOLD="#b9770c", GOLDBG="#fbecd2",
                  GREEN="#2e8a4e", RED="#c0453b", HERO="#e2d8ff", ON_ACC="#ffffff"),
}
THEME_ICONS = {"auto": (0xE793, "المظهر: تلقائي حسب ويندوز"),
               "light": (0xE706, "المظهر: فاتح"),
               "dark": (0xE708, "المظهر: داكن")}
BG = PANEL = CARD2 = LINE = TEXT = MUTED = ACC = ACC2 = GOLD = GOLDBG = GREEN = RED = HERO = ON_ACC = ""


def mix(a, b, t):
    """لون بين a و b (t=1 يعني a كاملاً)."""
    a, b = [int(a[i:i + 2], 16) for i in (1, 3, 5)], [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x * t + y * (1 - t)):02x}" for x, y in zip(a, b))


_RIMG = {}


def round_image(w, h, r, fill, border=None, bw=1, bg="#000000"):
    """صورة مستطيل بزوايا دائرية ناعمة (رسم مضاعف ثم تصغير)."""
    w, h = max(2, int(w)), max(2, int(h))
    r = max(0, min(int(r), w // 2, h // 2))
    key = (w, h, r, fill, border, bw, bg)
    img = _RIMG.get(key)
    if img is None:
        k = 3
        im = Image.new("RGB", (w * k, h * k), bg)
        d = ImageDraw.Draw(im)
        if border:
            d.rounded_rectangle((0, 0, w * k - 1, h * k - 1), r * k, fill=border)
            b = max(1, round(bw * k))
            d.rounded_rectangle((b, b, w * k - 1 - b, h * k - 1 - b), max(0, r * k - b), fill=fill)
        else:
            d.rounded_rectangle((0, 0, w * k - 1, h * k - 1), r * k, fill=fill)
        img = ImageTk.PhotoImage(im.resize((w, h), Image.LANCZOS))
        if len(_RIMG) > 800:
            _RIMG.clear()
        _RIMG[key] = img
    return img


def walk(w):
    yield w
    for c in w.winfo_children():
        yield from walk(c)


def sync_cards(root):
    """تحديث مقاسات كل البطاقات من الداخل للخارج."""
    depth = {}

    def visit(w, d):
        if isinstance(w, Card):
            depth.setdefault(d, []).append(w)
            d += 1
        for c in w.winfo_children():
            visit(c, d)
    visit(root, 0)
    root.update_idletasks()
    for d in sorted(depth, reverse=True):          # الأعمق أولاً
        for c in depth[d]:
            c.fit()
        root.update_idletasks()


class Card(tk.Canvas):
    """بطاقة بزوايا دائرية وحدّ رفيع؛ المحتوى يوضع في card.body.
    hug=True: البطاقة بحجم محتواها (للأزرار والشرائح)."""

    def __init__(self, parent, fill, border=None, radius=12, padx=8, pady=6, bg=None, hug=False, bw=1):
        bg = bg or parent.cget("bg")
        super().__init__(parent, bg=bg, highlightthickness=0, bd=0, width=1, height=1)
        self.fill, self.border, self.radius, self.bw = fill, border, radius, bw
        inset = math.ceil(radius * 0.3) + (bw if border else 0)    # المحتوى لا يتجاوز الزاوية الدائرية
        self.padx, self.pady, self.hug = max(padx, inset), max(pady, inset), hug
        self.body = tk.Frame(self, bg=fill)
        self._win = self.create_window(padx, pady, window=self.body, anchor="nw")
        self._img = None
        self.body.bind("<Configure>", self._on_body, add="+")
        self.bind("<Configure>", self._on_cfg, add="+")

    def _on_body(self, e):
        if self.hug:
            w = e.width + 2 * self.padx
            if int(self.cget("width")) != w:
                self.configure(width=w)
            self._center()
        h = e.height + 2 * self.pady
        if int(self.cget("height")) != h:
            self.configure(height=h)

    def _center(self):
        bw = self.body.winfo_reqwidth()
        self.coords(self._win, max(self.padx, (self.winfo_width() - bw) // 2), self.pady)

    def _on_cfg(self, e):
        if self.hug:
            self._center()
        else:
            self.itemconfigure(self._win, width=max(1, e.width - 2 * self.padx))
        self.draw()

    def draw(self):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 4 or h < 4:
            return
        self._img = round_image(w, h, self.radius, self.fill, self.border, self.bw, self.cget("bg"))
        self.delete("bg")
        self.create_image(0, 0, image=self._img, anchor="nw", tags="bg")
        self.tag_lower("bg")

    def fit(self):
        """مقاس البطاقة من محتواها مباشرة (يعمل حتى والنافذة مخفية)."""
        h = self.body.winfo_reqheight() + 2 * self.pady
        if int(self.cget("height")) != h:
            self.configure(height=h)
        if self.hug:
            w = self.body.winfo_reqwidth() + 2 * self.padx
            if int(self.cget("width")) != w:
                self.configure(width=w)

    def recolor(self, fill=None, fg=None, border=False):
        """تغيير لون البطاقة (ولون النص بداخلها إن أُعطي)."""
        old = self.fill
        changed = (fill and fill != old) or border is not False
        if fill:
            self.fill = fill
        if border is not False:
            self.border = border
        stack = [self.body]
        while stack:
            x = stack.pop()
            if isinstance(x, Card):
                if x.cget("bg") == old:
                    x.configure(bg=self.fill); x.draw()
                continue
            try:
                if x.cget("bg") == old:
                    x.configure(bg=self.fill)
                if fg and isinstance(x, (tk.Label, RtlText)) and not getattr(x, "_keep_fg", False):
                    x.configure(fg=fg)
            except tk.TclError:
                pass
            if not isinstance(x, RtlText):
                stack.extend(x.winfo_children())
        if changed:
            self.draw()


def system_theme():
    """مظهر ويندوز الحالي للتطبيقات: light أو dark."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return "light" if winreg.QueryValueEx(k, "AppsUseLightTheme")[0] else "dark"
    except OSError:
        return "dark"


def apply_theme(name):
    globals().update(THEMES[name])
# خط القاهرة (Cairo): العادي للنصوص، والعريض منه للعناوين
FONT = "Cairo"
FONT_BOLD = "Cairo"
ICON_FONT = "Segoe Fluent Icons"
# أيقونة كل موقع حسب رابطه (رموز من خط أيقونات ويندوز)
LINK_ICONS = {"speedtest": 0xEC4A, "pdf": 0xEA90, "madrasati": 0xE7BE,
              "noor": 0xE8F1, "sshr": 0xE779}


class Widget:
    def __init__(self):
        self.cfg = load_config()
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title("الأداة")
        self.root.overrideredirect(True)
        self.root.configure(bg=BG)

        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        # عمودي: نفس المساحة (نسبة من ربع الشاشة) بعرض أقل وطول أكبر
        area = (sw / 2) * (sh / 2) * self.cfg.get("size_ratio", 0.5)
        self.H = min(int(math.sqrt(area / 0.42)), sh - 40)
        self.W = max(int(area / self.H), min(360, sw // 3))      # لا تضيق على الشاشات الصغيرة
        self.s = self.W / 460
        import tkinter.font as tkfont
        fams = set(tkfont.families(self.root))
        global FONT, FONT_BOLD
        if FONT not in fams or FONT_BOLD not in fams:
            FONT, FONT_BOLD = ("Dubai Medium", "Dubai") if "Dubai" in fams else ("Segoe UI", "Segoe UI")
        global ICON_FONT
        if ICON_FONT not in fams:
            ICON_FONT = "Segoe MDL2 Assets"
        x = self.cfg["x"] if self.cfg["x"] is not None else sw - self.W - 24
        y = self.cfg["y"] if self.cfg["y"] is not None else 24
        x = max(0, min(x, sw - 80)); y = max(0, min(y, sh - 80))
        self.root.geometry(f"{self.W}x{self.H}+{x}+{y}")
        self.root.attributes("-topmost", False)
        self.alpha = self.cfg["idle_opacity"]
        self.root.attributes("-alpha", self.alpha)

        self.online = None
        self.net_prev = psutil.net_io_counters()
        self.net_prev_t = time.time()
        self.fired = set()
        self.adhan_playing = False
        self.banner_until = None
        self.times_day = None
        psutil.cpu_percent(None)

        self.theme = self.current_theme()
        apply_theme(self.theme)
        self.root.configure(bg=BG)
        self.tasks = TasksView(self)
        self.build()
        self.make_menu()
        if os.path.exists(self.startup_path()):
            try:
                self.write_startup()      # لو انتقل البرنامج لمكان آخر يبقى التشغيل مع ويندوز صحيحاً
            except OSError:
                pass
        self.tick_once()          # تعبئة النصوص قبل حساب الارتفاع
        self.fit_height()
        self.root.deiconify()
        self.root.update_idletasks()
        self.round_corners()

        threading.Thread(target=self.net_loop, daemon=True).start()
        self.tick()
        self.hover_loop()
        self.root.bind("<FocusIn>", lambda e: self.root.after(10, self.send_to_bottom))
        self.keep_bottom()

    # ---------------------------------------------------- واجهة
    def f(self, size, weight="normal", family=None):
        family = family or (FONT_BOLD if weight == "bold" else FONT)
        return (family, max(8, int(size * self.s)), weight)

    def rtext(self, parent, size=11, color=None, bg=None, bold=False):
        import tkinter.font as tkfont
        font = self.f(size, "bold" if bold else "normal")
        gap = max(3, tkfont.Font(root=self.root, font=font).measure(" "))
        return RtlText(parent, font, color or TEXT, bg or PANEL, binder=self.bind_common, gap=gap)

    def bind_common(self, w):
        if not getattr(w, "_clickable", False):
            w.bind("<ButtonPress-1>", self.drag_start)
            w.bind("<B1-Motion>", self.drag_move)
            w.bind("<ButtonRelease-1>", self.drag_end)
        w.bind("<Button-3>", self.show_menu)

    def label(self, parent, text="", size=11, color=None, weight="normal", bg=None, **kw):
        color = color or TEXT; bg = bg or PANEL
        return tk.Label(parent, text=text, fg=color, bg=bg, font=self.f(size, weight), **kw)

    def card(self, parent, fill=None, border="", radius=14, padx=10, pady=8, hug=False, bg=None):
        """بطاقة مستديرة بمقاسات تتبع حجم الأداة. border="" يعني لون الحد الافتراضي."""
        s = self.s
        return Card(parent, fill or PANEL, LINE if border == "" else border, max(4, int(radius * s)),
                    int(padx * s), int(pady * s), bg=bg, hug=hug, bw=max(1, round(1.3 * s)))

    def clickable(self, card, cmd, hover=None, tip=None):
        """النقر على أي جزء من البطاقة، مع تلوين عند المرور."""
        for x in walk(card):
            x._clickable = True
            x.configure(cursor="hand2")
            x.bind("<Button-1>", lambda e: cmd())
        if not (hover or tip):
            return
        base = card.fill

        def enter(e):
            if hover:
                card.recolor(hover)
            if tip and not getattr(card, "_tipped", False):
                card._tipped = True
                self.show_tip(card, tip)

        def leave(e):
            def check():
                if not card.winfo_exists():
                    return
                px, py = card.winfo_pointerxy()
                x, y = card.winfo_rootx(), card.winfo_rooty()
                if not (x <= px < x + card.winfo_width() and y <= py < y + card.winfo_height()):
                    if hover:
                        card.recolor(base)
                    if tip:
                        card._tipped = False
                        self.hide_tip()
            card.after(15, check)
        for x in walk(card):
            x.bind("<Enter>", enter, add="+")
            x.bind("<Leave>", leave, add="+")

    def build(self):
        s = self.s
        p = int(14 * s)
        outer = tk.Frame(self.root, bg=BG, highlightthickness=1, highlightbackground=LINE)
        outer.pack(fill="both", expand=True)
        self.outer = outer

        # --- الساعة والتاريخ
        top = tk.Frame(outer, bg=BG)
        top.pack(fill="x", padx=p, pady=(p, p // 2))
        mode = self.cfg.get("theme", "auto")
        code, tip = THEME_ICONS.get(mode, THEME_ICONS["auto"])
        ti = tk.Label(outer, text=chr(code), bg=BG, fg=MUTED, cursor="hand2",
                      font=(ICON_FONT, max(9, int(13 * s))))
        ti._clickable = True
        ti.place(x=p // 2, y=p // 2)
        ti.bind("<Button-1>", lambda e: (self.hide_tip(), self.cycle_theme()))
        ti.bind("<Enter>", lambda e: (ti.configure(fg=ACC), self.show_tip(ti, tip, below=True)))
        ti.bind("<Leave>", lambda e: (ti.configure(fg=MUTED), self.hide_tip()))
        clock_box = tk.Frame(top, bg=BG)
        clock_box.pack()
        self.clock = self.label(clock_box, size=40, weight="bold", bg=BG)
        self.clock.pack(side="right")
        self.ampm = self.label(clock_box, size=16, color=ACC, weight="bold", bg=BG)
        self.ampm.pack(side="right", anchor="s", pady=(0, int(12 * s)), padx=(0, 6))
        self.hijri_lbl = self.rtext(top, 15, TEXT, BG, bold=True)
        self.hijri_lbl.pack()
        self.greg_lbl = self.rtext(top, 11, MUTED, BG)
        self.greg_lbl.pack()

        # --- شريط الأذان والتذكير
        self.banner = self.card(outer, GOLDBG, None, radius=16, padx=10, pady=6)
        bb = self.banner.body
        self.banner_lbl = self.rtext(bb, 10.5, GOLD, GOLDBG, bold=True)
        self.banner_lbl.pack(side="right")
        btn = self.card(bb, GOLD, None, radius=12, padx=10, pady=1, hug=True)
        btn.pack(side="left")
        self.banner_btn = tk.Label(btn.body, text="إيقاف الأذان", bg=GOLD, fg=BG, font=self.f(9.5, "bold"))
        self.banner_btn.pack()
        self.clickable(btn, lambda: self.stop_adhan(hide=True))

        # --- أوقات الصلاة، المواعيد، أداء الجهاز
        prayer = self.card(outer, radius=20, padx=10, pady=8)
        prayer.pack(fill="x", padx=p, pady=(0, p // 2))
        self.build_prayer(prayer.body)
        appt = self.card(outer, radius=20, padx=10, pady=8)
        appt.pack(fill="x", padx=p, pady=(p // 2, p // 2))
        self.build_appts(appt.body)
        sysp = self.card(outer, radius=20, padx=10, pady=8)
        sysp.pack(fill="x", padx=p, pady=(p // 2, 0))
        self.build_system(sysp.body)

        # --- الروابط
        self.links_box = tk.Frame(outer, bg=BG)
        self.links_box.pack(fill="x", padx=p, pady=(p, 0))

        # --- أزرار الطاقة
        power = tk.Frame(outer, bg=BG)
        power.pack(fill="x", padx=p, pady=p)
        for i in range(3):
            power.columnconfigure(i, weight=1, uniform="pw")
        self.button(power, "إيقاف التشغيل", self.shutdown, RED).grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.button(power, "إعادة التشغيل", self.restart).grid(row=0, column=1, sticky="ew", padx=4)
        self.button(power, "قفل", self.lock).grid(row=0, column=2, sticky="ew", padx=(4, 0))
        self.build_links()

        # سحب النافذة + القائمة
        for w in self.all_widgets(self.root):
            self.bind_common(w)

    def fit_height(self):
        """ارتفاع النافذة = ارتفاع محتواها، حتى لا ينقص شيء عند إضافة روابط."""
        if self.tasks.is_open:
            return
        sync_cards(self.outer)
        sh = self.root.winfo_screenheight()
        self.H = min(self.outer.winfo_reqheight(), sh - 40)
        y = min(self.root.winfo_y(), max(0, sh - self.H - 40))
        self.root.geometry(f"{self.W}x{self.H}+{self.root.winfo_x()}+{y}")

    def open_tasks(self, item=None):
        """صفحة المهام والمواعيد داخل الأداة نفسها."""
        self.tasks.show(item)

    def all_widgets(self, w):
        yield w
        for c in w.winfo_children():
            yield from self.all_widgets(c)

    def button(self, parent, text, cmd, color=None):
        b = self.card(parent, PANEL, radius=14, padx=4, pady=5)
        tk.Label(b.body, text=text, bg=PANEL, fg=color or TEXT, font=self.f(9.5, "bold")).pack()
        self.clickable(b, cmd, hover=CARD2)
        return b

    def badge(self, parent, text, fill=None, fg=None, size=8.5, bg=None):
        """دائرة/كبسولة صغيرة فيها رقم أو كلمة."""
        c = self.card(parent, fill or CARD2, None, radius=12, padx=8, pady=1, hug=True, bg=bg)
        lbl = tk.Label(c.body, text=text, bg=c.fill, fg=fg or TEXT, font=self.f(size, "bold"))
        lbl.pack()
        c.lbl = lbl
        return c

    def build_prayer(self, box):
        """أوقات الصلاة: مربعات صغيرة في صف واحد، والقادمة مميزة."""
        head = tk.Frame(box, bg=PANEL)
        head.pack(fill="x", pady=(0, 4))
        self.next_lbl = self.rtext(head, 9.5, GOLD, bold=True)
        self.next_lbl.pack(side="right")
        self.city_lbl = self.label(head, self.cfg["city"], 8.5, MUTED)
        self.city_lbl.pack(side="left")
        grid = tk.Frame(box, bg=PANEL)
        grid.pack(fill="x")
        self.prayer_rows = {}
        keys = list(PRAYER_NAMES)
        for i, k in enumerate(keys):
            col = len(keys) - 1 - i              # من اليمين لليسار
            grid.columnconfigure(col, weight=1, uniform="pr")
            t = self.card(grid, CARD2, None, radius=12, padx=1, pady=3)
            t.grid(row=0, column=col, sticky="nsew", padx=2)
            n = tk.Label(t.body, text=PRAYER_NAMES[k], bg=CARD2, fg=MUTED, font=self.f(7.5))
            n.pack()
            v = tk.Label(t.body, text="", bg=CARD2, fg=TEXT, font=self.f(9, "bold"))
            v.pack()
            self.prayer_rows[k] = (t, n, v)

    def build_appts(self, box):
        """لوحة أقرب المواعيد من صفحة مواعيدي."""
        s = self.s
        head = tk.Frame(box, bg=PANEL)
        head.pack(fill="x", pady=(0, 4))
        self.label(head, "المواعيد القريبة", 11, weight="bold").pack(side="right")
        self.appt_count = self.badge(head, "")
        self.appt_count.pack(side="right", padx=6)
        op = self.card(head, CARD2, None, radius=10, padx=6, pady=2, hug=True)
        op.pack(side="left")
        tk.Label(op.body, text=chr(0xE8BF), font=(ICON_FONT, max(8, int(11 * s))),
                 bg=CARD2, fg=ACC).pack(side="right")
        tk.Label(op.body, text="مواعيدي", bg=CARD2, fg=TEXT, font=self.f(8.5, "bold")).pack(side="right", padx=(0, 4))
        self.clickable(op, self.open_tasks, hover=LINE)
        self.appt_empty = self.rtext(box, 8.5, MUTED)
        body = tk.Frame(box, bg=PANEL)
        body.pack(fill="x")
        self.appt_body = body
        self.appt_rows = []
        d = max(9, int(12 * s))
        for i in range(APPT_COUNT):
            r = tk.Frame(body, bg=PANEL)
            dot = tk.Canvas(r, width=d, height=d, bg=PANEL, highlightthickness=0)
            dot.pack(side="right", padx=(0, 6))
            title = self.appt_text(r, 9.5, TEXT, i, PANEL, bold=True)
            title.pack(side="right")
            who = self.appt_text(r, 8, MUTED, i, PANEL)
            who.pack(side="right", padx=(6, 0))
            pill = self.card(r, CARD2, None, radius=12, padx=7, pady=0, hug=True)
            pill.pack(side="left")
            when = self.appt_text(pill.body, 8, MUTED, i, CARD2, bold=True)
            when.pack()
            for x in (r, dot, pill, pill.body):
                self.appt_bind(x, i)
            self.appt_rows.append((r, dot, title, who, pill, when))
        self.appt_items = []

    def appt_text(self, parent, size, color, i, bg, bold=False):
        import tkinter.font as tkfont
        font = self.f(size, "bold" if bold else "normal")
        gap = max(3, tkfont.Font(root=self.root, font=font).measure(" "))
        return RtlText(parent, font, color, bg, binder=lambda x: self.appt_bind(x, i), gap=gap)

    def appt_bind(self, x, i):
        """النقر على موعد في اللوحة يفتحه في صفحة المهام."""
        x._clickable = True
        x.configure(cursor="hand2")
        x.bind("<Button-1>", lambda e: self.open_tasks(self.appt_items[i]) if i < len(self.appt_items) else None)
        x.bind("<Button-3>", self.show_menu)

    def update_appts(self, now):
        upcoming = self.tasks.upcoming(now, APPT_COUNT)
        self.appt_items = [it["_src"] for _, _, it in upcoming]
        total = self.tasks.upcoming_count(now)
        self.appt_count.lbl.configure(text=ar(total))
        msg = None if upcoming else "لا توجد مواعيد قادمة ، اضغط مواعيدي للإضافة"
        if msg:
            self.appt_empty.configure(text=msg)
            if not self.appt_empty.winfo_manager():
                self.appt_empty.pack(anchor="e", before=self.appt_body)
        elif self.appt_empty.winfo_manager():
            self.appt_empty.pack_forget()
        d = max(9, int(12 * self.s))
        for i, (r, dot, title, who, pill, when) in enumerate(self.appt_rows):
            if i >= len(upcoming):
                if r.winfo_manager():
                    r.pack_forget()
                continue
            w, timed, it = upcoming[i]
            t = str(it.get("title", "")).strip() or "بدون عنوان"
            if len(t) > 22:
                t = t[:21] + "…"
            title.configure(text=t.translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")))
            who.configure(text=str(it.get("label") or ""))
            c = str(it.get("color") or "")
            c = c if len(c) == 7 and c.startswith("#") and all(ch in "0123456789abcdefABCDEF" for ch in c[1:]) else ACC
            key = (c, self.theme)
            if getattr(dot, "_key", None) != key:
                dot._key = key
                dot.delete("all")
                bw = max(2, round(2.4 * self.s))
                dot.create_oval(bw / 2 + 1, bw / 2 + 1, d - bw / 2 - 1, d - bw / 2 - 1, outline=c, width=bw, fill=PANEL)
            days = (w.date() - now.date()).days
            if days == 0:
                day = "اليوم"
            elif days == 1:
                day = "غداً"
            elif days < 7:
                day = DAYS[w.weekday()]
            else:
                day = f"{ar(w.day)} {G_MONTHS[w.month - 1]}"
            if timed:
                sx, ap = fmt12(w)
                day += f" {ar(sx)} {ap}"
            when.configure(text=day)
            soon = days == 0
            pill.recolor(GOLDBG if soon else CARD2, fg=GOLD if soon else MUTED)
            if not r.winfo_manager():
                r.pack(fill="x", pady=2)
        if not upcoming:
            self.appt_body.configure(height=1)          # Tk لا يصغّر الإطار الفارغ وحده
        shape = (msg, min(len(upcoming), APPT_COUNT))
        if shape != getattr(self, "_appt_shape", shape):
            self.root.after_idle(self.fit_height)       # تغيّر عدد الأسطر: عدّل ارتفاع النافذة
        self._appt_shape = shape

    def build_system(self, box):
        self.label(box, "أداء الجهاز", 11, weight="bold", anchor="e").pack(fill="x", pady=(0, 2))
        self.cpu_lbl, self.cpu_bar = self.meter(box, "المعالج")
        self.ram_lbl, self.ram_bar = self.meter(box, "الذاكرة")
        self.disk_lbl, self.disk_bar = self.meter(box, "القرص")
        net = tk.Frame(box, bg=PANEL)
        net.pack(fill="x", pady=(4, 0))
        self.label(net, "الإنترنت", 9).pack(side="right")
        self.net_dot = tk.Canvas(net, width=int(9 * self.s), height=int(9 * self.s),
                                 bg=PANEL, highlightthickness=0)
        self.net_dot.pack(side="right", padx=6)
        self.net_state = self.label(net, "جارٍ الفحص…", 9, MUTED)
        self.net_state.pack(side="left")
        self.speed_lbl = self.rtext(box, 8.5, MUTED)
        self.speed_lbl.pack(anchor="e")

    def meter(self, box, name):
        row = tk.Frame(box, bg=PANEL)
        row.pack(fill="x", pady=(2, 0))
        self.label(row, name, 9).pack(side="right")
        val = self.rtext(row, 9, ACC, bold=True)
        val.pack(side="left")
        bar = tk.Canvas(box, height=max(4, int(6 * self.s)), bg=PANEL, highlightthickness=0)
        bar.pack(fill="x", pady=(1, 3))
        return val, bar

    def set_bar(self, bar, pct):
        w = bar.winfo_width(); h = bar.winfo_height()
        if w < 4:
            return
        color = ACC if pct < 60 else (GOLD if pct < 85 else RED)
        fw = max(h, int(w * pct / 100))
        bar.delete("all")
        bar._imgs = (round_image(w, h, h // 2, CARD2, bg=PANEL), round_image(fw, h, h // 2, color, bg=CARD2))
        bar.create_image(0, 0, image=bar._imgs[0], anchor="nw")
        bar.create_image(w, 0, image=bar._imgs[1], anchor="ne")        # يمتلئ من اليمين

    def build_links(self):
        for c in self.links_box.winfo_children():
            c.destroy()
        links = self.cfg.get("links") or []
        if not links:
            hint = self.label(self.links_box, "أضف مواقعك: زر الفأرة الأيمن ← إضافة رابط", 10, MUTED, bg=BG)
            hint.pack()
            hint.bind("<Button-3>", self.show_menu)
            return
        cols = min(len(links), 6)
        for c in range(6):
            self.links_box.columnconfigure(c, weight=0, uniform="")
        for c in range(cols):
            self.links_box.columnconfigure(c, weight=1, uniform="ln")
        for i, item in enumerate(links[:12]):
            b = self.icon_button(self.links_box, item)
            b.grid(row=i // cols, column=cols - 1 - i % cols, sticky="ew", padx=3, pady=3)
        for w in self.all_widgets(self.links_box):
            w.bind("<Button-3>", self.show_menu)

    def icon_for(self, item):
        if item.get("icon"):
            return chr(int(item["icon"], 16))
        url = item["url"].lower()
        for key, code in LINK_ICONS.items():
            if key in url:
                return chr(code)
        return chr(0xE774)     # كرة أرضية

    def icon_button(self, parent, item):
        b = self.card(parent, PANEL, radius=16, padx=2, pady=7)
        tk.Label(b.body, text=self.icon_for(item), bg=PANEL, fg=ACC,
                 font=(ICON_FONT, max(10, int(17 * self.s)))).pack()
        go = (lambda: self.open_tasks()) if item["url"] == TASKS_URL else (lambda: webbrowser.open(item["url"]))
        self.clickable(b, go, hover=CARD2, tip=item["name"])
        return b

    def show_tip(self, w, text, below=False):
        self.hide_tip()
        tip = tk.Toplevel(self.root)
        tip.overrideredirect(True)
        tip.attributes("-topmost", True)
        tip.configure(bg=LINE)
        inner = tk.Frame(tip, bg=CARD2)
        inner.pack(padx=1, pady=1)
        t = RtlText(inner, self.f(9), TEXT, CARD2, gap=max(3, int(4 * self.s)))
        t.configure(text=text)
        t.pack(padx=8, pady=2)
        tip.update_idletasks()
        x = w.winfo_rootx() + w.winfo_width() // 2 - tip.winfo_width() // 2
        y = w.winfo_rooty() + w.winfo_height() + 4 if below else w.winfo_rooty() - tip.winfo_height() - 4
        tip.geometry(f"+{x}+{y}")
        self._tip = tip

    def hide_tip(self):
        if getattr(self, "_tip", None):
            self._tip.destroy()
            self._tip = None

    def hwnd(self):
        return ctypes.windll.user32.GetParent(self.root.winfo_id())

    def send_to_bottom(self):
        """إرسال النافذة خلف كل البرامج (HWND_BOTTOM) بدون تفعيلها."""
        if getattr(self, "_dragging", False) or (hasattr(self, "tasks") and self.tasks.is_open):
            return
        SWP = 0x0002 | 0x0001 | 0x0010   # NOMOVE | NOSIZE | NOACTIVATE
        ctypes.windll.user32.SetWindowPos(self.hwnd(), 1, 0, 0, 0, 0, SWP)

    # ---------------------------------------------------- المظهر
    def current_theme(self):
        mode = self.cfg.get("theme", "auto")
        return mode if mode in THEMES else system_theme()

    def cycle_theme(self):
        order = ["auto", "light", "dark"]
        mode = self.cfg.get("theme", "auto")
        self.cfg["theme"] = order[(order.index(mode) + 1) % 3] if mode in order else "light"
        save_config(self.cfg)
        self.rebuild()

    def rebuild(self):
        banner_text = self.banner_lbl.cget("text") if self.banner.winfo_ismapped() else None
        self.theme = self.current_theme()
        apply_theme(self.theme)
        self.root.configure(bg=BG)
        self.outer.destroy()
        self.build()
        self.tasks.rebuild()
        self.times_day = None
        self.tick_once()
        self.fit_height()
        self.round_corners()
        if banner_text:
            self.banner_lbl.configure(text=banner_text)
            self.banner.pack(fill="x", padx=int(14 * self.s), pady=(0, int(8 * self.s)), after=self.outer.winfo_children()[0])
        self.tick_once()

    def keep_bottom(self):
        self.send_to_bottom()
        self.root.after(500, self.keep_bottom)

    def round_corners(self):
        try:
            hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
            pref = ctypes.c_int(2)   # DWMWCP_ROUND (ويندوز 11)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(pref), 4)
        except Exception:
            pass

    # ---------------------------------------------------- القائمة
    def make_menu(self):
        m = tk.Menu(self.root, tearoff=0, font=(FONT, 10))
        cities = tk.Menu(m, tearoff=0, font=(FONT, 10))
        self.city_var = tk.StringVar(value=self.cfg["city"])
        for name in CITIES:
            cities.add_radiobutton(label=name, variable=self.city_var, value=name,
                                   command=lambda n=name: self.set_city(n))
        m.add_cascade(label="المدينة", menu=cities)
        self.adhan_var = tk.BooleanVar(value=self.cfg["adhan_enabled"])
        m.add_checkbutton(label="تشغيل الأذان", variable=self.adhan_var, command=self.toggle_adhan)
        m.add_command(label="تجربة الأذان", command=lambda: self.fire_adhan("dhuhr"))
        self.startup_var = tk.BooleanVar(value=os.path.exists(self.startup_path()))
        m.add_checkbutton(label="التشغيل مع ويندوز", variable=self.startup_var, command=self.toggle_startup)
        m.add_separator()
        m.add_command(label="إضافة رابط…", command=self.add_link)
        m.add_command(label="تعديل الروابط والإعدادات (ملف)", command=self.edit_config)
        m.add_command(label="إعادة تحميل الإعدادات", command=self.reload_config)
        m.add_command(label="فتح مجلد البيانات (ملفات الأذان)", command=self.open_data_dir)
        m.add_separator()
        m.add_command(label=f"الإصدار {ar(VERSION)}", state="disabled")
        m.add_command(label="إغلاق الأداة", command=self.quit)
        self.menu = m

    def open_data_dir(self):
        os.makedirs(DATA_DIR, exist_ok=True)
        os.startfile(DATA_DIR)

    def show_menu(self, e):
        self.menu.tk_popup(e.x_root, e.y_root)

    def set_city(self, name):
        self.cfg["city"] = name
        self.cfg["lat"], self.cfg["lon"] = CITIES[name]
        self.city_lbl.configure(text=name)
        self.times_day = None
        save_config(self.cfg)

    def toggle_adhan(self):
        self.cfg["adhan_enabled"] = self.adhan_var.get()
        save_config(self.cfg)

    def startup_path(self):
        return os.path.join(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs\Startup",
                            "desktop_widget.vbs")

    def write_startup(self):
        """ملف التشغيل مع ويندوز يشير لمكان البرنامج الحالي (exe أو بايثون)."""
        if FROZEN:
            cmd = f'"""{sys.executable}"""'
        else:
            exe = sys.executable.replace("python.exe", "pythonw.exe")
            cmd = f'"""{exe}"" ""{os.path.abspath(__file__)}"""'
        with open(self.startup_path(), "w", encoding="utf-16") as f:
            f.write(f'CreateObject("WScript.Shell").Run {cmd}, 0\n')

    def toggle_startup(self):
        path = self.startup_path()
        if self.startup_var.get():
            self.write_startup()
        elif os.path.exists(path):
            os.remove(path)

    def add_link(self):
        name = simpledialog.askstring("إضافة رابط", "اسم الموقع:", parent=self.root)
        if not name:
            return
        url = simpledialog.askstring("إضافة رابط", "عنوان الموقع (URL):", parent=self.root)
        if not url:
            return
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        self.cfg.setdefault("links", []).append({"name": name, "url": url})
        save_config(self.cfg)
        self.build_links()
        self.fit_height()

    def edit_config(self):
        save_config(self.cfg)
        subprocess.Popen(["notepad.exe", CONFIG_PATH])

    def reload_config(self):
        pos = (self.cfg["x"], self.cfg["y"])
        self.cfg = load_config()
        self.cfg["x"], self.cfg["y"] = pos
        self.city_lbl.configure(text=self.cfg["city"])
        self.city_var.set(self.cfg["city"])
        self.times_day = None
        self.build_links()
        self.fit_height()

    def quit(self):
        self.stop_adhan()
        self.root.destroy()

    # ---------------------------------------------------- السحب
    def drag_start(self, e):
        self._dragging = True
        self._drag = (e.x_root - self.root.winfo_x(), e.y_root - self.root.winfo_y())

    def drag_move(self, e):
        dx, dy = self._drag
        self.root.geometry(f"+{e.x_root - dx}+{e.y_root - dy}")

    def drag_end(self, e):
        self._dragging = False
        self.send_to_bottom()
        self.cfg["x"], self.cfg["y"] = self.root.winfo_x(), self.root.winfo_y()
        save_config(self.cfg)

    # ---------------------------------------------------- الشفافية عند المرور
    def hover_loop(self):
        px, py = self.root.winfo_pointerxy()
        x, y = self.root.winfo_rootx(), self.root.winfo_rooty()
        inside = x <= px < x + self.W and y <= py < y + self.H
        target = 1.0 if inside or self.adhan_playing or self.tasks.is_open or self.banner_until else self.cfg["idle_opacity"]
        if abs(self.alpha - target) > 0.01:
            self.alpha += max(-0.08, min(0.08, target - self.alpha))
            self.root.attributes("-alpha", self.alpha)
            self.root.after(20, self.hover_loop)
        else:
            self.root.after(120, self.hover_loop)

    # ---------------------------------------------------- التحديث
    def net_loop(self):
        while True:
            try:
                socket.create_connection(("1.1.1.1", 53), timeout=3).close()
                ok = True
            except OSError:
                try:
                    socket.create_connection(("8.8.8.8", 53), timeout=3).close()
                    ok = True
                except OSError:
                    ok = False
            self.online = ok
            time.sleep(5)

    def tick(self):
        now = datetime.now()
        if now.second % 3 == 0 and self.cfg.get("theme", "auto") == "auto" and system_theme() != self.theme:
            self.rebuild()          # ويندوز غيّر المظهر
        else:
            self.tick_once()
        self.root.after(1000 - datetime.now().microsecond // 1000 + 5, self.tick)

    def tick_once(self):
        now = datetime.now()
        t, ap = fmt12(now, seconds=True)
        self.clock.configure(text=ar(t))
        self.ampm.configure(text=ap)
        self.hijri_lbl.configure(text=ar(win_date("d MMMM yyyy")) + " هـ")
        self.greg_lbl.configure(text=f"{DAYS[now.weekday()]} ، {ar(now.day)} {G_MONTHS[now.month - 1]} {ar(now.year)} م")

        self.update_appts(now)
        self.tasks.tick(now)
        for it, w in self.tasks.due_reminders(now):
            self.show_reminder(it, w)

        # الأداء
        cpu = psutil.cpu_percent(None)
        ram = psutil.virtual_memory()
        self.cpu_lbl.configure(text=ar(f"{cpu:.0f}%"))
        self.ram_lbl.configure(text=ar(f"{ram.percent:.0f}%   {ram.used / 2**30:.1f} / {ram.total / 2**30:.1f}") + " جيجا")
        self.set_bar(self.cpu_bar, cpu)
        self.set_bar(self.ram_bar, ram.percent)
        disk = psutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\")
        self.disk_lbl.configure(text=ar(f"{disk.percent:.0f}%   {disk.used / 2**30:.0f} / {disk.total / 2**30:.0f}") + " جيجا")
        self.set_bar(self.disk_bar, disk.percent)
        io = psutil.net_io_counters(); tn = time.time()
        dt = max(0.1, tn - self.net_prev_t)
        down = (io.bytes_recv - self.net_prev.bytes_recv) / dt
        up = (io.bytes_sent - self.net_prev.bytes_sent) / dt
        self.net_prev, self.net_prev_t = io, tn
        self.speed_lbl.configure(text=f"تنزيل {self.human(down)}    رفع {self.human(up)}")
        d = int(9 * self.s)
        self.net_dot.delete("all")
        color = MUTED if self.online is None else (GREEN if self.online else RED)
        self.net_dot.create_oval(1, 1, d - 1, d - 1, fill=color, width=0)
        if self.online is not None:
            self.net_state.configure(text="متصل" if self.online else "غير متصل",
                                     fg=GREEN if self.online else RED)

        self.update_prayers(now)

    @staticmethod
    def human(b):
        for unit in ("بايت/ث", "ك.ب/ث", "م.ب/ث", "ج.ب/ث"):
            if b < 1024:
                return (ar(f"{b:.0f}") if unit == "بايت/ث" else ar(f"{b:.1f}")) + " " + unit
            b /= 1024
        return ar(f"{b:.1f}") + " ت.ب/ث"

    def update_prayers(self, now):
        today = now.date()
        if self.times_day != today:
            self.times_day = today
            self.times = prayer_times(today, self.cfg)
            self.times_tomorrow = prayer_times(today + timedelta(days=1), self.cfg)
            for k, (r, n, v) in self.prayer_rows.items():
                s, ap = fmt12(self.times[k])
                v.configure(text=ar(s))

        nxt = next((k for k in PRAYER_NAMES if self.times[k] > now), None)
        nxt_time = self.times[nxt] if nxt else self.times_tomorrow["fajr"]
        nxt = nxt or "fajr"
        for k, (r, n, v) in self.prayer_rows.items():
            on = k == nxt
            r.recolor(ACC2 if on else CARD2)
            n.configure(fg=ON_ACC if on else MUTED); v.configure(fg=ON_ACC if on else TEXT)
        left = int((nxt_time - now).total_seconds())
        h, rem = divmod(left, 3600); m, s = divmod(rem, 60)
        label = "الشروق" if nxt == "sunrise" else f"صلاة {PRAYER_NAMES[nxt]}"
        self.next_lbl.configure(text=f"{label} بعد " + ar(f"{h:02d}:{m:02d}:{s:02d}"))

        # الأذان
        for k in ADHAN_PRAYERS:
            key = (today, k)
            pt = self.times[k]
            if key not in self.fired and pt <= now < pt + timedelta(seconds=60):
                self.fired.add(key)
                self.fire_adhan(k)
        if self.banner_until and now > self.banner_until:
            self.stop_adhan(hide=True)

    # ---------------------------------------------------- الأذان
    def fire_adhan(self, k):
        self.banner_btn.configure(text="إيقاف الأذان")
        self.banner_lbl.configure(text=f"حان الآن موعد أذان {PRAYER_NAMES[k]} - {self.cfg['city']}")
        self.banner.pack(fill="x", padx=int(14 * self.s), pady=(0, int(8 * self.s)), after=self.outer.winfo_children()[0])
        self.banner_until = datetime.now() + timedelta(minutes=10)
        if not self.cfg["adhan_enabled"]:
            return
        self.stop_adhan()
        path = None
        names = ([self.cfg["adhan_fajr_file"]] if k == "fajr" else []) + [self.cfg["adhan_file"]]
        for name in names:                         # مجلد البيانات أولاً، ثم بجانب البرنامج
            for folder in (DATA_DIR, HERE, RES):
                if name and os.path.exists(os.path.join(folder, name)):
                    path = path or os.path.join(folder, name)
        if path:
            mci(f'open "{path}" type mpegvideo alias adhan')
            mci("play adhan")
        else:
            winsound.PlaySound("SystemAsterisk", winsound.SND_ALIAS | winsound.SND_ASYNC)
        self.adhan_playing = True

    def show_reminder(self, it, w):
        from tasks_view import day_name, t12
        when = day_name(w.date()) + (" " + t12(it["time"]) if it.get("time") else "")
        self.banner_lbl.configure(text=f"تذكير: {it.get('title', '')} - {when}")
        self.banner_btn.configure(text="حسناً")
        if not self.banner.winfo_manager():
            self.banner.pack(fill="x", padx=int(14 * self.s), pady=(0, int(8 * self.s)), after=self.outer.winfo_children()[0])
        self.banner_until = datetime.now() + timedelta(minutes=10)
        winsound.PlaySound("SystemNotification", winsound.SND_ALIAS | winsound.SND_ASYNC)
        self.fit_height()

    def stop_adhan(self, hide=False):
        mci("close adhan")
        self.adhan_playing = False
        if hide:
            self.banner.pack_forget()
            self.banner_until = None

    # ---------------------------------------------------- الطاقة
    def shutdown(self):
        if messagebox.askyesno("إيقاف التشغيل", "هل تريد إيقاف تشغيل الجهاز الآن؟", parent=self.root):
            subprocess.Popen(["shutdown", "/s", "/t", "0"], creationflags=0x08000000)

    def restart(self):
        if messagebox.askyesno("إعادة التشغيل", "هل تريد إعادة تشغيل الجهاز الآن؟", parent=self.root):
            subprocess.Popen(["shutdown", "/r", "/t", "0"], creationflags=0x08000000)

    def lock(self):
        ctypes.windll.user32.LockWorkStation()


def load_fonts():
    """تحميل الخطوط المرفقة مع البرنامج لهذه العملية فقط (بدون تثبيتها في ويندوز)."""
    folder = os.path.join(RES, "assets", "fonts")
    if os.path.isdir(folder):
        for name in os.listdir(folder):
            if name.lower().endswith((".ttf", ".otf")):
                ctypes.windll.gdi32.AddFontResourceExW(os.path.join(folder, name), 0x10, 0)   # FR_PRIVATE


def already_running():
    """نسخة واحدة فقط من الأداة."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW(None, False, "DesktopWidget.SingleInstance")
    return ctypes.get_last_error() == 183          # ERROR_ALREADY_EXISTS


if __name__ == "__main__":
    if already_running():
        sys.exit(0)
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    load_fonts()
    Widget().root.mainloop()
