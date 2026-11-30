"""Module 2 - Smart Budget Architect (console)."""
import math
import re

from config import ESSENTIAL_CATEGORIES, EXPENSE_CATEGORIES
from models.budget_optimizer import optimize_budget
from utils import calculations as calc
from utils import console as ui
from utils.validators import MONTH_RE, ValidationError, validate_budget

fmt = calc.format_currency


# ----------------------------------------------------------------- pure helpers
def simulate_what_if(budget, category, new_amount, new_savings=None):
    """Change ONE category (and savings only if explicitly given). Never mutates
    the saved budget and never silently adjusts other categories."""
    original = float(budget["allocations"].get(category, 0.0))
    alloc = dict(budget["allocations"])
    alloc[category] = new_amount
    savings = budget["savings"] if new_savings is None else new_savings
    errors = validate_budget(budget["income"], alloc, savings, budget["month"])
    try:
        total_alloc = float(sum(float(v) for v in alloc.values()))
        unallocated = budget["income"] - total_alloc - float(savings)
        diff = float(new_amount) - original
    except (TypeError, ValueError):
        total_alloc = unallocated = diff = float("nan")
    return {"category": category, "original": original, "new": new_amount,
            "difference": diff, "total_allocated": total_alloc,
            "savings": savings, "unallocated": unallocated,
            "valid": not errors, "errors": errors}


def compare_actual(budget, expenses):
    """Per-category comparison of a budget against actual expenses of its month."""
    month_exp = expenses[expenses["month"] == budget["month"]]
    actual = month_exp.groupby("category")["amount"].sum()
    rows = []
    for cat in EXPENSE_CATEGORIES:
        allocated = budget["allocations"].get(cat)
        spent = float(actual.get(cat, 0.0))
        if allocated is None and spent == 0:
            continue
        allocated = float(allocated or 0.0)
        if spent > allocated:
            result = f"{fmt(spent - allocated)} overspent"
        elif spent < allocated:
            left = allocated - spent
            result = f"{fmt(left)} remaining" if spent > 0 else f"{fmt(left)} underused"
        else:
            result = "exactly on budget"
        rows.append((cat, allocated, spent, result))
    return rows, float(month_exp["amount"].sum())


def history_profile(data, user_id):
    df = data.get_user_transactions(user_id)
    months = calc.months_covered(df)
    avg_income = float(calc.monthly_series(df, "income").mean()) if months else 0.0
    cat_avg = calc.average_monthly_by_category(df)
    return {"months": months, "avg_income": avg_income,
            "category_avg": {c: cat_avg.get(c, 0.0) for c in EXPENSE_CATEGORIES}}


# ------------------------------------------------------------------- display
def show_budget(month, income, alloc, savings, title="BUDGET"):
    ui.header(f"{title} - {month}")
    rows = [(c, fmt(a)) for c, a in alloc.items()]
    ui.table(["Category", "Allocation"], rows)
    total = sum(alloc.values())
    print(f"\n  Income:             {fmt(income)}")
    print(f"  Category total:     {fmt(total)}")
    print(f"  Savings:            {fmt(savings)}")
    print(f"  Total allocated:    {fmt(total + savings)}")
    print(f"  Remaining (unallocated): {fmt(income - total - savings)}")


def ask_month(prompt="Budget month (YYYY-MM)"):
    while True:
        m = ui.ask_str(prompt)
        if MONTH_RE.match(m):
            return m
        print("  Month must follow YYYY-MM, e.g. 2025-01.")


def pick_budget(data, user_id, prompt="Select a budget"):
    budgets = data.load_budgets(user_id)
    if not budgets:
        print("\n  You have no saved budgets yet.")
        return None
    idx = ui.ask_choice(prompt, [f"{b['month']}  (ID {b['budget_id']}, income {fmt(b['income'])})"
                                 for b in budgets])
    return budgets[idx]


# --------------------------------------------------------------- review loop
def review_and_save(data, user_id, month, income, alloc, savings, budget_id=None,
                    draft_label="DRAFT BUDGET (not saved yet)"):
    alloc = dict(alloc)
    while True:
        show_budget(month, income, alloc, savings, draft_label)
        errors = validate_budget(income, alloc, savings, month)
        for e in errors:
            print(f"  ! {e}")
        action = ui.ask_choice("\nAction", ["Save budget", "Edit a category allocation",
                                            "Change income", "Change savings", "Cancel"])
        if action == 0:
            if errors:
                print("  Fix the problems above before saving.")
                continue
            if not ui.confirm("Confirm and save this budget"):
                continue
            try:
                if budget_id:
                    data.update_budget(user_id, budget_id, income, alloc, savings)
                else:
                    budget_id = data.save_budget(user_id, month, income, alloc, savings)
                print(f"  Budget saved (ID {budget_id}).")
                return budget_id
            except ValidationError as e:
                print(f"  Not saved: {e}")
        elif action == 1:
            cats = list(EXPENSE_CATEGORIES)
            cat = cats[ui.ask_choice("Category", cats)]
            alloc[cat] = ui.ask_float(f"New allocation for {cat}", minimum=0,
                                      default=alloc.get(cat, 0))
        elif action == 2:
            income = ui.ask_float("New monthly income", minimum=0.01, default=income)
        elif action == 3:
            savings = ui.ask_float("New savings allocation", minimum=0, default=savings)
        else:
            print("  Cancelled - nothing saved.")
            return None


