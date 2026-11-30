"""Module 3 - Financial Goal Studio (console)."""
import math
from datetime import date

from config import CURRENCY, ESSENTIAL_CATEGORIES, MIN_CAPACITY_MONTHS
from utils import calculations as calc
from utils import console as ui
from utils.validators import ValidationError, parse_date

fmt = calc.format_currency


# ----------------------------------------------------------------- pure helpers
def goal_progress(goal, today=None):
    today = today or date.today()
    target, saved = goal["target_amount"], goal["current_savings"]
    remaining = max(target - saved, 0.0)
    pct = saved / target * 100 if target > 0 else 0.0
    deadline = parse_date(goal["deadline"])
    if saved >= target:
        status = "Completed"
    elif deadline and deadline < today:
        status = "Deadline passed"
    else:
        status = "In progress"
    return {"remaining": remaining, "percent": pct, "status": status, "deadline": deadline}


def remaining_months(deadline, today=None):
    today = today or date.today()
    return max(math.ceil((deadline - today).days / 30.4375), 1)


def estimate_capacity(df):
    """Average monthly (income - expenses) over the user's last 12 recorded months.
    Returns dict; 'reliable' is False when history is too short."""
    months = calc.months_covered(df)
    if months == 0:
        return {"reliable": False, "months": 0, "capacity": 0.0, "last_month": None}
    summary = calc.monthly_summary(df, fill_missing=True).tail(12)
    cap = float(summary["balance"].mean())
    return {"reliable": months >= MIN_CAPACITY_MONTHS, "months": len(summary),
            "capacity": max(cap, 0.0), "raw": cap, "last_month": summary.index[-1]}


def feasibility(goal, capacity_info, today=None):
    today = today or date.today()
    prog = goal_progress(goal, today)
    out = {"remaining": prog["remaining"]}
    if prog["status"] == "Completed":
        out.update(verdict="Goal already completed.", required=0.0)
        return out
    if prog["status"] == "Deadline passed":
        out.update(verdict="The deadline has passed. Extend the deadline to plan further.",
                   required=None)
        return out
    months = remaining_months(prog["deadline"], today)
    required = prog["remaining"] / months
    out.update(months=months, required=required)
    if not capacity_info["reliable"]:
        out["verdict"] = ("Cannot judge feasibility: not enough financial history "
                          f"(need at least {MIN_CAPACITY_MONTHS} months) to estimate your "
                          "monthly savings capacity.")
        return out
    cap = capacity_info["capacity"]
    out["capacity"] = cap
    if cap <= 0:
        out["verdict"] = "Unrealistic: your recorded history shows no positive monthly savings capacity."
        out["suggestion"] = "Reduce spending or raise income before committing to this goal."
    elif required <= cap * 0.5:
        out["verdict"] = "Comfortably achievable at your typical savings capacity."
    elif required <= cap:
        out["verdict"] = "Achievable, but it needs most of your monthly savings capacity."
    else:
        extra = math.ceil(prog["remaining"] / cap)
        new_deadline = date.fromordinal(today.toordinal() + int(extra * 30.4375))
        reachable = goal["current_savings"] + cap * months
        out["verdict"] = "Unrealistic at your current savings capacity."
        out["suggestion"] = (f"Extend the deadline to about {new_deadline:%Y-%m-%d} "
                             f"({extra} months), or lower the target to about {fmt(reachable)}.")
    return out


def emergency_fund_plan(df, coverage, current_savings):
    months = calc.months_covered(df)
    if months < MIN_CAPACITY_MONTHS:
        return {"error": f"Only {months} month(s) of history; need at least "
                         f"{MIN_CAPACITY_MONTHS} to estimate essential expenses."}
    exp = calc.expenses_only(df)
    ess = exp[exp["category"].isin(ESSENTIAL_CATEGORIES)]
    avg = float(ess["amount"].sum()) / months
    if avg <= 0:
        return {"error": "No essential expenses found in your history."}
    required = avg * coverage
    return {"average_essential": avg, "required": required,
            "current": current_savings, "needed": max(required - current_savings, 0.0)}


# ------------------------------------------------------------------- actions
def ask_date(prompt, default=None):
    while True:
        text = ui.ask_str(prompt, default=default)
        d = parse_date(text)
        if d:
            return d
        print("  Enter a valid date as YYYY-MM-DD.")


def create_goal(data, user_id):
    ui.header("CREATE FINANCIAL GOAL")
    name = ui.ask_str("Goal name (e.g. Laptop, Emergency fund)")
    target = ui.ask_float("Target amount", minimum=0.01)
    current = ui.ask_float("Amount already saved", minimum=0, default=0)
    deadline = ask_date("Target deadline (YYYY-MM-DD)")
    try:
        gid = data.add_goal(user_id, name, target, current, deadline)
        print(f"  Goal saved (ID {gid}).")
    except ValidationError as e:
        print(f"  Not saved: {e}")


