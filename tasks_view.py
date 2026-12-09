# -*- coding: utf-8 -*-
"""صفحة المهام والمواعيد داخل الأداة: مواعيدي ، المفكرة ، التذكير ، الأرشيف.
البيانات محفوظة على هذا الكمبيوتر في ~/.desktop_widget/tasks.json"""
import json, os, time, winsound
import tkinter as tk
from tkinter import messagebox
from datetime import datetime, date, timedelta

import __main__ as W          # ألوان الأداة وخطوطها ودوالها (تتغير مع المظهر)

STORE = os.path.join(os.path.expanduser("~"), ".desktop_widget", "tasks.json")
COLORS = ["#6c8cf5", "#3fbf5c", "#f2b632", "#2bb5c9", "#e0776d", "#e86fb4", "#c9a7ff", "#a3a0bd"]   # ألوان الأقسام
REMINDS = [(-1, "بدون"), (0, "عند الموعد"), (10, "قبل ١٠ د"), (30, "قبل ٣٠ د"),
           (60, "قبل ساعة"), (1440, "قبل يوم")]
TABS = [("home", "مواعيدي", 0xE8BF), ("notes", "المفكرة", 0xE70B),
        ("remind", "التذكير", 0xEA8F), ("archive", "الأرشيف", 0xE7B8)]
KINDS = [("event", "موعد"), ("task", "مهمة"), ("note", "ملاحظة")]


# ---------------------------------------------------------------- التخزين
class Store:
    def __init__(self):
        self.labels, self.items, self.fired = [], [], []
        self.load()

    def load(self):
        try:
            with open(STORE, encoding="utf-8") as fh:
                d = json.load(fh)
            self.labels = [l for l in d.get("labels", []) if isinstance(l, dict) and l.get("name")]
            self.items = [i for i in d.get("items", []) if isinstance(i, dict) and "title" in i]
            self.fired = list(d.get("fired", []))[-300:]
        except (OSError, ValueError):
            # أول تشغيل: بدون أقسام، يضيفها المستخدم بنفسه
            self.labels, self.items = [], []
            self.save()

    def save(self):
        os.makedirs(os.path.dirname(STORE), exist_ok=True)
        tmp = STORE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"labels": self.labels, "items": self.items, "fired": self.fired[-300:]},
                      fh, ensure_ascii=False, indent=1)
        os.replace(tmp, STORE)

    def label(self, lid):
        return next((l for l in self.labels if l["id"] == lid), None)

    def upsert(self, it):
        if not it.get("id"):
            it["id"] = "i" + str(int(time.time() * 1000))
            it["created"] = time.time()
            self.items.append(it)
        self.save()

    def save_label(self, lab):
        if not lab.get("id"):
            lab["id"] = "s" + str(int(time.time() * 1000))
            self.labels.append(lab)
        self.save()
        return lab["id"]

    def delete_label(self, lid):
        """حذف القسم فقط؛ مواعيده تبقى بدون قسم."""
        self.labels = [l for l in self.labels if l["id"] != lid]
        for it in self.items:
            if it.get("label") == lid:
                it["label"] = None
        self.save()

    def delete(self, it):
        self.items = [i for i in self.items if i.get("id") != it.get("id")]
        self.save()


_DIG = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")


def digits(s):
    """أرقام عربية فقط في نص كتبه المستخدم (بدون تغيير النقاط والرموز)."""
    return str(s).translate(_DIG)


def when_of(it):
    """وقت الموعد كـ datetime (بدون وقت = بداية اليوم) ، أو None."""
    try:
        d = datetime.strptime(it.get("date") or "", "%Y-%m-%d")
    except ValueError:
        return None
    t = it.get("time") or ""
    if t:
        try:
            d = d.replace(hour=int(t[:2]), minute=int(t[3:5]))
        except ValueError:
            pass
    return d


def is_archived(it):
    if it.get("archived"):
        return True
    if it.get("kind") == "task" and it.get("done"):
        return True
    w = when_of(it)
    return it.get("kind") != "note" and w is not None and w.date() < date.today() - timedelta(days=1)


def day_name(d):
    n = (d - date.today()).days
    if n == 0:
        return "اليوم"
    if n == 1:
        return "غداً"
    if n == -1:
        return "أمس"
    return f"{W.DAYS[d.weekday()]} {W.ar(d.day)} {W.G_MONTHS[d.month - 1]}"


def plural(n, one, two, few, many):
    return one if n == 1 else two if n == 2 else f"{W.ar(n)} {few}" if n <= 10 else f"{W.ar(n)} {many}"


def dur(secs):
    m = max(1, round(secs / 60))
    d, h, mm = m // 1440, m % 1440 // 60, m % 60
    if d:
        return plural(d, "يوم", "يومين", "أيام", "يوماً")
    if h:
        return plural(h, "ساعة", "ساعتين", "ساعات", "ساعة")
    return plural(mm, "دقيقة", "دقيقتين", "دقائق", "دقيقة")


def t12(t):
    if not t:
        return ""
    h, m = int(t[:2]), int(t[3:5])
    return f"{W.ar(f'{h % 12 or 12}:{m:02d}')} {'ص' if h < 12 else 'م'}"


# ---------------------------------------------------------------- الصفحة
def bind_tree(w, seq, fn):
    for x in W.walk(w):
        x.bind(seq, fn)


def badge_text(d):
    """النص داخل مربع اليوم في الخط الزمني."""
    n = (d - date.today()).days
    if n == 0:
        return ("اليوم",)
    if n == -1:
        return ("أمس",)
    if n == 1:
        return ("غداً",)
    if n > 1:
        return (W.ar(n), "أيام" if n <= 10 else "يوماً")
    return ("منذ", W.ar(-n))


