# BudgetWise

## Setup
1. `pip install -r requirements.txt`  (Tkinter ships with Python; on Linux: `sudo apt install python3-tk`)
2. Put your real `budgetwise_finance_dataset_final.csv` in `data/`.
   No dataset yet? Run `python tools/generate_sample_data.py` for SYNTHETIC test data
   (it refuses to overwrite an existing non-empty file).
3. `python main.py`

## Before you run on your real dataset
Open `config.py` and make sure `INCOME_CATEGORIES`, `EXPENSE_CATEGORIES`,
`PAYMENT_MODES` and `ESSENTIAL_CATEGORIES` match your CSV exactly. The app prints a
warning at startup if the dataset contains categories/payment methods it doesn't know.

## Storage (data/)
- `budgetwise_finance_dataset_final.csv` - original dataset, never written to
- `app_transactions.csv`, `deleted_transactions.csv` - app additions / deletions
- `monthly_budgets.csv` (one row per category; one budget per user per month)
- `financial_goals.csv`, `savings_history.csv`, `forecast_history.csv`
Missing or empty files are created with headers on startup.

## Notes
- Editing a transaction from the original dataset stores a corrected copy as an app
  transaction (`APP######`, with `original_transaction_id` set) and marks the old row deleted.
- The dashboard's module buttons hide the window, run the console module in the terminal,
  then return to the dashboard with the same user. The main menu can also open modules directly.
- Genetic Algorithm is implemented with NumPy (no `deap` needed).
