# -*- coding: utf-8 -*-
"""Калькулятор кожаных изделий с интерфейсом (tkinter) и складом"""

import json
import os
import re
import uuid
import datetime
import tkinter as tk
from tkinter import ttk, messagebox, colorchooser

FILE = "izdeliya.json"
SETTINGS_FILE = "settings.json"
STOCK_FILE = "sklad.json"
CUR = "BYN"

THEMES = {
    "Windows (авто)": "vista",
    "Windows классика": "winnative",
    "Светлая": "alt",
    "Тёмная": "dark",
}
DEFAULT_THEME = "Windows (авто)"

DARK = {
    
    "bg": "#2b2b2b", "fg": "#e6e6e6", "field": "#3c3f41",
    "btn": "#4a4a4a", "accent": "#7a4a24",
}
DEFAULT_ACCENT = "#7a4a24"
PRESETS = {
    "Коричневый": "#7a4a24",
    "Синий": "#1f6feb",
    "Зелёный": "#2e8b57",
    "Красный": "#c0392b",
    "Фиолетовый": "#7e57c2",
    "Серый": "#607d8b",
}


def contrast(hex_color):
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#000000" if 0.299 * r + 0.587 * g + 0.114 * b > 150 else "#ffffff"
CATEGORIES = ["Кожа", "Фурнитура", "Нитки и расходники", "Другое"]
UNITS = ["дм²", "м²", "шт", "м", "г", "кг", "мл", "л"]


def num(s, default=0.0):
    try:
        return float(str(s).strip().replace(",", ".") or default)
    except ValueError:
        return default