class TasksView:
    def __init__(self, widget):
        self.w = widget
        self.store = Store()
        self.tab = "home"
        self.filt = None
        self.frame = None
        self.is_open = False
        self.form = None
        self.lform = None          # نموذج القسم (إضافة/تعديل)
        self.pending = None        # نموذج الموعد المؤجل أثناء إضافة قسم منه
        self.hero = None
        self.now_lbl = None

    # أدوات صغيرة
    def px(self, n):
        return max(1, int(n * self.w.s))

    def f(self, size, bold=False):
        return self.w.f(size, "bold" if bold else "normal")

    def text(self, parent, txt, size=10, fg=None, bg=None, bold=False):
        """نص عربي (كلمة لكل عنصر حتى لا تنقلب الأرقام)."""
        import tkinter.font as tkfont
        font = self.f(size, bold)
        gap = max(3, tkfont.Font(root=self.w.root, font=font).measure(" "))
        t = W.RtlText(parent, font, fg or W.TEXT, bg or W.PANEL, gap=gap)
        t.configure(text=txt)
        return t

    def on_click(self, widget, cmd):
        bind_tree(widget, "<Button-1>", lambda e: cmd())
        for x in W.walk(widget):
            x.configure(cursor="hand2")

    def pill(self, parent, txt, cmd, on=False, size=9, fill=None, fg=None, radius=12, padx=10,
             pady=3, icon=None, dot=None, hug=True, bold=True):
        """زر كبسولة (للاختيارات والأزرار)."""
        fill = fill or (W.ACC2 if on else W.CARD2)
        fg = fg or (W.ON_ACC if on else W.TEXT)
        c = self.w.card(parent, fill, None, radius=radius, padx=padx, pady=pady, hug=hug)
        inner = tk.Frame(c.body, bg=fill)
        inner.pack()
        if icon:
            tk.Label(inner, text=chr(icon), bg=fill, fg=fg,
                     font=(W.ICON_FONT, max(8, int(size * 1.25 * self.w.s)))).pack(side="right")
        if txt:
            tk.Label(inner, text=txt, bg=fill, fg=fg, font=self.f(size, bold)).pack(side="right")
        if dot:
            d = self.px(8)
            cv = tk.Canvas(inner, width=d + 2, height=d + 2, bg=fill, highlightthickness=0)
            cv.create_oval(1, 1, d + 1, d + 1, fill=dot, width=0)
            cv.pack(side="right", padx=(0, self.px(5)))
        self.on_click(c, cmd)
        bind_tree(c, "<MouseWheel>", self.wheel)
        return c

    def circle(self, parent, d, fill, icon, fg, cmd, size=14):
        """زر دائري (زر الإضافة)."""
        bg = parent.cget("bg")
        cv = tk.Canvas(parent, width=d, height=d, bg=bg, highlightthickness=0, cursor="hand2")
        cv._img = W.round_image(d, d, d // 2, fill, bg=bg)
        cv.create_image(0, 0, image=cv._img, anchor="nw")
        cv.create_text(d / 2, d / 2, text=chr(icon), fill=fg, font=(W.ICON_FONT, max(10, int(size * self.w.s))))
        cv.bind("<Button-1>", lambda e: cmd())
        return cv

    # فتح وإغلاق
    def show(self, item=None):
        if not self.frame:
            self.build()
        self.w.hide_tip()
        self.w.outer.pack_forget()
        self.frame.pack(fill="both", expand=True)
        self.is_open = True
        self.w.root.lift()
        try:
            __import__("ctypes").windll.user32.SetForegroundWindow(self.w.hwnd())
        except Exception:
            pass
        if item is not None:
            self.open_form(item)
        else:
            self.render()

    def hide(self):
        self.form = None
        if self.frame:
            self.frame.pack_forget()
        self.w.outer.pack(fill="both", expand=True)
        self.is_open = False
        self.w.fit_height()
        self.w.tick_once()
        self.w.send_to_bottom()

    def rebuild(self):
        """بعد تغيير المظهر."""
        was = self.is_open
        if self.frame:
            self.frame.destroy()
            self.frame = None
        if was:
            self.build()
            self.w.outer.pack_forget()
            self.frame.pack(fill="both", expand=True)
            self.render()

    # البناء
    def build(self):
        s = self.w.s
        p = self.px(14)
        fr = tk.Frame(self.w.root, bg=W.BG, highlightthickness=1, highlightbackground=W.LINE)
        self.frame = fr
        head = tk.Frame(fr, bg=W.BG)
        head.pack(fill="x", padx=p, pady=(p, self.px(6)))
        back = self.w.card(head, W.PANEL, radius=14, padx=8, pady=6, hug=True)
        back.pack(side="right", anchor="n")
        tk.Label(back.body, text=chr(0xE72A), bg=W.PANEL, fg=W.TEXT,
                 font=(W.ICON_FONT, max(9, int(13 * s)))).pack()
        self.w.clickable(back, self.back, hover=W.CARD2)
        tb = tk.Frame(head, bg=W.BG)
        tb.pack(side="right", padx=self.px(10))
        self.title_lbl = tk.Label(tb, text="", bg=W.BG, fg=W.TEXT, font=self.f(16, True))
        self.title_lbl.pack(anchor="e")
        self.sub_lbl = self.text(tb, "", 8.5, W.MUTED, W.BG)
        self.sub_lbl.pack(anchor="e")
        for x in (head, tb, self.title_lbl, self.sub_lbl):
            self.w.bind_common(x)
        self.chips = tk.Frame(fr, bg=W.BG)
        self.chips.pack(fill="x", padx=p)

        # شريط الأقسام وزر الإضافة في الأسفل
        bottom = tk.Frame(fr, bg=W.BG)
        bottom.pack(side="bottom", fill="x", padx=p, pady=(self.px(6), p))
        self.fab = self.circle(bottom, self.px(56), W.ACC2, 0xE710, W.ON_ACC, lambda: self.open_form(None), 16)
        self.fab.pack(side="left", padx=(0, self.px(8)))
        tabs = self.w.card(bottom, W.PANEL, radius=26, padx=4, pady=4)
        tabs.pack(side="right", fill="x", expand=True)
        self.tab_btns = {}
        for i, (key, name, ic) in enumerate(TABS):
            col = len(TABS) - 1 - i
            tabs.body.columnconfigure(col, weight=1, uniform="tb")
            c = self.w.card(tabs.body, W.PANEL, None, radius=20, padx=1, pady=3)
            c.grid(row=0, column=col, sticky="nsew", padx=1)
            a = tk.Label(c.body, text=chr(ic), bg=W.PANEL, font=(W.ICON_FONT, max(9, int(13 * s))))
            a.pack()
            b = tk.Label(c.body, text=name, bg=W.PANEL, font=self.f(7.5, True))
            b.pack()
            self.on_click(c, lambda k=key: self.set_tab(k))
            self.tab_btns[key] = (c, a, b)

        # منطقة قابلة للتمرير
        body = tk.Frame(fr, bg=W.BG)
        body.pack(fill="both", expand=True, padx=p)
        self.canvas = tk.Canvas(body, bg=W.BG, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=W.BG)
        self.win_id = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self.win_id, width=e.width))
        for x in (self.canvas, self.inner):
            x.bind("<MouseWheel>", self.wheel)

    def wheel(self, e):
        if self.inner.winfo_reqheight() > self.canvas.winfo_height():
            self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units")

    def clear(self):
        for c in self.inner.winfo_children():
            c.destroy()
        for c in self.chips.winfo_children():
            c.destroy()
        self.chips.configure(height=1)
        self.hero = None
        self.now_lbl = None
        self.canvas.yview_moveto(0)

    def set_tab(self, key):
        self.tab = key
        self.form = self.lform = self.pending = None
        self.render()

    def back(self):
        if self.lform is not None:
            self.lform = None
            if self.pending:
                self.form, self.form_src = self.pending
                self.pending = None
                self.render_form()
            else:
                self.render()
        elif self.form is not None:
            self.form = None
            self.render()
        else:
            self.hide()

    def finish(self):
        """ربط عجلة الفأرة بكل ما في القائمة بعد رسمها."""
        bind_tree(self.inner, "<MouseWheel>", self.wheel)
        W.sync_cards(self.frame)

    # القوائم
    def render(self):
        if not self.frame:
            return
        self.clear()
        self.lform = None
        names = dict((k, n) for k, n, _ in TABS)
        self.title_lbl.configure(text=names[self.tab])
        today = date.today()
        self.sub_lbl.configure(text=f"{W.ar(W.win_date('d MMMM yyyy'))} ، {W.DAYS[today.weekday()]} "
                                    f"{W.ar(today.day)} {W.G_MONTHS[today.month - 1]}")
        if not self.fab.winfo_manager():
            self.fab.pack(side="left", padx=(0, self.px(8)), before=self.fab.master.winfo_children()[1])
        for key, (c, a, b) in self.tab_btns.items():
            on = key == self.tab
            c.recolor(W.CARD2 if on else W.PANEL)
            a.configure(fg=W.ACC if on else W.MUTED)
            b.configure(fg=W.TEXT if on else W.MUTED)
        items = self.store.items
        if self.tab == "home":
            self.render_chips()
            rows = [i for i in items if i.get("kind") != "note" and not is_archived(i)
                    and (self.filt is None or i.get("label") == self.filt)]
            self.render_hero(rows)
            self.section("القادمة", len(rows))
            self.render_list(rows, "لا توجد مواعيد أو مهام. اضغط + لإضافة موعد.", now_line=True)
        elif self.tab == "notes":
            self.render_chips()
            rows = [i for i in items if i.get("kind") == "note" and not i.get("archived")
                    and (self.filt is None or i.get("label") == self.filt)]
            rows.sort(key=lambda i: -(i.get("created") or 0))
            self.section("ملاحظاتي", len(rows))
            if not rows:
                self.empty("المفكرة فارغة. اضغط + لكتابة ملاحظة.")
            self.render_notes(rows)
        elif self.tab == "remind":
            rows = [i for i in items if i.get("kind") != "note" and not is_archived(i)
                    and (i.get("remind", -1) or 0) >= 0 and when_of(i)]
            self.section("التذكيرات", len(rows))
            self.render_list(rows, "لا توجد تذكيرات. اختر وقت التذكير عند إضافة موعد.", show_remind=True)
        else:
            rows = [i for i in items if is_archived(i)]
            self.section("الأرشيف", len(rows))
            self.render_list(rows, "الأرشيف فارغ.", faded=True)
        self.finish()

    def render_chips(self):
        """الأقسام: الكل + أقسامك + زر إضافة قسم، وتلتف لأكثر من سطر."""
        import tkinter.font as tkfont
        font = self.f(8.5, True)
        fm = tkfont.Font(root=self.w.root, font=font)
        avail = self.w.W - self.px(30)
        opts = [(None, "الكل", None)] + [(l["id"], l["name"], l["color"]) for l in self.store.labels]
        row, used = None, avail + 1
        def place(width):
            nonlocal row, used
            if used + width > avail:
                row = tk.Frame(self.chips, bg=W.BG)
                row.pack(fill="x", pady=(0, self.px(4)))
                used = 0
            used += width
            return row
        for lid, name, color in opts:
            on = self.filt == lid
            width = fm.measure(name) + self.px(34) + (self.px(12) if color else 0)
            c = self.pill(place(width), name, lambda v=lid: self.pick_filter(v), on=on, size=8.5,
                          fill=W.ACC2 if on else W.PANEL, radius=16, padx=12, pady=3, dot=color)
            if not on:
                c.border = W.LINE
            c.pack(side="right", padx=(0, self.px(4)))
            if lid:
                bind_tree(c, "<Button-3>", lambda e, v=lid: self.open_label(v))
        width = fm.measure("إضافة قسم") + self.px(50)
        add = self.pill(place(width), "إضافة قسم", lambda: self.open_label(None), size=8.5, fill=W.BG,
                        fg=W.ACC, radius=16, padx=10, pady=3, icon=0xE710)
        add.border = W.ACC
        add.pack(side="right")

    def pick_filter(self, v):
        if v is not None and v == self.filt:
            self.open_label(v)          # الضغط على القسم المختار مرة ثانية = تعديله
            return
        self.filt = v
        self.render()

    # نموذج القسم
    def open_label(self, lid, from_form=False):
        if from_form:
            self.capture()
            self.pending = (self.form, self.form_src)
        lab = self.store.label(lid) if lid else None
        used = {l["color"] for l in self.store.labels}
        color = next((c for c in COLORS if c not in used), COLORS[0])
        self.lform = dict(lab) if lab else {"name": "", "color": color}
        self.lsrc = lab
        self.render_label_form()

    def render_label_form(self):
        lf = self.lform
        self.clear()
        self.lform = lf
        self.form = None
        self.fab.pack_forget()
        self.title_lbl.configure(text="قسم جديد" if self.lsrc is None else "تعديل القسم")
        self.sub_lbl.configure(text="قسم باسم شخص، وتظهر مواعيده وملاحظاته تحته")
        p = self.px(7)
        tk.Label(self.inner, text="اسم القسم", bg=W.BG, fg=W.MUTED, font=self.f(8.5, True)).pack(anchor="e", pady=(p, 0))
        c = self.w.card(self.inner, W.PANEL, radius=14, padx=10, pady=4)
        c.pack(fill="x", pady=(2, 0))
        e = tk.Entry(c.body, font=self.f(10), bg=W.PANEL, fg=W.TEXT, insertbackground=W.TEXT, justify="right",
                     relief="flat", highlightthickness=0, bd=0)
        e.pack(fill="x", ipady=self.px(3))
        e.insert(0, lf.get("name", ""))
        e._card = c
        e.bind("<FocusIn>", lambda ev: c.recolor(border=W.ACC))
        e.bind("<FocusOut>", lambda ev: c.recolor(border=W.LINE))
        e.bind("<Button-1>", lambda ev: self.focus(e))
        e.bind("<Return>", lambda ev: self.save_label())
        self.label_entry = e
        tk.Label(self.inner, text="اللون", bg=W.BG, fg=W.MUTED, font=self.f(8.5, True)).pack(anchor="e", pady=(p, 0))
        g = tk.Frame(self.inner, bg=W.BG)
        g.pack(fill="x", pady=(2, 0))
        d = self.px(30)
        for i, col in enumerate(COLORS):
            cv = tk.Canvas(g, width=d, height=d, bg=W.BG, highlightthickness=0, cursor="hand2")
            if col == lf.get("color"):
                cv.create_oval(1, 1, d - 1, d - 1, outline=W.TEXT, width=max(2, self.px(2)))
            m = self.px(6)
            cv.create_oval(m, m, d - m, d - m, fill=col, width=0)
            cv.pack(side="right", padx=self.px(3))
            cv.bind("<Button-1>", lambda ev, v=col: self.pick_label_color(v))
        acts = tk.Frame(self.inner, bg=W.BG)
        acts.pack(fill="x", pady=(p * 3, p))
        if self.lsrc is not None:
            self.pill(acts, "حذف القسم", self.delete_label, fg=W.RED, size=9, padx=10, radius=14,
                      pady=6).pack(side="left")
        self.pill(acts, "حفظ", self.save_label, on=True, size=10.5, radius=14, pady=6,
                  hug=False).pack(side="right", fill="x", expand=True, padx=(self.px(6) if self.lsrc else 0, 0))
        self.finish()
        self.w.root.after(50, lambda: self.focus(e))

    def pick_label_color(self, col):
        self.lform["name"] = self.label_entry.get().strip()
        self.lform["color"] = col
        self.render_label_form()

    def save_label(self):
        lf = self.lform
        lf["name"] = self.label_entry.get().strip()
        if not lf["name"]:
            self.label_entry._card.recolor(border=W.RED)
            self.focus(self.label_entry)
            return
        if self.lsrc is not None:
            self.lsrc.update(lf)
            lid = self.store.save_label(self.lsrc)
        else:
            lid = self.store.save_label(dict(lf))
        self.lform = None
        if self.pending:
            self.form, self.form_src = self.pending
            self.pending = None
            self.form["label"] = lid
            self.render_form()
        else:
            self.filt = lid
            self.render()
        self.w.tick_once()

    def delete_label(self):
        name = self.lsrc.get("name", "")
        if not messagebox.askyesno("حذف القسم", f"حذف قسم «{name}»؟\nمواعيده وملاحظاته لن تُحذف، وستبقى بدون قسم.",
                                   parent=self.w.root):
            return
        self.store.delete_label(self.lsrc["id"])
        if self.filt == self.lsrc["id"]:
            self.filt = None
        self.lform = self.pending = None
        self.render()
        self.w.tick_once()

    def render_hero(self, rows):
        """بطاقة العدّاد لأقرب موعد قادم."""
        now = datetime.now()
        nxt = None
        for it in rows:
            w = when_of(it)
            if w and it.get("time") and w > now and (nxt is None or w < nxt[0]):
                nxt = (w, it)
        if not nxt:
            return
        w, it = nxt
        lab = self.store.label(it.get("label")) or {}
        hc = self.w.card(self.inner, W.HERO, None, radius=22, padx=12, pady=10)
        hc.pack(fill="x", pady=(self.px(6), self.px(4)))
        b = hc.body
        d = self.px(34)
        ring = tk.Canvas(b, width=d, height=d, bg=W.HERO, highlightthickness=0)
        ring.create_oval(2, 2, d - 2, d - 2, outline=W.MUTED, width=max(1, self.px(2)))
        ring.pack(side="right")
        info = tk.Frame(b, bg=W.HERO)
        info.pack(side="right", fill="x", expand=True, padx=self.px(8))
        top = tk.Frame(info, bg=W.HERO)
        top.pack(anchor="e")
        dd = self.px(7)
        dot = tk.Canvas(top, width=dd + 2, height=dd + 2, bg=W.HERO, highlightthickness=0)
        dot.create_oval(1, 1, dd + 1, dd + 1, fill=lab.get("color") or W.ACC, width=0)
        dot.pack(side="right", padx=(0, self.px(4)))
        self.text(top, f"{day_name(w.date()).split(' ')[0]} ، {t12(it['time'])}", 8, W.MUTED, W.HERO).pack(side="right")
        title = it.get("title") or "بدون عنوان"
        self.text(info, digits(title[:18] + ("…" if len(title) > 18 else "")), 11, W.TEXT, W.HERO, True).pack(anchor="e")
        cd = tk.Frame(b, bg=W.HERO)
        cd.pack(side="left")
        parts = []
        for i in range(3):
            if i:
                tk.Label(cd, text=":", bg=W.HERO, fg=W.MUTED, font=self.f(12, True)).pack(side="left", anchor="n")
            col = tk.Frame(cd, bg=W.HERO)
            col.pack(side="left")
            n = tk.Label(col, text="", bg=W.HERO, fg=W.TEXT, font=self.f(14, True))
            n.pack()
            u = tk.Label(col, text="", bg=W.HERO, fg=W.MUTED, font=self.f(7))
            u.pack()
            parts.append((n, u))
        self.hero = (w, parts)
        self.update_hero(now)
        self.on_click(hc, lambda: self.open_form(it))

    def update_hero(self, now):
        w, parts = self.hero
        left = max(0, int((w - now).total_seconds()))
        if left >= 86400:
            vals = (left // 86400, left % 86400 // 3600, left % 3600 // 60)
            units = ("يوم", "ساعة", "دقيقة")
        else:
            vals = (left // 3600, left % 3600 // 60, left % 60)
            units = ("ساعة", "دقيقة", "ثانية")
        for (n, u), v, un in zip(parts, vals, units):
            n.configure(text=W.ar(f"{v:02d}"))
            u.configure(text=un)

    def tick(self, now):
        """كل ثانية من الأداة: العدّاد وخط «الآن»."""
        if not self.is_open or self.form is not None or self.lform is not None or not self.frame:
            return
        if self.hero:
            if now >= self.hero[0]:
                self.render()
                return
            try:
                self.update_hero(now)
            except tk.TclError:
                self.hero = None
        if self.now_lbl is not None and now.second == 0:
            try:
                self.now_lbl.configure(text="الآن ، " + W.ar(W.fmt12(now)[0]) + " " + W.fmt12(now)[1])
            except tk.TclError:
                self.now_lbl = None

    def section(self, title, n):
        bar = tk.Frame(self.inner, bg=W.BG)
        bar.pack(fill="x", pady=(self.px(8), self.px(2)))
        tk.Label(bar, text=title, bg=W.BG, fg=W.TEXT, font=self.f(14, True)).pack(side="right")
        self.w.badge(bar, W.ar(n), W.CARD2, W.TEXT, 9, bg=W.BG).pack(side="right", padx=self.px(8))

    def empty(self, msg):
        c = self.w.card(self.inner, W.PANEL, radius=20, padx=10, pady=18)
        c.pack(fill="x", pady=self.px(8))
        self.text(c.body, msg, 9, W.MUTED, W.PANEL).pack()

    # الخط الزمني
    def tl_row(self, kind, data=None, pady=(0, 0)):
        """سطر في الخط الزمني: عمود يمين فيه الخط والعلامة ، والمحتوى بجانبه."""
        g = self.px(46)
        row = tk.Frame(self.inner, bg=W.BG)
        row.pack(fill="x")
        gut = tk.Canvas(row, width=g, height=1, bg=W.BG, highlightthickness=0)
        gut.pack(side="right", fill="y")
        content = tk.Frame(row, bg=W.BG)
        content.pack(side="right", fill="x", expand=True, padx=(self.px(8), 0), pady=pady)
        gut.bind("<Configure>", lambda e: self.draw_gutter(gut, kind, data))
        return content

    def draw_gutter(self, c, kind, data):
        w, h = c.winfo_width(), c.winfo_height()
        c.delete("all")
        x = w / 2
        c.create_line(x, 0, x, h, fill=W.LINE, width=max(2, self.px(2)))
        if kind == "day":
            today = data == "today"
            bh = self.px(42)
            fill = W.GOLDBG if today else W.CARD2
            c._img = W.round_image(w - 2, bh, self.px(14), fill, bg=W.BG)
            y0 = self.px(6)
            c.create_image(1, y0, image=c._img, anchor="nw")
            lines = data[1] if isinstance(data, tuple) else ("اليوم",)
            fg = W.GOLD if today else W.TEXT
            if len(lines) == 1:
                c.create_text(x, y0 + bh / 2, text=lines[0], fill=fg, font=self.f(8.5, True))
            else:
                c.create_text(x, y0 + bh * 0.36, text=lines[0], fill=fg, font=self.f(9.5, True))
                c.create_text(x, y0 + bh * 0.72, text=lines[1], fill=W.MUTED, font=self.f(7))
        elif kind == "now":
            d = self.px(13)
            c.create_oval(x - d / 2, h / 2 - d / 2, x + d / 2, h / 2 + d / 2, fill=W.GOLD, width=0)
        elif kind == "item":
            d = self.px(12)
            bw = max(2, self.px(3))
            c.create_oval(x - d / 2, h / 2 - d / 2, x + d / 2, h / 2 + d / 2, outline=data, width=bw, fill=W.BG)

    def day_header(self, d):
        rel = (d - date.today()).days
        data = "today" if rel == 0 else ("day", badge_text(d))
        ct = self.tl_row("day", data, pady=(self.px(10), self.px(4)))
        name = W.DAYS[d.weekday()]
        head = {0: "اليوم", -1: "أمس", 1: "غداً"}.get(rel)
        self.text(ct, f"{head} ، {name}" if head else name, 10.5, W.TEXT, W.BG, True).pack(anchor="e")
        sub = f"{W.ar(W.win_date('d MMMM', d))} ، {W.ar(d.day)} {W.G_MONTHS[d.month - 1]}"
        self.text(ct, sub, 8, W.MUTED, W.BG).pack(anchor="e")

    def now_row(self):
        now = datetime.now()
        ct = self.tl_row("now", pady=(self.px(6), self.px(6)))
        a, ap = W.fmt12(now)
        self.now_lbl = self.text(ct, f"الآن ، {W.ar(a)} {ap}", 9, W.GOLD, W.BG, True)
        self.now_lbl.pack(side="right")
        tk.Frame(ct, bg=W.mix(W.GOLD, W.BG, 0.55), height=max(1, self.px(2))).pack(
            side="right", fill="x", expand=True, padx=(0, self.px(8)))

    def render_list(self, rows, empty_msg, show_remind=False, faded=False, now_line=False):
        dated = sorted([i for i in rows if when_of(i)], key=when_of, reverse=faded)
        undated = [i for i in rows if not when_of(i)]
        if not rows:
            self.empty(empty_msg)
            return
        now = datetime.now()
        today = now.date()
        groups = {}
        for it in dated:
            groups.setdefault(when_of(it).date(), []).append(it)
        if now_line and dated:
            groups.setdefault(today, [])
        for d in sorted(groups, reverse=faded):
            self.day_header(d)
            placed = False
            for it in groups[d]:
                w = when_of(it)
                future = (w > now) if it.get("time") else False
                if now_line and d == today and not placed and future:
                    self.now_row()
                    placed = True
                self.card(it, show_remind=show_remind, faded=faded)
            if now_line and d == today and not placed:
                self.now_row()
        if undated:
            ct = self.tl_row("day", ("day", ("—",)), pady=(self.px(10), self.px(4)))
            self.text(ct, "بدون تاريخ", 10.5, W.TEXT, W.BG, True).pack(anchor="e")
            self.text(ct, "مهام مفتوحة", 8, W.MUTED, W.BG).pack(anchor="e")
            for it in undated:
                self.card(it, faded=faded)

    def card(self, it, faded=False, show_remind=False):
        lab = self.store.label(it.get("label"))
        color = (lab or {}).get("color") or W.ACC
        ct = self.tl_row("item", color, pady=(self.px(4), self.px(4)))
        c = self.w.card(ct, W.PANEL, radius=20, padx=12, pady=7)
        c.pack(fill="x")
        b = c.body
        done = it.get("kind") == "task" and it.get("done")
        w = when_of(it)
        now = datetime.now()
        r1 = tk.Frame(b, bg=W.PANEL)
        r1.pack(fill="x")
        if it.get("time"):
            tm = t12(it["time"])
        elif it.get("kind") == "task":
            tm = "مهمة"
        else:
            tm = "طوال اليوم"
        if faded and w:
            tm = f"{day_name(w.date())} ، {tm}"
        self.text(r1, tm, 8.5, W.MUTED, W.PANEL, True).pack(side="right")
        pill_txt, soon = None, False
        if show_remind:
            pill_txt = "تذكير " + dict(REMINDS).get(it.get("remind"), "")
        elif w and it.get("time") and not faded:
            secs = (w - now).total_seconds()
            if secs > 0:
                pill_txt, soon = f"بعد {self.left_text(secs)}", secs < 86400
            else:
                pill_txt = f"مضى موعده منذ {dur(-secs)}"
        elif done:
            pill_txt = "تمّت"
        if pill_txt:
            pc = self.w.card(r1, W.GOLDBG if soon else W.CARD2, None, radius=12, padx=8, pady=0, hug=True)
            pc.pack(side="left")
            self.text(pc.body, pill_txt, 7.5, W.GOLD if soon else W.MUTED, pc.fill, True).pack()
        r2 = tk.Frame(b, bg=W.PANEL)
        r2.pack(fill="x")
        title = it.get("title") or "بدون عنوان"
        if len(title) > 26:
            title = title[:25] + "…"
        self.text(r2, digits(title), 11, W.MUTED if (faded or done) else W.TEXT, W.PANEL, True).pack(side="right")
        meta = []
        if lab:
            meta.append(lab["name"])
        note = (it.get("notes") or "").strip().splitlines()
        if note and note[0].strip():
            meta.append(note[0][:30] + ("…" if len(note[0]) > 30 else ""))
        if meta:
            self.text(b, digits(" ، ".join(meta)), 8, W.MUTED, W.PANEL).pack(anchor="e")
        self.on_click(c, lambda: self.open_form(it))
        if it.get("kind") == "task":
            ck = tk.Label(r2, text=chr(0xE73A if done else 0xE739), bg=W.PANEL,
                          fg=W.GREEN if done else W.MUTED, cursor="hand2",
                          font=(W.ICON_FONT, max(10, int(15 * self.w.s))))
            ck.pack(side="left")
            ck.bind("<Button-1>", lambda e: self.toggle_done(it))

    @staticmethod
    def left_text(secs):
        m = max(1, round(secs / 60))
        h, mm = divmod(m, 60)
        if h >= 24:
            return dur(secs)
        if h and mm:
            return f"{W.ar(h)} ساعة و{W.ar(mm)} دقيقة"
        return dur(secs)

    def render_notes(self, rows):
        g = tk.Frame(self.inner, bg=W.BG)
        g.pack(fill="x", pady=(self.px(4), 0))
        for c in range(2):
            g.columnconfigure(c, weight=1, uniform="nt")
        wrap = max(60, (self.w.W - self.px(28)) // 2 - self.px(30))
        for i, it in enumerate(rows):
            c = self.w.card(g, W.PANEL, radius=20, padx=10, pady=9)
            c.grid(row=i // 2, column=1 - i % 2, sticky="nsew", padx=self.px(3), pady=self.px(3))
            b = c.body
            title = it.get("title") or "ملاحظة"
            self.text(b, digits(title[:16] + ("…" if len(title) > 16 else "")), 10, W.TEXT, W.PANEL, True).pack(anchor="e")
            body = [l for l in (it.get("notes") or "").strip().splitlines() if l.strip()]
            if body and body[0].strip() == (it.get("title") or "").strip():
                body = body[1:]
            txt = " ".join(body)
            txt = txt[:70] + ("…" if len(txt) > 70 else "")
            tk.Label(b, text=digits(txt) or " ", bg=W.PANEL, fg=W.MUTED, font=self.f(8.5), justify="right",
                     anchor="e", wraplength=wrap).pack(fill="x")
            meta = []
            lab = self.store.label(it.get("label"))
            if lab:
                meta.append(lab["name"])
            if it.get("created"):
                meta.append(day_name(datetime.fromtimestamp(it["created"]).date()))
            if meta:
                ft = tk.Frame(b, bg=W.PANEL)
                ft.pack(anchor="e", pady=(self.px(4), 0))
                self.text(ft, " ، ".join(meta), 7.5, W.MUTED, W.PANEL).pack(side="right")
                if lab:
                    dd = self.px(7)
                    cv = tk.Canvas(ft, width=dd + 2, height=dd + 2, bg=W.PANEL, highlightthickness=0)
                    cv.create_oval(1, 1, dd + 1, dd + 1, fill=lab["color"], width=0)
                    cv.pack(side="right", padx=(0, self.px(4)))
            self.on_click(c, lambda it=it: self.open_form(it))

    def toggle_done(self, it):
        it["done"] = not it.get("done")
        self.store.save()
        self.render()

    # نموذج الإضافة والتعديل
    def open_form(self, it):
        if not self.frame or not self.is_open:
            self.show()
        new = it is None
        if new:
            kind = "note" if self.tab == "notes" else "event"
            it = {"kind": kind, "title": "", "date": date.today().isoformat() if kind != "note" else "",
                  "time": "", "label": self.filt, "remind": -1, "notes": "", "done": False, "archived": False}
        self.form = dict(it)
        self.form_src = None if new else it
        self.render_form()

    def render_form(self):
        self.clear()
        fm, s = self.form, self.w.s
        self.fab.pack_forget()
        self.title_lbl.configure(text="إضافة" if self.form_src is None else "تعديل")
        self.sub_lbl.configure(text=dict(KINDS).get(fm["kind"], ""))
        p = self.px(7)

        def row(label):
            r = tk.Frame(self.inner, bg=W.BG)
            r.pack(fill="x", pady=(p, 0))
            tk.Label(r, text=label, bg=W.BG, fg=W.MUTED, font=self.f(8.5, True)).pack(anchor="e")
            return r

        def choices(parent, opts, cur, pick, dots=None):
            g = tk.Frame(parent, bg=W.BG)
            g.pack(fill="x", pady=(2, 0))
            per = 3 if len(opts) > 4 else len(opts)
            for i, (val, name) in enumerate(opts):
                col = per - 1 - i % per
                g.columnconfigure(col, weight=1, uniform="o")
                b = self.pill(g, name, lambda v=val: pick(v), on=val == cur, size=8.5, padx=4, pady=4,
                              hug=False, dot=(dots or {}).get(val))
                b.grid(row=i // per, column=col, sticky="ew", padx=2, pady=2)

        def setf(k, v):
            self.capture()
            fm[k] = v
            self.render_form()

        def field(parent, widget_cls, **kw):
            c = self.w.card(parent, W.PANEL, radius=14, padx=10, pady=4)
            c.pack(fill="x", pady=(2, 0))
            e = widget_cls(c.body, font=self.f(10), bg=W.PANEL, fg=W.TEXT, insertbackground=W.TEXT,
                           relief="flat", highlightthickness=0, bd=0, **kw)
            e.pack(fill="x", ipady=self.px(3))
            e.bind("<FocusIn>", lambda ev: c.recolor(border=W.ACC))
            e.bind("<FocusOut>", lambda ev: c.recolor(border=W.LINE))
            e._card = c
            return e

        def set_kind(v):
            self.capture()
            fm["kind"] = v
            if v != "note" and not fm.get("date") and v == "event":
                fm["date"] = date.today().isoformat()
            self.render_form()
        choices(self.inner, KINDS, fm["kind"], set_kind)
        # العنوان
        r = row("العنوان")
        self.title_entry = field(r, tk.Entry, justify="right")
        self.title_entry.insert(0, fm.get("title", ""))
        self.title_entry.bind("<Button-1>", lambda e: self.focus(self.title_entry))
        self.title_entry.bind("<Return>", lambda e: self.save_form())

        if fm["kind"] != "note":
            # التاريخ
            r = row("التاريخ")
            line = tk.Frame(r, bg=W.BG)
            line.pack(fill="x", pady=(2, 0))
            d = when_of(fm)
            self.pill(line, "", lambda: self.shift_day(-1), icon=0xE76C, size=9, padx=7, radius=10).pack(side="right")
            dtxt = f"{day_name(d.date())} ، {W.ar(W.win_date('d MMMM', d.date()))}" if d else "بدون تاريخ"
            self.text(line, dtxt, 9.5, W.TEXT, W.BG, True).pack(side="right", padx=self.px(8))
            self.pill(line, "", lambda: self.shift_day(1), icon=0xE76B, size=9, padx=7, radius=10).pack(side="right")
            if fm["kind"] == "task":
                self.pill(line, "بدون", lambda: setf("date", "" if fm.get("date") else date.today().isoformat()),
                          on=not fm.get("date"), size=8, padx=8, radius=10).pack(side="left")
            self.pill(line, "اليوم", lambda: setf("date", date.today().isoformat()), size=8, padx=8,
                      radius=10).pack(side="left", padx=2)
            # الوقت
            if fm.get("date"):
                r = row("الوقت")
                line = tk.Frame(r, bg=W.BG)
                line.pack(fill="x", pady=(2, 0))
                if fm.get("time"):
                    self.pill(line, "", lambda: self.shift_time(-60), icon=0xE76C, size=9, padx=6, radius=10).pack(side="right")
                    self.pill(line, "", lambda: self.shift_time(-5), icon=0xE76C, size=7, padx=5, radius=10).pack(side="right", padx=(2, 0))
                    self.text(line, t12(fm["time"]), 11, W.ACC, W.BG, True).pack(side="right", padx=self.px(8))
                    self.pill(line, "", lambda: self.shift_time(5), icon=0xE76B, size=7, padx=5, radius=10).pack(side="right", padx=(0, 2))
                    self.pill(line, "", lambda: self.shift_time(60), icon=0xE76B, size=9, padx=6, radius=10).pack(side="right")
                    self.pill(line, "بدون وقت", lambda: setf("time", ""), size=8, padx=8, radius=10).pack(side="left")
                else:
                    self.pill(line, "إضافة وقت", lambda: setf("time", self.default_time()), size=8.5,
                              padx=10, radius=10).pack(side="right")
                    tk.Label(line, text="طوال اليوم", bg=W.BG, fg=W.MUTED, font=self.f(8.5)).pack(side="left")
            # التذكير
            if fm.get("date"):
                r = row("التذكير")
                choices(r, REMINDS, fm.get("remind", -1), lambda v: setf("remind", v))
        # القسم
        r = row("القسم")
        opts = [(None, "بدون")] + [(l["id"], l["name"]) for l in self.store.labels] + [("__new", "+ قسم جديد")]
        choices(r, opts, fm.get("label"),
                lambda v: self.open_label(None, from_form=True) if v == "__new" else setf("label", v),
                dots={l["id"]: l["color"] for l in self.store.labels})
        # الملاحظات
        r = row("ملاحظات" if fm["kind"] != "note" else "النص")
        self.notes_box = field(r, tk.Text, height=5 if fm["kind"] == "note" else 2, wrap="word")
        self.notes_box.tag_configure("r", justify="right")
        self.notes_box.insert("1.0", fm.get("notes", ""), "r")
        self.notes_box.bind("<Button-1>", lambda e: self.focus(self.notes_box))
        self.notes_box.bind("<KeyRelease>", lambda e: self.notes_box.tag_add("r", "1.0", "end"))

        # الأزرار
        acts = tk.Frame(self.inner, bg=W.BG)
        acts.pack(fill="x", pady=(p * 2, p))
        src = self.form_src
        if src is not None:
            self.pill(acts, "حذف", lambda: self.act("delete"), fg=W.RED, size=9, padx=10, radius=14,
                      pady=6).pack(side="left")
            self.pill(acts, "استرجاع" if is_archived(src) else "أرشفة", lambda: self.act("archive"),
                      size=9, padx=10, radius=14, pady=6).pack(side="left", padx=(self.px(4), 0))
            if src.get("kind") == "task":
                self.pill(acts, "تمّت" if not src.get("done") else "لم تتم", lambda: self.act("done"),
                          fg=W.GREEN, size=9, padx=10, radius=14, pady=6).pack(side="left", padx=(self.px(4), 0))
        self.pill(acts, "حفظ", self.save_form, on=True, size=10.5, radius=14, pady=6,
                  hug=False).pack(side="right", fill="x", expand=True, padx=(self.px(6) if src else 0, 0))
        self.finish()
        if self.form_src is None:
            self.w.root.after(50, lambda: self.focus(self.title_entry))

    def focus(self, widget):
        if not widget.winfo_exists():
            return
        try:
            __import__("ctypes").windll.user32.SetForegroundWindow(self.w.hwnd())
        except Exception:
            pass
        widget.focus_force()

    def default_time(self):
        n = datetime.now() + timedelta(hours=1)
        return f"{n.hour:02d}:00"

    def capture(self):
        if self.form is None:
            return
        try:
            self.form["title"] = self.title_entry.get().strip()
            self.form["notes"] = self.notes_box.get("1.0", "end").strip()
        except tk.TclError:
            pass

    def shift_day(self, n):
        self.capture()
        d = when_of(self.form)
        base = d.date() if d else date.today()
        self.form["date"] = (base + timedelta(days=n)).isoformat()
        self.render_form()

    def shift_time(self, mins):
        self.capture()
        t = self.form.get("time") or "09:00"
        m = (int(t[:2]) * 60 + int(t[3:5]) + mins) % 1440
        m -= m % 5
        self.form["time"] = f"{m // 60:02d}:{m % 60:02d}"
        self.render_form()

    def save_form(self):
        self.capture()
        fm = self.form
        if not fm.get("title"):
            if fm["kind"] == "note" and fm.get("notes"):
                fm["title"] = fm["notes"].splitlines()[0][:40]
            else:
                self.title_entry._card.recolor(border=W.RED)
                self.focus(self.title_entry)
                return
        if fm["kind"] == "note":
            fm["date"] = fm["time"] = ""
            fm["remind"] = -1
        if not fm.get("date"):
            fm["time"] = ""
        if self.form_src is not None:
            if (self.form_src.get("date"), self.form_src.get("time"), self.form_src.get("remind")) != \
                    (fm.get("date"), fm.get("time"), fm.get("remind")):
                self.store.fired = [k for k in self.store.fired if not k.startswith(fm["id"] + "|")]
            self.form_src.clear()
            self.form_src.update(fm)
            self.store.save()
        else:
            self.store.upsert(fm)
        self.form = None
        self.tab = "notes" if fm["kind"] == "note" else ("home" if self.tab in ("notes", "archive") else self.tab)
        self.render()
        self.w.tick_once()

    def act(self, what):
        src = self.form_src
        if what == "delete":
            if not messagebox.askyesno("حذف", f"حذف «{src.get('title', '')}» نهائياً؟", parent=self.w.root):
                return
            self.store.delete(src)
        elif what == "done":
            src["done"] = not src.get("done")
            self.store.save()
        elif what == "archive":
            if is_archived(src):
                src["archived"] = False
                src["done"] = False
                if when_of(src) and when_of(src).date() < date.today():
                    src["date"] = date.today().isoformat()
            else:
                src["archived"] = True
            self.store.save()
        self.form = None
        self.render()
        self.w.tick_once()

    # التذكيرات (تُستدعى كل ثانية من الأداة)
    def due_reminders(self, now):
        out = []
        for it in self.store.items:
            r = it.get("remind", -1)
            if r is None or r < 0 or it.get("done") or it.get("archived"):
                continue
            w = when_of(it)
            if not w:
                continue
            if not it.get("time"):
                w = w.replace(hour=8)          # موعد بدون وقت: تذكير الساعة ٨ صباحاً
            due = w - timedelta(minutes=r)
            key = f"{it['id']}|{it.get('date')}|{it.get('time')}|{r}"
            if due <= now < due + timedelta(hours=1) and key not in self.store.fired:
                self.store.fired.append(key)
                out.append((it, w))
        if out:
            self.store.save()
        return out

    def _future(self, now):
        for it in self.store.items:
            if it.get("kind") == "note" or is_archived(it):
                continue
            w = when_of(it)
            if not w:
                continue
            if (it.get("time") and w < now) or (not it.get("time") and w.date() < now.date()):
                continue
            yield w, it

    def upcoming_count(self, now):
        return sum(1 for _ in self._future(now))

    def upcoming(self, now, n):
        rows = []
        for w, it in self._future(now):
            lab = self.store.label(it.get("label")) or {}
            rows.append((w, bool(it.get("time")), dict(it, label=lab.get("name", ""),
                                                        color=lab.get("color", ""), _src=it)))
        rows.sort(key=lambda x: x[0])
        return rows[:n]