# ------------------------------------------------------------------ actions
def create_custom(data, user_id):
    ui.header("CREATE CUSTOM BUDGET")
    month = ask_month()
    if any(b["month"] == month for b in data.load_budgets(user_id)):
        print(f"  A budget for {month} already exists. Use 'Edit budget' instead.")
        return
    income = ui.ask_float("Monthly income", minimum=0.01)
    alloc = {c: ui.ask_float(f"  {c} allocation", minimum=0, default=0)
             for c in EXPENSE_CATEGORIES}
    savings = ui.ask_float("Savings allocation", minimum=0, default=0)
    review_and_save(data, user_id, month, income, alloc, savings)


def create_suggested(data, user_id):
    ui.header("SUGGESTED BUDGET (from your own history)")
    prof = history_profile(data, user_id)
    if prof["months"] == 0 or sum(prof["category_avg"].values()) == 0:
        print("  No expense history found for this user - cannot suggest a budget.")
        return
    if prof["months"] < 3:
        print(f"  Note: only {prof['months']} month(s) of history; suggestions are rough.")
    month = ask_month()
    if any(b["month"] == month for b in data.load_budgets(user_id)):
        print(f"  A budget for {month} already exists. Use 'Edit budget' instead.")
        return
    default_income = round(prof["avg_income"]) if prof["avg_income"] > 0 else None
    income = ui.ask_float("Monthly income", minimum=0.01, default=default_income)
    savings = ui.ask_float("Savings allocation", minimum=0, default=round(income * 0.2))
    suggested = {c: round(v) for c, v in prof["category_avg"].items()}
    total = sum(suggested.values())
    room = income - savings
    if total > room:
        factor = max(room, 0) / total
        suggested = {c: float(math.floor(v * factor)) for c, v in suggested.items()}
        print(f"  Historical averages ({fmt(total)}) exceed available income after "
              f"savings; scaled down to fit.")
    print("  These are SUGGESTIONS based on your historical monthly averages. "
          "They are only saved if you confirm.")
    review_and_save(data, user_id, month, income, suggested, savings,
                    draft_label="SUGGESTED BUDGET (not confirmed)")


def view_budgets(data, user_id):
    budgets = data.load_budgets(user_id)
    if not budgets:
        print("\n  You have no saved budgets yet.")
        return
    ui.header("YOUR BUDGETS")
    ui.table(["ID", "Month", "Income", "Categories", "Savings", "Unallocated"],
             [(b["budget_id"], b["month"], fmt(b["income"]), fmt(sum(b["allocations"].values())),
               fmt(b["savings"]), fmt(b["income"] - sum(b["allocations"].values()) - b["savings"]))
              for b in budgets])
    if ui.confirm("\nView one budget in detail"):
        b = pick_budget(data, user_id)
        if b:
            show_budget(b["month"], b["income"], b["allocations"], b["savings"],
                        f"BUDGET {b['budget_id']}")


def edit_budget(data, user_id):
    b = pick_budget(data, user_id, "Select a budget to edit")
    if b:
        review_and_save(data, user_id, b["month"], b["income"], b["allocations"],
                        b["savings"], budget_id=b["budget_id"],
                        draft_label=f"EDITING BUDGET {b['budget_id']}")


def delete_budget(data, user_id):
    b = pick_budget(data, user_id, "Select a budget to delete")
    if b and ui.confirm(f"Delete budget {b['budget_id']} ({b['month']})"):
        try:
            data.delete_budget(user_id, b["budget_id"])
            print("  Budget deleted.")
        except ValidationError as e:
            print(f"  {e}")


def actual_analysis(data, user_id):
    b = pick_budget(data, user_id, "Select a budget to analyse")
    if not b:
        return
    expenses = calc.expenses_only(data.get_user_transactions(user_id))
    rows, total_actual = compare_actual(b, expenses)
    ui.header(f"BUDGET VS ACTUAL - {b['month']}")
    if total_actual == 0:
        print("  No expense transactions were recorded for this month, so every "
              "allocation shows as unused.")
    ui.table(["Category", "Budget", "Actual", "Result"],
             [(c, fmt(a), fmt(s), r) for c, a, s, r in rows])
    planned = sum(b["allocations"].values())
    print(f"\n  Planned category spending: {fmt(planned)}   Actual spending: {fmt(total_actual)}")


