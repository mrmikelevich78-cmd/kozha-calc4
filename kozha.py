# -*- coding: utf-8 -*-
"""Калькулятор кожаных изделий с интерфейсом (tkinter)"""

import json
import os
import tkinter as tk
from tkinter import ttk, messagebox

FILE = "izdeliya.json"
CUR = "BYN"


def num(s, default=0.0):
    try:
        return float(str(s).strip().replace(",", ".") or default)
    except ValueError:
        return default


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Калькулятор кожаных изделий")
        self.geometry("900x620")
        self.fittings = []
        self.history = self.load()
        self.vars = {}
        self.last = None
        self.editing = None
        self.build()
        self.refresh_history()
        self.recalc()

    # ---------- интерфейс ----------
    def build(self):
        self.nb = nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=6, pady=6)
        self.tab_calc = ttk.Frame(nb)
        self.tab_hist = ttk.Frame(nb)
        nb.add(self.tab_calc, text="Расчёт")
        nb.add(self.tab_hist, text="История")
        self.build_calc()
        self.build_hist()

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
        ttk.Entry(row, textvariable=self.fname, width=22).pack(side="left", padx=3)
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
        if self.editing is not None:
            self.history[self.editing] = rec
            self.editing = None
            msg = "Расчёт обновлён."
        else:
            self.history.append(rec)
            msg = "Расчёт сохранён в историю."
        self.save_file()
        self.refresh_history()
        self.recalc()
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
            del self.history[self.htree.index(sel[0])]
            self.editing = None
            self.save_file()
            self.refresh_history()


if __name__ == "__main__":
    App().mainloop()
