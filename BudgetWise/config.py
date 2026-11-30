from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
MODEL_DIR = BASE_DIR / "models" / "saved"

# --- Storage files -----------------------------------------------------------
MASTER_DATA = DATA_DIR / "budgetwise_finance_dataset_final.csv"   # read-only original
TRANSACTIONS_FILE = DATA_DIR / "app_transactions.csv"
DELETED_FILE = DATA_DIR / "deleted_transactions.csv"
BUDGETS_FILE = DATA_DIR / "monthly_budgets.csv"
GOALS_FILE = DATA_DIR / "financial_goals.csv"
SAVINGS_FILE = DATA_DIR / "savings_history.csv"
FORECAST_FILE = DATA_DIR / "forecast_history.csv"

CURRENCY = "Rs."
DATE_FORMAT = "%Y-%m-%d"

# --- Shared categories (EDIT THESE so they match your real dataset exactly) --
INCOME_CATEGORIES = ["Salary", "Freelance", "Investment"]
EXPENSE_CATEGORIES = [
    "Food", "Groceries", "Rent", "Utilities", "Transport",
    "Shopping", "Healthcare", "Education", "Entertainment", "Travel",
]
ALL_CATEGORIES = INCOME_CATEGORIES + EXPENSE_CATEGORIES          # 13 categories
PAYMENT_MODES = ["Cash", "UPI", "Credit Card", "Debit Card"]
CITIES = [
    "Lahore", "Karachi", "Islamabad", "Rawalpindi", "Faisalabad",
    "Multan", "Peshawar", "Quetta", "Sialkot", "Gujranwala",
]
TRANSACTION_TYPES = ["income", "expense"]

# Essential spending (budget optimizer + emergency fund) and fixed recurring payments
ESSENTIAL_CATEGORIES = ["Rent", "Utilities", "Groceries", "Healthcare", "Transport"]
RECURRING_CATEGORIES = ["Rent", "Utilities"]

# --- Thresholds ----------------------------------------------------------------
MIN_IQR_OBSERVATIONS = 8          # per category
MIN_IF_RECORDS = 30               # Isolation Forest, per user
IF_CONTAMINATION = 0.03
RECURRING_MIN_REPEATS = 3         # same amount repeated this often = recurring payment
SMALL_PURCHASE_PERCENTILE = 25    # "small" = at or below this percentile of the user's expenses
SMALL_PURCHASE_MIN_COUNT = 5      # repeated = at least this many small purchases in a category
SIGNIFICANT_CHANGE_PCT = 20
MIN_CAPACITY_MONTHS = 3
MIN_FORECAST_MONTHS = 12
MAX_FORECAST_HORIZON = 3

# --- File schemas ----------------------------------------------------------------
TRANSACTION_COLUMNS = [
    "transaction_id", "original_transaction_id", "user_id", "date",
    "transaction_type", "category", "amount", "payment_mode", "location",
]
DELETED_COLUMNS = ["transaction_id", "user_id", "deleted_at"]
BUDGET_COLUMNS = ["budget_id", "user_id", "month", "income", "savings",
                  "category", "allocated_amount", "created_at"]
GOAL_COLUMNS = ["goal_id", "user_id", "goal_name", "target_amount",
                "current_savings", "deadline", "created_at"]
SAVINGS_COLUMNS = ["contribution_id", "goal_id", "user_id", "date", "amount"]
FORECAST_COLUMNS = ["forecast_id", "user_id", "prediction_date", "forecast_month",
                    "predicted_expenses", "income", "income_source",
                    "estimated_balance", "model_name", "actual_expenses",
                    "prediction_error"]

FILE_SCHEMAS = {
    TRANSACTIONS_FILE: TRANSACTION_COLUMNS,
    DELETED_FILE: DELETED_COLUMNS,
    BUDGETS_FILE: BUDGET_COLUMNS,
    GOALS_FILE: GOAL_COLUMNS,
    SAVINGS_FILE: SAVINGS_COLUMNS,
    FORECAST_FILE: FORECAST_COLUMNS,
}

for folder in (DATA_DIR, MODEL_DIR):
    folder.mkdir(parents=True, exist_ok=True)

# Create missing OR empty (0-byte) storage files with correct headers.
for file_path, columns in FILE_SCHEMAS.items():
    if not file_path.exists() or file_path.stat().st_size == 0:
        file_path.write_text(",".join(columns) + "\n", encoding="utf-8")
