"""Generate a SYNTHETIC test dataset with the same schema as the real one.
Usage: python tools/generate_sample_data.py [--force]
Refuses to overwrite an existing non-empty dataset unless --force is given."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402

rng = np.random.default_rng(42)
MEAN = {"Food": 1500, "Groceries": 3000, "Utilities": 2500, "Transport": 1200,
        "Shopping": 3500, "Healthcare": 2500, "Education": 6000,
        "Entertainment": 1500, "Travel": 8000}
WEIGHT = {"Food": .22, "Groceries": .17, "Rent": .09, "Utilities": .10,
          "Transport": .13, "Shopping": .10, "Healthcare": .05,
          "Education": .04, "Entertainment": .07, "Travel": .03}


def main(force=False):
    path = config.MASTER_DATA
    if path.exists() and path.stat().st_size > 0 and not force:
        print(f"{path} already has data. Use --force to overwrite.")
        return
    months = pd.period_range("2021-01", "2024-12", freq="M")
    cats, probs = list(WEIGHT), np.array(list(WEIGHT.values()))
    probs = probs / probs.sum()
    rows, n = [], 0
    for u in range(1, 151):
        uid = f"U{u:03d}"
        base = float(np.clip(rng.lognormal(10.7, 0.4), 20000, 150000))
        scale = (base / 45000) ** 0.5 * 2
        rent = round(base * rng.uniform(0.18, 0.3), -2)
        city = rng.choice(config.CITIES)
        pay_w = rng.dirichlet([2, 4, 2, 2])
        total = int(rng.normal(90, 8))
        n_inc = int(total * 0.22)
        for _ in range(n_inc):
            m = months[rng.integers(len(months))]
            cat = rng.choice(config.INCOME_CATEGORIES, p=[.7, .2, .1])
            amt = base * {"Salary": 1, "Freelance": .35, "Investment": .15}[cat] \
                * rng.uniform(.9, 1.1)
            rows.append((uid, m, cat, "income", amt))
        for _ in range(total - n_inc):
            m = months[rng.integers(len(months))]
            cat = rng.choice(cats, p=probs)
            if cat == "Rent":
                amt = rent
            else:
                amt = rng.lognormal(np.log(MEAN[cat] * scale), 0.4)
                if rng.random() < 0.012:
                    amt *= rng.uniform(4, 6)
            rows.append((uid, m, cat, "expense", amt))
        # attach dates, payment, city
        user_rows = rows[-total:]
        del rows[-total:]
        for uid_, m, cat, typ, amt in user_rows:
            day = int(rng.integers(1, min(28, m.days_in_month) + 1))
            n += 1
            rows.append({
                "transaction_id": f"T{n:06d}", "original_transaction_id": f"ORIG{n:06d}",
                "user_id": uid_, "date": f"{m.year}-{m.month:02d}-{day:02d}",
                "transaction_type": typ, "category": cat, "amount": round(float(amt), 2),
                "payment_mode": rng.choice(config.PAYMENT_MODES, p=pay_w),
                "location": city if rng.random() < .8 else rng.choice(config.CITIES)})
    df = pd.DataFrame(rows)[config.TRANSACTION_COLUMNS]
    df = df.sort_values(["date", "transaction_id"])
    df.to_csv(path, index=False)
    print(f"Wrote {len(df):,} synthetic rows for {df.user_id.nunique()} users to {path}")


if __name__ == "__main__":
    main("--force" in sys.argv)
