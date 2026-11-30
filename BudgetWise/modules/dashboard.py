"""Module 1 - Financial Command Center (Tkinter + Matplotlib)."""
import tkinter as tk
from datetime import date
from tkinter import messagebox, ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from config import (CITIES, DATE_FORMAT, EXPENSE_CATEGORIES, INCOME_CATEGORIES,
                    PAYMENT_MODES)
from utils import calculations as calc
from utils.validators import ValidationError

fmt = calc.format_currency
ALL = "All"


class TransactionDialog(tk.Toplevel):
    """Add / edit transaction form. Validation is done by the data layer."""

    def __init__(self, parent, data, user_id, existing=None):
        super().__init__(parent)
        self.data, self.user_id, self.existing = data, user_id, existing
        self.saved = False
        self.title("Edit transaction" if existing else "Add transaction")
        self.resizable(False, False)
        self.transient(parent)
        frm = ttk.Frame(self, padding=14)
        frm.pack()
        ex = existing or {}
        self.date_var = tk.StringVar(value=(ex["date"].strftime(DATE_FORMAT) if ex
                                            else date.today().strftime(DATE_FORMAT)))
        self.type_var = tk.StringVar(value=ex.get("transaction_type", "expense"))
        self.cat_var = tk.StringVar(value=ex.get("category", ""))
        self.amount_var = tk.StringVar(value=f"{ex['amount']:g}" if ex else "")
        self.pay_var = tk.StringVar(value=ex.get("payment_mode", PAYMENT_MODES[0]))
        self.loc_var = tk.StringVar(value=ex.get("location", ""))
        fields = [("Date (YYYY-MM-DD)", ttk.Entry(frm, textvariable=self.date_var)),
                  ("Type", ttk.Combobox(frm, textvariable=self.type_var, state="readonly",
                                        values=["income", "expense"])),
                  ("Category", None),
                  ("Amount", ttk.Entry(frm, textvariable=self.amount_var)),
                  ("Payment method", ttk.Combobox(frm, textvariable=self.pay_var,
                                                  state="readonly", values=PAYMENT_MODES)),
                  ("Location", ttk.Combobox(frm, textvariable=self.loc_var, values=CITIES))]
        for row, (label, widget) in enumerate(fields):
            ttk.Label(frm, text=label).grid(row=row, column=0, sticky="w", pady=4, padx=(0, 10))
            if label == "Category":
                widget = self.cat_box = ttk.Combobox(frm, textvariable=self.cat_var,
                                                     state="readonly")
            widget.grid(row=row, column=1, sticky="ew", pady=4)
            if label == "Type":
                widget.bind("<<ComboboxSelected>>", lambda _e: self._refresh_categories())
        self._refresh_categories(keep=True)
        btns = ttk.Frame(frm)
        btns.grid(row=len(fields), column=0, columnspan=2, pady=(10, 0))
        ttk.Button(btns, text="Save", command=self.save).pack(side="left", padx=4)
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="left", padx=4)
        self.grab_set()

    def _refresh_categories(self, keep=False):
        cats = INCOME_CATEGORIES if self.type_var.get() == "income" else EXPENSE_CATEGORIES
        self.cat_box["values"] = cats
        if not keep or self.cat_var.get() not in cats:
            self.cat_var.set(cats[0])

    def save(self):
        try:
            if self.existing:
                self.data.edit_transaction(
                    self.user_id, self.existing["transaction_id"], date=self.date_var.get(),
                    transaction_type=self.type_var.get(), category=self.cat_var.get(),
                    amount=self.amount_var.get(), payment_mode=self.pay_var.get(),
                    location=self.loc_var.get())
            else:
                self.data.add_transaction(
                    self.user_id, self.date_var.get(), self.type_var.get(), self.cat_var.get(),
                    self.amount_var.get(), self.pay_var.get(), self.loc_var.get())
        except ValidationError as e:
            messagebox.showerror("Invalid transaction", "\n".join(e.errors), parent=self)
            return
        self.saved = True
        self.destroy()


