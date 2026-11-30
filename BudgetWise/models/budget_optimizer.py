"""Genetic Algorithm budget optimizer (pure NumPy, no extra dependencies).

Essential categories are fixed at their historical monthly average, the savings
target is reserved first, and the GA distributes the remaining pool across
discretionary categories (plus optional extra savings) using a fitness function
that rewards staying close to historical spending, respects user priorities and
rewards extra savings. Infeasible targets are reported, never faked.
"""
import numpy as np

from config import ESSENTIAL_CATEGORIES, EXPENSE_CATEGORIES
from utils.validators import validate_budget


def _repair(genes, pool):
    genes = np.clip(genes, 0, None)
    total = genes.sum()
    if total > pool and total > 0:
        genes = genes * (pool / total)
    return genes


def optimize_budget(income, history, savings_target, essential=None, priorities=None,
                    month="2000-01", generations=150, pop_size=80, seed=42):
    """history: {category: average monthly spend}. priorities: {category: weight>=1}."""
    essential = list(essential if essential is not None else ESSENTIAL_CATEGORIES)
    priorities = priorities or {}
    if income is None or income <= 0:
        return {"feasible": False, "reason": "Monthly income must be greater than zero."}
    if savings_target < 0:
        return {"feasible": False, "reason": "Savings target cannot be negative."}
    if not history or sum(history.values()) <= 0:
        return {"feasible": False,
                "reason": "No spending history available to base an optimization on."}

    hist = {c: float(history.get(c, 0.0)) for c in EXPENSE_CATEGORIES}
    essential_alloc = {c: hist[c] for c in EXPENSE_CATEGORIES if c in essential}
    essential_total = sum(essential_alloc.values())
    if essential_total + savings_target > income:
        return {"feasible": False, "essential_total": essential_total,
                "shortfall": essential_total + savings_target - income,
                "reason": (f"Essential spending ({essential_total:,.0f}) plus the savings "
                           f"target ({savings_target:,.0f}) exceeds income ({income:,.0f}) "
                           f"by {essential_total + savings_target - income:,.0f}. "
                           "Lower the savings target or review essential costs.")}

    disc = [c for c in EXPENSE_CATEGORIES if c not in essential]
    pool = income - essential_total - savings_target
    h = np.array([hist[c] for c in disc])
    w = np.array([float(priorities.get(c, 1.0)) for c in disc])
    eps = max(1.0, 0.01 * income)
    rng = np.random.default_rng(seed)

    def fitness(ind):
        g, extra = ind[:-1], ind[-1]
        under = np.clip(h - g, 0, None) / (h + eps)
        over = np.clip(g - h, 0, None) / (h + eps)
        dev = (w * (under + 0.3 * over)).sum() / w.sum() if len(w) else 0.0
        bonus = extra / pool if pool > 0 else 0.0
        unalloc = (pool - g.sum() - extra) / pool if pool > 0 else 0.0
        return 1.0 - dev + 0.5 * bonus - 0.1 * max(unalloc, 0.0)

    n = len(disc) + 1
    if pool <= 0 or not disc:
        best = np.zeros(n)
        curve = []
    else:
        pop = np.empty((pop_size, n))
        for i in range(pop_size):
            pop[i, :-1] = h * rng.uniform(0.5, 1.2, len(disc))
            pop[i, -1] = rng.uniform(0, 0.3) * pool
            pop[i] = _repair(pop[i], pool)
        curve = []
        for _ in range(generations):
            fit = np.array([fitness(p) for p in pop])
            curve.append(float(fit.max()))
            order = np.argsort(fit)[::-1]
            new = [pop[order[0]].copy(), pop[order[1]].copy()]       # elitism
            while len(new) < pop_size:
                parents = []
                for _p in range(2):                                    # tournament
                    cand = rng.integers(0, pop_size, 3)
                    parents.append(pop[cand[np.argmax(fit[cand])]])
                mask = rng.random(n) < 0.5                             # uniform crossover
                child = np.where(mask, parents[0], parents[1]).astype(float)
                mut = rng.random(n) < 0.2                              # mutation
                child[mut] += rng.normal(0, 0.1 * pool, mut.sum())
                new.append(_repair(child, pool))
            pop = np.array(new)
        fit = np.array([fitness(p) for p in pop])
        best = pop[int(np.argmax(fit))]

    allocations = dict(essential_alloc)
    for c, v in zip(disc, best[:-1]):
        allocations[c] = float(np.floor(v))
    allocations = {c: float(np.floor(allocations.get(c, 0.0))) for c in EXPENSE_CATEGORIES}
    savings = float(np.floor(savings_target + best[-1]))
    total = sum(allocations.values()) + savings
    unallocated = float(income - total)
    errors = validate_budget(income, allocations, savings, month)
    if errors:
        return {"feasible": False, "reason": "Optimizer produced an invalid budget: "
                + "; ".join(errors)}
    score = float(fitness(np.append(np.array([allocations[c] for c in disc]),
                                    savings - savings_target))) if disc else 1.0
    explanation = [
        f"Essential categories ({', '.join(essential_alloc)}) are kept at their "
        f"historical average ({essential_total:,.0f}).",
        f"Savings target of {savings_target:,.0f} is reserved first"
        + (f"; {savings - savings_target:,.0f} extra was added to savings." if
           savings > savings_target else "."),
        f"{pool:,.0f} remained for discretionary categories.",
    ]
    for c in disc:
        diff = allocations[c] - hist[c]
        if hist[c] > 0 and abs(diff) >= 0.05 * hist[c]:
            tag = " (priority)" if priorities.get(c, 1) > 1 else ""
            explanation.append(
                f"{c}{tag}: {allocations[c]:,.0f} vs historical {hist[c]:,.0f} "
                f"({'+' if diff > 0 else ''}{diff:,.0f}).")
    return {"feasible": True, "allocations": allocations, "essential_total": essential_total,
            "savings": savings, "unallocated": unallocated, "fitness": score,
            "explanation": explanation, "history_curve": curve}