def fmt(x):
    s = f"{x:.2f}".rstrip("0").rstrip(".")
    return s or "0"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Калькулятор кожаных изделий")
        self.geometry("1000x700")
        self.fittings = []
        self.history = self.load()
        self.settings = self.load_settings()
        self.stock = self.load_stock()
        self.vars = {}
        self.last = None
        self.editing = None
        self.deduct = tk.BooleanVar(value=True)
        self.build()
        self.apply_theme()
        self.refresh_history()
        self.refresh_stock()
        self.recalc()

    # ---------- интерфейс ----------
    def build(self):
        self.nb = nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=6, pady=6)
        self.tab_calc = ttk.Frame(nb)
        self.tab_hist = ttk.Frame(nb)
        self.tab_stock = ttk.Frame(nb)
        self.tab_set = ttk.Frame(nb)
        nb.add(self.tab_calc, text="Расчёт")
        nb.add(self.tab_hist, text="История")
        nb.add(self.tab_stock, text="Склад")
        nb.add(self.tab_set, text="Настройки")
        self.build_calc()
        self.build_hist()
        self.build_stock()
        self.build_settings()

    def field(self, parent, label, key, default, row):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=2)
        v = tk.StringVar(value=default)
        v.trace_add("write", lambda *a: self.recalc())
        ttk.Entry(parent, textvariable=v, width=16).grid(row=row, column=1, pady=2, padx=6)
        self.vars[key] = v

    def build_calc(self):
        left = ttk.Frame(self.tab_calc)
        left.pack(side="left", fill="y", padx=10, pady=10)
        right = ttk.Frame(self.tab_calc)
        right.pack(side="left", fill="both", expand=True, padx=10, pady=10)

        g = ttk.LabelFrame(left, text="Изделие и кожа")
        g.pack(fill="x", pady=4)
        self.field(g, "Название", "name", "Кошелёк", 0)
        self.field(g, "Количество, шт", "qty", "1", 1)
        self.field(g, "Площадь деталей, дм²", "area", "12", 2)
        self.field(g, "Отходы, %", "waste", "20", 3)
        self.field(g, "Цена кожи за дм²", "pdm", "1.5", 4)
        self.field(g, "или цена за м²", "pm2", "0", 5)

        ttk.Label(g, text="Кожа со склада").grid(row=6, column=0, sticky="w", pady=2)
        v = tk.StringVar()
        v.trace_add("write", lambda *a: self.recalc())
        cb = ttk.Combobox(g, textvariable=v, state="readonly", width=14)
        cb.grid(row=6, column=1, pady=2, padx=6)
        cb.bind("<<ComboboxSelected>>", self.on_leather_select)
        self.vars["stock_leather"] = v
        self.leather_cb = cb
        ttk.Checkbutton(g, text="Списывать со склада при сохранении",
                        variable=self.deduct).grid(row=7, column=0, columnspan=2,
                                                   sticky="w", pady=2)

        g2 = ttk.LabelFrame(left, text="Работа и прочее")
        g2.pack(fill="x", pady=4)
        self.field(g2, "Нитки/клей/краска", "thread", "1", 0)
        self.field(g2, "Часов на изделие", "hours", "2", 1)
        self.field(g2, "Ставка за час", "rate", "8", 2)
        self.field(g2, "Накладные (упаковка и т.д.)", "over", "0", 3)
        self.field(g2, "Наценка, %", "margin", "30", 4)

        g3 = ttk.LabelFrame(right, text="Фурнитура (на 1 изделие)")
        g3.pack(fill="x")
        row = ttk.Frame(g3)
        row.pack(fill="x", pady=4)
        self.fname = tk.StringVar()
        self.fcost = tk.StringVar()
        self.fname_cb = ttk.Combobox(row, textvariable=self.fname, width=20)
        self.fname_cb.pack(side="left", padx=3)
        self.fname_cb.bind("<<ComboboxSelected>>", self.on_fit_select)
        ttk.Entry(row, textvariable=self.fcost, width=8).pack(side="left", padx=3)
        ttk.Button(row, text="Добавить", command=self.add_fit).pack(side="left", padx=3)
        ttk.Button(row, text="Удалить", command=self.del_fit).pack(side="left")
        self.tree = ttk.Treeview(g3, columns=("n", "c"), show="headings", height=5)
        self.tree.heading("n", text="Название")
        self.tree.heading("c", text="Стоимость")
        self.tree.pack(fill="x", padx=3, pady=3)

        g4 = ttk.LabelFrame(right, text="Результат")
        g4.pack(fill="both", expand=True, pady=8)
        self.out = tk.Text(g4, height=12, font=("Consolas", 11), state="disabled")
        self.out.pack(fill="both", expand=True, padx=4, pady=4)

        bar = ttk.Frame(right)
        bar.pack(fill="x")
        ttk.Button(bar, text="Сохранить в историю", command=self.save_current).pack(side="left")
        ttk.Button(bar, text="Сбросить фурнитуру", command=self.reset).pack(side="left", padx=6)

    def build_hist(self):
        cols = ("name", "qty", "cost", "price", "profit", "total")
        names = ("Изделие", "Шт", "Себест.", "Цена", "Прибыль/шт", "Итого")
        self.htree = ttk.Treeview(self.tab_hist, columns=cols, show="headings")
        for c, n in zip(cols, names):
            self.htree.heading(c, text=n)
            self.htree.column(c, width=120, anchor="center")
        self.htree.pack(fill="both", expand=True, padx=10, pady=10)
        self.htree.bind("<Double-1>", self.edit_hist)
        bar = ttk.Frame(self.tab_hist)
        bar.pack(pady=(0, 10))
        ttk.Button(bar, text="Редактировать", command=self.edit_hist).pack(side="left", padx=4)
        ttk.Button(bar, text="Удалить выбранное", command=self.del_hist).pack(side="left", padx=4)

    def build_stock(self):
        top = ttk.LabelFrame(self.tab_stock, text="Поступление / списание")
        top.pack(fill="x", padx=10, pady=8)
        self.s_date = tk.StringVar(value=self.today())
        self.s_cat = tk.StringVar(value=CATEGORIES[0])
        self.s_name = tk.StringVar()
        self.s_qty = tk.StringVar()
        self.s_unit = tk.StringVar(value="дм²")
        self.s_sum = tk.StringVar()
        self.s_note = tk.StringVar()

        def lab(t, r, c):
            ttk.Label(top, text=t).grid(row=r, column=c, sticky="w", padx=4, pady=3)

        lab("Дата", 0, 0)
        ttk.Entry(top, textvariable=self.s_date, width=12).grid(row=0, column=1, padx=4)
        lab("Категория", 0, 2)
        ttk.Combobox(top, textvariable=self.s_cat, values=CATEGORIES,
                     state="readonly", width=18).grid(row=0, column=3, padx=4)
        lab("Название", 0, 4)
        self.s_name_cb = ttk.Combobox(top, textvariable=self.s_name, width=22)
        self.s_name_cb.grid(row=0, column=5, padx=4)
        self.s_name_cb.bind("<<ComboboxSelected>>", self.on_stock_name)

        lab("Количество", 1, 0)
        ttk.Entry(top, textvariable=self.s_qty, width=12).grid(row=1, column=1, padx=4)
        lab("Ед. изм.", 1, 2)
        ttk.Combobox(top, textvariable=self.s_unit, values=UNITS,
                     width=18).grid(row=1, column=3, padx=4)
        lab("Сумма за партию", 1, 4)
        ttk.Entry(top, textvariable=self.s_sum, width=24).grid(row=1, column=5, padx=4)
        lab("Примечание", 2, 0)
        ttk.Entry(top, textvariable=self.s_note, width=50).grid(
            row=2, column=1, columnspan=4, sticky="we", padx=4, pady=3)
        bf = ttk.Frame(top)
        bf.grid(row=3, column=0, columnspan=6, sticky="w", pady=4, padx=4)
        ttk.Button(bf, text="Принять на склад", command=self.stock_receive).pack(side="left")
        ttk.Button(bf, text="Списать вручную", command=self.stock_writeoff).pack(side="left", padx=6)

        bal = ttk.LabelFrame(self.tab_stock, text="Остатки")
        bal.pack(fill="both", expand=True, padx=10, pady=4)
        cols = ("n", "c", "i", "o", "b", "u", "p")
        heads = ("Материал", "Категория", "Приход", "Расход", "Остаток", "Ед.", "Ср. цена за ед.")
        self.btree = ttk.Treeview(bal, columns=cols, show="headings", height=8)
        for c, h in zip(cols, heads):
            self.btree.heading(c, text=h)
            self.btree.column(c, width=110, anchor="center")
        self.btree.column("n", width=200, anchor="w")
        self.btree.tag_configure("neg", foreground="#d33")
        self.btree.pack(fill="both", expand=True, padx=3, pady=3)

        jr = ttk.LabelFrame(self.tab_stock, text="Журнал движений")
        jr.pack(fill="both", expand=True, padx=10, pady=4)
        jcols = ("d", "t", "n", "q", "u", "s", "m")
        jheads = ("Дата", "Тип", "Материал", "Кол-во", "Ед.", "Сумма", "Примечание")
        self.jtree = ttk.Treeview(jr, columns=jcols, show="headings", height=6)
        for c, h in zip(jcols, jheads):
            self.jtree.heading(c, text=h)
            self.jtree.column(c, width=90, anchor="center")
        self.jtree.column("n", width=180, anchor="w")
        self.jtree.column("m", width=220, anchor="w")
        self.jtree.pack(fill="both", expand=True, padx=3, pady=3)
        ttk.Button(jr, text="Удалить выбранное движение",
                   command=self.del_move).pack(pady=4)

        def build_settings(self):
        g = ttk.LabelFrame(self.tab_set, text="Оформление")
        g.pack(fill="x", padx=12, pady=12)

        ttk.Label(g, text="Тема:").grid(row=0, column=0, padx=8, pady=8, sticky="w")
        self.theme_var = tk.StringVar(value=self.settings["theme"])
        cb = ttk.Combobox(g, textvariable=self.theme_var, values=list(THEMES),
                          state="readonly", width=24)
        cb.grid(row=0, column=1, padx=8, pady=8, sticky="w")
        cb.bind("<<ComboboxSelected>>", self.on_theme)

        ttk.Label(g, text="Цвет оформления:").grid(row=1, column=0, padx=8, pady=8, sticky="w")
        cf = ttk.Frame(g)
        cf.grid(row=1, column=1, padx=8, pady=8, sticky="w")
        self.swatch = tk.Label(cf, width=4, bg=self.settings["accent"], relief="solid", bd=1)
        self.swatch.pack(side="left", padx=(0, 8))
        ttk.Button(cf, text="Выбрать цвет...", command=self.pick_color).pack(side="left")

        pf = ttk.Frame(g)
        pf.grid(row=2, column=1, padx=8, pady=4, sticky="w")
        for name, col in PRESETS.items():
            ttk.Button(pf, text=name, width=11,
                       command=lambda c=col: self.set_accent(c)).pack(side="left", padx=2)

        ttk.Label(g, text="Прозрачность окна:").grid(row=3, column=0, padx=8, pady=8, sticky="w")
        af = ttk.Frame(g)
        af.grid(row=3, column=1, padx=8, pady=8, sticky="w")
        self.alpha_var = tk.DoubleVar(value=self.settings["alpha"])
        sc = ttk.Scale(af, from_=40, to=100, orient="horizontal", length=240,
                       variable=self.alpha_var, command=self.on_alpha)
        sc.pack(side="left")
        sc.bind("<ButtonRelease-1>", self.save_alpha)
        self.alpha_lbl = ttk.Label(af, text=f"{self.settings['alpha']}%", width=6)
        self.alpha_lbl.pack(side="left", padx=8)

        ttk.Button(g, text="Сбросить цвет и прозрачность",
                   command=self.reset_look).grid(row=4, column=1, padx=8, pady=8, sticky="w")
        ttk.Label(g, text="Выбор применяется сразу и запоминается.\n"
                          "В темах «Windows (авто)» и «Windows классика» цвет меняет "
                          "выделение в таблицах.\nЦвет вкладок и кнопок полностью "
                          "меняется в темах «Светлая» и «Тёмная».").grid(
            row=5, column=0, columnspan=2, padx=8, pady=(0, 8), sticky="w")

       # ---------- темы ----------
    def load_settings(self):
        s = {"theme": DEFAULT_THEME, "accent": DEFAULT_ACCENT, "alpha": 100}
        if os.path.exists(SETTINGS_FILE):
            try:
                with open(SETTINGS_FILE, encoding="utf-8") as f:
                    s.update(json.load(f))
            except (OSError, ValueError):
                pass
        if s["theme"] not in THEMES:
            s["theme"] = DEFAULT_THEME
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(s["accent"])):
            s["accent"] = DEFAULT_ACCENT
        try:
            s["alpha"] = max(40, min(100, int(s["alpha"])))
        except (TypeError, ValueError):
            s["alpha"] = 100
        return s

    def save_settings(self):
        try:
            with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                json.dump(self.settings, f, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def on_theme(self, event=None):
        self.settings["theme"] = self.theme_var.get()
        self.save_settings()
        self.apply_theme()

    def set_accent(self, color):
        self.settings["accent"] = color
        self.save_settings()
        self.apply_theme()

    def pick_color(self):
        res = colorchooser.askcolor(color=self.settings["accent"],
                                    title="Цвет оформления", parent=self)
        if res and res[1]:
            self.set_accent(res[1])

    def on_alpha(self, value):
        a = int(float(value))
        self.settings["alpha"] = a
        self.alpha_lbl.config(text=f"{a}%")
        try:
            self.attributes("-alpha", a / 100)
        except tk.TclError:
            pass

    def save_alpha(self, event=None):
        self.save_settings()

    def reset_look(self):
        self.settings["accent"] = DEFAULT_ACCENT
        self.settings["alpha"] = 100
        self.alpha_var.set(100)
        self.alpha_lbl.config(text="100%")
        self.save_settings()
        self.apply_theme()

    def apply_theme(self):
        style = ttk.Style(self)
        key = THEMES[self.settings["theme"]]
        available = style.theme_names()
        acc = self.settings["accent"]
        on_acc = contrast(acc)
        if key == "dark":
            style.theme_use("clam")
            d = dict(DARK, accent=acc)
            style.configure(".", background=d["bg"], foreground=d["fg"],
                            fieldbackground=d["field"])
            for w in ("TFrame", "TLabel", "TLabelframe"):
                style.configure(w, background=d["bg"], foreground=d["fg"])
            style.configure("TLabelframe.Label", background=d["bg"], foreground=d["fg"])
            style.configure("TCheckbutton", background=d["bg"], foreground=d["fg"])
            style.map("TCheckbutton", background=[("active", d["bg"])])
            style.configure("TNotebook", background=d["bg"])
            style.configure("TNotebook.Tab", background=d["btn"], foreground=d["fg"])
            style.map("TNotebook.Tab", background=[("selected", acc)],
                      foreground=[("selected", on_acc)])
            style.configure("TEntry", fieldbackground=d["field"], foreground=d["fg"],
                            insertcolor=d["fg"])
            style.configure("TCombobox", fieldbackground=d["field"], foreground=d["fg"],
                            background=d["btn"], arrowcolor=d["fg"])
            style.map("TCombobox", fieldbackground=[("readonly", d["field"])],
                      foreground=[("readonly", d["fg"])])
            style.configure("TButton", background=d["btn"], foreground=d["fg"])
            style.map("TButton", background=[("active", acc)],
                      foreground=[("active", on_acc)])
            style.configure("Treeview", background=d["field"], fieldbackground=d["field"],
                            foreground=d["fg"])
            style.map("Treeview", background=[("selected", acc)],
                      foreground=[("selected", on_acc)])
            style.configure("Treeview.Heading", background=d["btn"], foreground=d["fg"])
            self.configure(bg=d["bg"])
            self.option_add("*TCombobox*Listbox.background", d["field"])
            self.option_add("*TCombobox*Listbox.foreground", d["fg"])
            text_bg, text_fg = d["field"], d["fg"]
        else:
            name = key if key in available else ("alt" if "alt" in available else "default")
            style.theme_use(name)
            style.map("Treeview", background=[("selected", acc)],
                      foreground=[("selected", on_acc)])
            if name in ("alt", "clam", "default"):
                style.map("TNotebook.Tab", background=[("selected", acc)],
                          foreground=[("selected", on_acc)])
                style.map("TButton", background=[("active", acc)],
                          foreground=[("active", on_acc)])
            self.configure(bg=style.lookup("TFrame", "background") or "#f0f0f0")
            text_bg, text_fg = "#ffffff", "#000000"
        if hasattr(self, "out"):
            self.out.config(bg=text_bg, fg=text_fg, insertbackground=text_fg)
        if hasattr(self, "swatch"):
            self.swatch.config(bg=acc)
        try:
            self.attributes("-alpha", self.settings["alpha"] / 100)
        except tk.TclError:
            pass

    # ---------- склад: данные ----------
    @staticmethod
    def today():
        return datetime.date.today().strftime("%d.%m.%Y")

    def load_stock(self):
        data = {"items": {}, "moves": []}
        if os.path.exists(STOCK_FILE):
            try:
                with open(STOCK_FILE, encoding="utf-8") as f:
                    data.update(json.load(f))
            except (OSError, ValueError):
                pass
        return data

    def save_stock(self):
        try:
            with open(STOCK_FILE, "w", encoding="utf-8") as f:
                json.dump(self.stock, f, ensure_ascii=False, indent=2)
        except OSError:
            messagebox.showerror("Ошибка", "Не удалось сохранить файл склада.")

    def find_item(self, name):
        n = (name or "").strip().lower()
        if not n:
            return None
        for k in self.stock["items"]:
            if k.lower() == n:
                return k
        return None

    def add_move(self, item, qty, typ, total=0.0, note="", ref="", date=None):
        self.stock["moves"].append({
            "date": date or self.today(), "item": item, "qty": qty,
            "type": typ, "sum": total, "note": note, "ref": ref,
        })

    def remove_moves(self, ref):
        if ref:
            self.stock["moves"] = [m for m in self.stock["moves"] if m.get("ref") != ref]

    def balances(self):
        res = {n: {"in": 0.0, "out": 0.0, "sum": 0.0} for n in self.stock["items"]}
        for m in self.stock["moves"]:
            r = res.get(m["item"])
            if r is None:
                continue
            if m["type"] == "приход":
                r["in"] += m["qty"]
                r["sum"] += m.get("sum", 0)
            else:
                r["out"] += m["qty"]
        return res

    def avg_price(self, name):
        r = self.balances().get(name)
        if r and r["in"] > 0 and r["sum"] > 0:
            return r["sum"] / r["in"]
        return 0.0

    # ---------- склад: интерфейс ----------
    def on_stock_name(self, event=None):
        it = self.stock["items"].get(self.s_name.get())
        if it:
            self.s_cat.set(it["cat"])
            self.s_unit.set(it["unit"])

    def stock_receive(self):
        name = self.s_name.get().strip()
        qty = num(self.s_qty.get())
        if not name or qty <= 0:
            messagebox.showwarning("Склад", "Укажите название и количество больше нуля.")
            return
        item = self.find_item(name) or name
        if item not in self.stock["items"]:
            self.stock["items"][item] = {
                "cat": self.s_cat.get(), "unit": self.s_unit.get().strip() or "шт"}
        self.add_move(item, qty, "приход", num(self.s_sum.get()),
                      self.s_note.get().strip(), date=self.s_date.get().strip() or None)
        self.after_stock_change()
        self.s_qty.set("")
        self.s_sum.set("")
        self.s_note.set("")

    def stock_writeoff(self):
        item = self.find_item(self.s_name.get())
        qty = num(self.s_qty.get())
        if not item or qty <= 0:
            messagebox.showwarning(
                "Склад", "Выберите существующий материал и укажите количество больше нуля.")
            return
        self.add_move(item, qty, "расход", 0.0,
                      self.s_note.get().strip() or "Списание вручную",
                      date=self.s_date.get().strip() or None)
        self.after_stock_change()
        self.s_qty.set("")
        self.s_note.set("")

    def del_move(self):
        sel = self.jtree.selection()
        if not sel:
            return
        if messagebox.askyesno("Удалить", "Удалить выбранное движение? Остатки пересчитаются."):
            del self.stock["moves"][int(sel[0])]
            self.after_stock_change()

    def after_stock_change(self):
        self.save_stock()
        self.refresh_stock()

    def refresh_stock(self):
        items = self.stock["items"]
        bal = self.balances()
        self.btree.delete(*self.btree.get_children())
        for n in sorted(items, key=str.lower):
            it, b = items[n], bal[n]
            left = b["in"] - b["out"]
            avg = b["sum"] / b["in"] if b["in"] > 0 and b["sum"] > 0 else 0
            self.btree.insert("", "end", tags=("neg",) if left < 0 else (), values=(
                n, it["cat"], fmt(b["in"]), fmt(b["out"]), fmt(left), it["unit"],
                fmt(avg) if avg else "-"))
        self.jtree.delete(*self.jtree.get_children())
        for idx in range(len(self.stock["moves"]) - 1, -1, -1):
            m = self.stock["moves"][idx]
            unit = items.get(m["item"], {}).get("unit", "")
            self.jtree.insert("", "end", iid=str(idx), values=(
                m["date"], m["type"], m["item"], fmt(m["qty"]), unit,
                fmt(m.get("sum", 0)) if m.get("sum") else "", m.get("note", "")))
        names = sorted(items, key=str.lower)
        self.s_name_cb["values"] = names
        self.fname_cb["values"] = [n for n in names if items[n]["cat"] != "Кожа"]
        self.leather_cb["values"] = [""] + [n for n in names if items[n]["cat"] == "Кожа"]

    def on_leather_select(self, event=None):
        item = self.find_item(self.vars["stock_leather"].get())
        if not item:
            return
        avg = self.avg_price(item)
        unit = self.stock["items"][item]["unit"]
        if avg > 0 and unit in ("дм²", "м²"):
            self.vars["pdm"].set(fmt(avg if unit == "дм²" else avg / 100))
            self.vars["pm2"].set("0")

    def on_fit_select(self, event=None):
        item = self.find_item(self.fname.get())
        if item:
            avg = self.avg_price(item)
            if avg > 0:
                self.fcost.set(fmt(avg))

    def write_off(self, rec):
        inp = rec.get("inputs", {})
        qty = rec["qty"]
        touched = []
        leather = self.find_item(inp.get("stock_leather", ""))
        if leather:
            amount = num(inp.get("area")) * (1 + num(inp.get("waste")) / 100) * qty
            if amount > 0:
                self.add_move(leather, amount, "расход", 0.0,
                              f"Изделие: {rec['name']} x{qty}", rec["id"])
                touched.append(leather)
        for n, _c in rec.get("fittings", []):
            item = self.find_item(n)
            if item:
                self.add_move(item, float(qty), "расход", 0.0,
                              f"Изделие: {rec['name']} x{qty}", rec["id"])
                touched.append(item)
        bal = self.balances()
        short = []
        for t in dict.fromkeys(touched):
            if bal[t]["in"] - bal[t]["out"] < 0:
                short.append(t)
        return short

    # ---------- фурнитура ----------
    def add_fit(self):
        n = self.fname.get().strip()
        if not n:
            return
        self.fittings.append((n, num(self.fcost.get())))
        self.fname.set("")
        self.fcost.set("")
        self.refresh_fit()

    def del_fit(self):
        sel = self.tree.selection()
        if sel:
            del self.fittings[self.tree.index(sel[0])]
            self.refresh_fit()

    def refresh_fit(self):
        self.tree.delete(*self.tree.get_children())
        for n, c in self.fittings:
            self.tree.insert("", "end", values=(n, f"{c:.2f}"))
        self.recalc()

    # ---------- расчёт ----------
    def recalc(self):
        if not self.vars or not hasattr(self, "out"):
            return
        g = lambda k: num(self.vars[k].get())
        pdm = g("pdm")
        if pdm == 0:
            pdm = g("pm2") / 100
        qty = max(int(g("qty")), 1)
        leather = g("area") * (1 + g("waste") / 100) * pdm
        fit = sum(c for _, c in self.fittings) + g("thread")
        work = g("hours") * g("rate")
        over = g("over")
        cost = leather + fit + work + over
        price = cost * (1 + g("margin") / 100)
        self.last = {
            "name": self.vars["name"].get() or "Изделие", "qty": qty,
            "leather": round(leather, 2), "materials": round(fit, 2),
            "work": round(work, 2), "overhead": round(over, 2),
            "cost": round(cost, 2), "price": round(price, 2),
            "profit": round(price - cost, 2), "total": round(price * qty, 2),
            "inputs": {k: v.get() for k, v in self.vars.items()},
            "fittings": [list(x) for x in self.fittings],
        }
        r = self.last
        text = (
            f"{r['name']}  x{qty}\n\n"
            f"Кожа:            {r['leather']:>9.2f} {CUR}\n"
            f"Фурнитура/мат.:  {r['materials']:>9.2f} {CUR}\n"
            f"Работа:          {r['work']:>9.2f} {CUR}\n"
            f"Накладные:       {r['overhead']:>9.2f} {CUR}\n"
            f"{'-' * 34}\n"
            f"Себестоимость:   {r['cost']:>9.2f} {CUR}\n"
            f"Цена продажи:    {r['price']:>9.2f} {CUR}\n"
            f"Прибыль с шт.:   {r['profit']:>9.2f} {CUR}\n"
            f"Итого за {qty} шт.: {r['total']:>8.2f} {CUR}\n"
        )
        if self.editing is not None:
            text += "\n[Редактирование записи из истории]\n"
        self.out.config(state="normal")
        self.out.delete("1.0", "end")
        self.out.insert("1.0", text)
        self.out.config(state="disabled")

    def reset(self):
        self.editing = None
        self.fittings.clear()
        self.refresh_fit()

    # ---------- история ----------
    def load(self):
        if os.path.exists(FILE):
            try:
                with open(FILE, encoding="utf-8") as f:
                    return json.load(f)
            except (OSError, ValueError):
                pass
        return []

    def save_file(self):
        with open(FILE, "w", encoding="utf-8") as f:
            json.dump(self.history, f, ensure_ascii=False, indent=2)

    def save_current(self):
        rec = dict(self.last)
        is_edit = self.editing is not None
        if is_edit and self.history[self.editing]["name"] == rec["name"]:
            rec["id"] = self.history[self.editing].get("id") or uuid.uuid4().hex
            self.history[self.editing] = rec
            msg = "Расчёт обновлён."
        else:
            rec["id"] = uuid.uuid4().hex
            self.history.append(rec)
            msg = ("Сохранено как новое изделие." if is_edit
                   else "Расчёт сохранён в историю.")
        self.remove_moves(rec["id"])
        short = self.write_off(rec) if self.deduct.get() else []
        self.editing = None
        self.save_file()
        self.save_stock()
        self.refresh_history()
        self.refresh_stock()
        self.recalc()
        if short:
            msg += "\n\nНа складе не хватает: " + ", ".join(short)
        messagebox.showinfo("Готово", msg)

    def refresh_history(self):
        self.htree.delete(*self.htree.get_children())
        for r in self.history:
            self.htree.insert("", "end", values=(
                r["name"], r["qty"], r["cost"], r["price"], r["profit"], r["total"]))

    def edit_hist(self, event=None):
        sel = self.htree.selection()
        if not sel:
            return
        i = self.htree.index(sel[0])
        r = self.history[i]
        if "inputs" not in r:
            messagebox.showinfo(
                "Нельзя", "Эта запись старая, в ней нет исходных данных.\n"
                          "Создайте расчёт заново.")
            return
        for k, v in r["inputs"].items():
            if k in self.vars:
                self.vars[k].set(v)
        self.fittings = [tuple(x) for x in r["fittings"]]
        self.editing = i
        self.refresh_fit()
        self.nb.select(self.tab_calc)

    def del_hist(self):
        sel = self.htree.selection()
        if sel:
            rec = self.history[self.htree.index(sel[0])]
            del self.history[self.htree.index(sel[0])]
            self.remove_moves(rec.get("id"))
            self.editing = None
            self.save_file()
            self.save_stock()
            self.refresh_history()
            self.refresh_stock()


if __name__ == "__main__":
    App().mainloop()