def view_goals(data, user_id):
    goals = data.load_goals(user_id)
    if not goals:
        print("\n  You have no goals yet.")
        return
    ui.header("YOUR GOALS")
    rows = []
    for g in goals:
        p = goal_progress(g)
        rows.append((g["goal_id"], g["goal_name"], fmt(g["target_amount"]),
                     fmt(g["current_savings"]), fmt(p["remaining"]),
                     f"{p['percent']:.1f}%", g["deadline"], p["status"]))
    ui.table(["ID", "Goal", "Target", "Saved", "Remaining", "Done", "Deadline", "Status"], rows)


def pick_goal(data, user_id, prompt="Select a goal"):
    goals = data.load_goals(user_id)
    if not goals:
        print("\n  You have no goals yet.")
        return None
    idx = ui.ask_choice(prompt, [f"{g['goal_id']}  {g['goal_name']} "
                                 f"({fmt(g['current_savings'])}/{fmt(g['target_amount'])})"
                                 for g in goals])
    return goals[idx]


def add_contribution(data, user_id):
    g = pick_goal(data, user_id, "Contribute to which goal")
    if not g:
        return
    remaining = g["target_amount"] - g["current_savings"]
    if remaining <= 0:
        print("  This goal is already fully funded.")
        return
    print(f"  Remaining to fund: {fmt(remaining)}")
    amount = ui.ask_float("Contribution amount", minimum=0.01)
    when = ask_date("Contribution date (YYYY-MM-DD)", default=date.today().isoformat())
    try:
        cid = data.add_contribution(user_id, g["goal_id"], amount, when)
        updated = data.get_goal(user_id, g["goal_id"])
        p = goal_progress(updated)
        print(f"  Contribution {cid} recorded. Progress: {p['percent']:.1f}% "
              f"({fmt(updated['current_savings'])} of {fmt(updated['target_amount'])}).")
    except ValidationError as e:
        print(f"  Not saved: {e}")


def contribution_history(data, user_id):
    hist = data.load_contributions(user_id)
    if hist.empty:
        print("\n  No contributions recorded yet.")
        return
    names = {g["goal_id"]: g["goal_name"] for g in data.load_goals(user_id)}
    ui.header("CONTRIBUTION HISTORY")
    ui.table(["ID", "Goal", "Date", "Amount"],
             [(r.contribution_id, names.get(r.goal_id, r.goal_id), r.date,
               fmt(float(r.amount))) for r in hist.itertuples()])


def feasibility_analysis(data, user_id):
    g = pick_goal(data, user_id, "Analyse which goal")
    if not g:
        return
    df = data.get_user_transactions(user_id)
    cap = estimate_capacity(df)
    f = feasibility(g, cap)
    ui.header(f"FEASIBILITY - {g['goal_name']}")
    print(f"  Remaining amount: {fmt(f['remaining'])}")
    if f.get("required") is not None and "months" in f:
        print(f"  Months left: {f['months']}")
        print(f"  Required monthly savings: {fmt(f['required'])}")
    if "capacity" in f:
        print(f"  Estimated monthly capacity: {fmt(f['capacity'])} "
              f"(average of your last {cap['months']} recorded months, up to {cap['last_month']})")
    print(f"\n  {f['verdict']}")
    if f.get("suggestion"):
        print(f"  Suggestion: {f['suggestion']}")


def emergency_fund(data, user_id):
    ui.header("EMERGENCY FUND PLANNER")
    df = data.get_user_transactions(user_id)
    options = [3, 6, 9]
    coverage = options[ui.ask_choice("Months of coverage", [f"{m} months" for m in options])]
    current = sum(g["current_savings"] for g in data.load_goals(user_id)
                  if "emergency" in g["goal_name"].lower())
    plan = emergency_fund_plan(df, coverage, current)
    if "error" in plan:
        print(f"\n  {plan['error']}")
        return
    print(f"\n  Average monthly essential expenses ({', '.join(ESSENTIAL_CATEGORIES)}): "
          f"{fmt(plan['average_essential'])}")
    print(f"  Required emergency fund ({coverage} months): {fmt(plan['required'])}")
    print(f"  Current emergency savings (goals named 'emergency'): {fmt(plan['current'])}")
    print(f"  Amount still needed: {fmt(plan['needed'])}")


def goal_studio(data, user_id):
    actions = [("Create a goal", create_goal), ("View goals & progress", view_goals),
               ("Add a contribution", add_contribution),
               ("Contribution history", contribution_history),
               ("Goal feasibility analysis", feasibility_analysis),
               ("Emergency fund planner", emergency_fund)]
    while True:
        ui.header(f"FINANCIAL GOAL STUDIO  (user {user_id})")
        for i, (name, _) in enumerate(actions, 1):
            print(f"  {i}. {name}")
        print("  0. Back")
        choice = ui.ask_int("Choose", 0, len(actions))
        if choice == 0:
            return
        actions[choice - 1][1](data, user_id)