def run_optimizer(data, user_id):
    ui.header("GENETIC ALGORITHM BUDGET OPTIMIZER")
    prof = history_profile(data, user_id)
    if prof["months"] < 3 or sum(prof["category_avg"].values()) == 0:
        print("  Not enough spending history (need at least 3 months) to optimize.")
        return
    default_income = round(prof["avg_income"]) if prof["avg_income"] > 0 else None
    income = ui.ask_float("Monthly income", minimum=0.01, default=default_income)
    target = ui.ask_float("Savings target", minimum=0, default=round(income * 0.2))
    disc = [c for c in EXPENSE_CATEGORIES if c not in ESSENTIAL_CATEGORIES]
    print(f"\n  Essential (fixed at historical average): {', '.join(ESSENTIAL_CATEGORIES)}")
    print("  Optionally mark priority categories to protect from cuts:")
    for i, c in enumerate(disc, 1):
        print(f"   {i}. {c}")
    raw = input("  Priority numbers, comma separated (Enter for none): ")
    priorities = {}
    for tok in re.split(r"[,\s]+", raw.strip()):
        if tok.isdigit() and 1 <= int(tok) <= len(disc):
            priorities[disc[int(tok) - 1]] = 2.0
    month = ask_month("Month this budget is for (YYYY-MM)")
    result = optimize_budget(income, prof["category_avg"], target, priorities=priorities,
                             month=month)
    if not result["feasible"]:
        print(f"\n  INFEASIBLE: {result['reason']}")
        return
    ui.header("OPTIMIZED RECOMMENDATION")
    ui.table(["Category", "Recommended"], [(c, fmt(v)) for c, v in result["allocations"].items()])
    print(f"\n  Essential spending: {fmt(result['essential_total'])}")
    print(f"  Recommended savings: {fmt(result['savings'])}")
    print(f"  Remaining unallocated: {fmt(result['unallocated'])}")
    print(f"  Fitness score: {result['fitness']:.3f}")
    print("\n  Why:")
    for line in result["explanation"]:
        print(f"   - {line}")
    if ui.confirm("\nReview this as a budget to save"):
        review_and_save(data, user_id, month, income, result["allocations"],
                        result["savings"], draft_label="OPTIMIZED BUDGET (not saved yet)")


def what_if_lab(data, user_id):
    b = pick_budget(data, user_id, "Select a budget for the simulation")
    if not b:
        return
    show_budget(b["month"], b["income"], b["allocations"], b["savings"], "ORIGINAL BUDGET")
    cats = list(EXPENSE_CATEGORIES)
    cat = cats[ui.ask_choice("Category to change", cats)]
    new_amount = ui.ask_float(f"New allocation for {cat}")
    r = simulate_what_if(b, cat, new_amount)
    ui.header("WHAT-IF RESULT (nothing is saved)")
    print(f"  Original {cat} allocation: {fmt(r['original'])}")
    print(f"  New {cat} allocation:      {fmt(r['new'])}")
    print(f"  Difference:                {fmt(r['difference'])}")
    print(f"  New total allocated (categories): {fmt(r['total_allocated'])}")
    print(f"  Savings allocation:        {fmt(r['savings'])} (unchanged)")
    print(f"  New unallocated amount:    {fmt(r['unallocated'])}")
    print(f"  Valid simulation:          {'Yes' if r['valid'] else 'NO'}")
    if r["valid"]:
        verb = "increasing" if r["difference"] > 0 else "decreasing"
        if r["difference"] == 0:
            print("\n  No change: the allocation is the same as before.")
        else:
            print(f"\n  {verb.capitalize()} {cat} by {fmt(abs(r['difference']))} "
                  f"{'reduces' if r['difference'] > 0 else 'increases'} unallocated income "
                  f"by {fmt(abs(r['difference']))}. Other categories and savings are unchanged.")
    else:
        print("\n  Rejected - other categories were NOT adjusted to make it fit:")
        for e in r["errors"]:
            print(f"   - {e}")


def budget_architect(data, user_id):
    actions = [("Create custom budget", create_custom),
               ("Generate suggested budget", create_suggested),
               ("View budgets", view_budgets),
               ("Edit a budget", edit_budget),
               ("Delete a budget", delete_budget),
               ("Budget vs actual spending", actual_analysis),
               ("Genetic Algorithm optimizer", run_optimizer),
               ("What-If Decision Lab", what_if_lab)]
    while True:
        ui.header(f"SMART BUDGET ARCHITECT  (user {user_id})")
        for i, (name, _) in enumerate(actions, 1):
            print(f"  {i}. {name}")
        print("  0. Back")
        choice = ui.ask_int("Choose", 0, len(actions))
        if choice == 0:
            return
        try:
            actions[choice - 1][1](data, user_id)
        except ValidationError as e:
            print(f"\n  Not saved: {e}")