class Dashboard:
    def __init__(self, data, user_id):
        self.data, self.user_id = data, str(user_id)
        self.root = tk.Tk()
        self.root.title("BudgetWise - Financial Command Center")
        self.root.geometry("1180x760")
        self.root.protocol("WM_DELETE_WINDOW", self.root.destroy)
        self._build_topbar()
        self._build_cards()
        notebook = ttk.Notebook(self.root)
        notebook.pack(fill="both", expand=True, padx=10, pady=(4, 10))
        self.charts_tab, self.tx_tab = ttk.Frame(notebook), ttk.Frame(notebook)
        notebook.add(self.charts_tab, text="  Charts  ")
        notebook.add(self.tx_tab, text="  Transactions  ")
        self._build_charts()
        self._build_transactions()
        self.refresh_all()

    # ------------------------------------------------------------------ layout
    def _build_topbar(self):
        bar = ttk.Frame(self.root, padding=(10, 8))
        bar.pack(fill="x")
        ttk.Label(bar, text="User:").pack(side="left")
        self.user_var = tk.StringVar(value=self.user_id)
        box = ttk.Combobox(bar, textvariable=self.user_var, state="readonly", width=10,
                           values=self.data.get_available_users())
        box.pack(side="left", padx=(4, 18))
        box.bind("<<ComboboxSelected>>", lambda _e: self.switch_user())
        for text, name in [("Budget Architect", "budget_architect"),
                           ("Goal Studio", "goal_studio"),
                           ("Expense Detective", "expense_detective"),
                           ("Financial Forecast", "financial_forecast")]:
            ttk.Button(bar, text=text,
                       command=lambda n=name: self.run_console(n)).pack(side="left", padx=3)

    def _build_cards(self):
        row = ttk.Frame(self.root, padding=(10, 0))
        row.pack(fill="x")
        self.card_vars = {}
        for key, title in [("income", "Total Income"), ("expenses", "Total Expenses"),
                           ("balance", "Remaining Balance"), ("rate", "Savings Rate")]:
            card = ttk.LabelFrame(row, text=title, padding=10)
            card.pack(side="left", fill="x", expand=True, padx=4)
            var = tk.StringVar(value="-")
            ttk.Label(card, textvariable=var, font=("Segoe UI", 16, "bold")).pack()
            self.card_vars[key] = var

    def _build_charts(self):
        self.figure = Figure(figsize=(11, 6.4), dpi=100)
        self.canvas = FigureCanvasTkAgg(self.figure, master=self.charts_tab)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)

    def _build_transactions(self):
        top = ttk.Frame(self.tx_tab, padding=6)
        top.pack(fill="x")
        self.f_cat, self.f_type = tk.StringVar(value=ALL), tk.StringVar(value=ALL)
        self.f_month, self.f_pay = tk.StringVar(value=ALL), tk.StringVar(value=ALL)
        self.f_search = tk.StringVar()
        self.cb = {}
        specs = [("Category", self.f_cat, [ALL] + list(INCOME_CATEGORIES + EXPENSE_CATEGORIES)),
                 ("Type", self.f_type, [ALL, "income", "expense"]),
                 ("Month", self.f_month, [ALL]),
                 ("Payment", self.f_pay, [ALL] + PAYMENT_MODES)]
        for col, (label, var, values) in enumerate(specs):
            ttk.Label(top, text=label).grid(row=0, column=col * 2, padx=(6, 2))
            cb = ttk.Combobox(top, textvariable=var, values=values, state="readonly", width=13)
            cb.grid(row=0, column=col * 2 + 1)
            cb.bind("<<ComboboxSelected>>", lambda _e: self.refresh_table())
            self.cb[label] = cb
        ttk.Label(top, text="Search").grid(row=0, column=8, padx=(12, 2))
        ttk.Entry(top, textvariable=self.f_search, width=20).grid(row=0, column=9)
        self.f_search.trace_add("write", lambda *_: self.refresh_table())
        ttk.Button(top, text="Clear", command=self.clear_filters).grid(row=0, column=10, padx=6)
        cols = [("transaction_id", "ID", 90), ("date", "Date", 90), ("type", "Type", 70),
                ("category", "Category", 110), ("amount", "Amount", 100),
                ("payment", "Payment", 100), ("location", "Location", 110)]
        self.tree = ttk.Treeview(self.tx_tab, columns=[c[0] for c in cols], show="headings",
                                 selectmode="browse")
        for key, label, width in cols:
            self.tree.heading(key, text=label)
            self.tree.column(key, width=width, anchor="e" if key == "amount" else "w")
        scroll = ttk.Scrollbar(self.tx_tab, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="left", fill="y")
        side = ttk.Frame(self.tx_tab, padding=8)
        side.pack(side="left", fill="y")
        for text, cmd in [("Add", self.add_tx), ("Edit", self.edit_tx), ("Delete", self.delete_tx)]:
            ttk.Button(side, text=text, command=cmd, width=10).pack(pady=4)
        self.count_var = tk.StringVar()
        ttk.Label(side, textvariable=self.count_var, wraplength=110).pack(pady=12)

    # ------------------------------------------------------------------- data
    def user_df(self):
        return self.data.get_user_transactions(self.user_id)

    def refresh_all(self):
        df = self.user_df()
        t = calc.totals(df)
        self.card_vars["income"].set(fmt(t["income"]))
        self.card_vars["expenses"].set(fmt(t["expenses"]))
        self.card_vars["balance"].set(fmt(t["balance"]))
        self.card_vars["rate"].set(f"{t['savings_rate']:.1f}%")
        months = sorted(df["month"].unique(), reverse=True)
        self.cb["Month"]["values"] = [ALL] + months
        if self.f_month.get() not in [ALL] + months:
            self.f_month.set(ALL)
        self.refresh_table(df)
        self.draw_charts(df)

    def refresh_table(self, df=None):
        df = self.user_df() if df is None else df
        view = calc.filter_transactions(
            df, self.f_cat.get(), self.f_type.get(), self.f_month.get(),
            self.f_pay.get(), self.f_search.get()).sort_values("date", ascending=False)
        self.tree.delete(*self.tree.get_children())
        for r in view.itertuples():
            self.tree.insert("", "end", iid=r.transaction_id, values=(
                r.transaction_id, r.date.strftime(DATE_FORMAT), r.transaction_type,
                r.category, f"{r.amount:,.2f}", r.payment_mode, r.location))
        self.count_var.set(f"{len(view)} of {len(df)} transactions")

    def draw_charts(self, df):
        fig = self.figure
        fig.clear()
        axes = fig.subplots(2, 2)
        fig.subplots_adjust(hspace=0.45, wspace=0.3, left=0.07, right=0.97, top=0.93, bottom=0.1)
        summary = calc.monthly_summary(df, fill_missing=True)
        if df.empty or summary.empty:
            for ax in axes.flat:
                ax.text(0.5, 0.5, "No data", ha="center", va="center")
                ax.set_axis_off()
            self.canvas.draw_idle()
            return
        recent = summary.tail(12)
        ax = axes[0][0]
        x = range(len(recent))
        ax.bar([i - 0.2 for i in x], recent["income"], 0.4, label="Income", color="#2e8b57")
        ax.bar([i + 0.2 for i in x], recent["expenses"], 0.4, label="Expenses", color="#c0392b")
        ax.set_xticks(list(x))
        ax.set_xticklabels(recent.index, rotation=60, fontsize=7)
        ax.set_title("Monthly Income vs Expenses (last 12 months)", fontsize=9)
        ax.legend(fontsize=7)
        ax = axes[0][1]
        cats = calc.category_spending(df)
        if cats.empty:
            ax.text(0.5, 0.5, "No expenses", ha="center", va="center"); ax.set_axis_off()
        else:
            if len(cats) > 7:
                other = float(cats.iloc[7:].sum())
                cats = cats.head(7).copy()
                cats["Other"] = other
            ax.pie(cats.values, labels=cats.index, autopct="%1.0f%%", textprops={"fontsize": 7})
            ax.set_title("Expense Distribution by Category", fontsize=9)
        ax = axes[1][0]
        pay = calc.payment_spending(df)
        if pay.empty:
            ax.text(0.5, 0.5, "No expenses", ha="center", va="center"); ax.set_axis_off()
        else:
            ax.bar(pay.index, pay.values, color="#2980b9")
            ax.tick_params(axis="x", labelsize=8)
            ax.set_title("Spending by Payment Method", fontsize=9)
        ax = axes[1][1]
        ax.plot(range(len(recent)), recent["expenses"], marker="o", color="#8e44ad")
        ax.set_xticks(range(len(recent)))
        ax.set_xticklabels(recent.index, rotation=60, fontsize=7)
        ax.set_title("Monthly Spending Trend", fontsize=9)
        ax.grid(alpha=0.3)
        self.canvas.draw_idle()

    # ---------------------------------------------------------------- actions
    def clear_filters(self):
        for v in (self.f_cat, self.f_type, self.f_month, self.f_pay):
            v.set(ALL)
        self.f_search.set("")

    def selected_transaction(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Select a transaction", "Select a transaction first.")
            return None
        return self.data.get_transaction(self.user_id, sel[0])

    def add_tx(self):
        dlg = TransactionDialog(self.root, self.data, self.user_id)
        self.root.wait_window(dlg)
        if dlg.saved:
            self.refresh_all()

    def edit_tx(self):
        tx = self.selected_transaction()
        if tx:
            dlg = TransactionDialog(self.root, self.data, self.user_id, existing=tx)
            self.root.wait_window(dlg)
            if dlg.saved:
                self.refresh_all()

    def delete_tx(self):
        tx = self.selected_transaction()
        if tx and messagebox.askyesno("Delete transaction",
                                      f"Delete {tx['transaction_id']} "
                                      f"({tx['category']}, {tx['amount']:,.2f})?"):
            try:
                self.data.delete_transaction(self.user_id, tx["transaction_id"])
            except ValidationError as e:
                messagebox.showerror("Cannot delete", str(e))
                return
            self.refresh_all()

    def switch_user(self):
        self.user_id = self.user_var.get()
        self.clear_filters()
        self.refresh_all()

    def run_console(self, module_name):
        """Run a console module for the current user, then come back to the dashboard."""
        import importlib
        module = importlib.import_module(f"modules.{module_name}")
        self.root.withdraw()
        try:
            getattr(module, module_name)(self.data, self.user_id)
        except Exception as error:                      # keep the dashboard alive
            print(f"\nModule error: {error}")
        input("\nPress Enter to return to the dashboard.")
        self.root.deiconify()
        self.refresh_all()


def launch_dashboard(data, user_id):
    """Open the dashboard (blocks until closed). Returns the user selected last."""
    dash = Dashboard(data, user_id)
    dash.root.mainloop()
    return dash.user_id
