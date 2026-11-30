# BudgetWise_AI_Project
BudgetWise is a Python-based AI personal finance manager featuring Genetic Algorithm budget optimisation, Random Forest expense forecasting, savings goal tracking, IQR-based anomaly detection, and an interactive financial dashboard to help users make smarter financial decisions.


# BudgetWise

BudgetWise is a personal finance application built in Python that helps turn raw spending records into clear financial decisions. Instead of working as separate scripts, five modules connect through a single entry point (`main.py`) and a shared `DataHandler` layer over one transaction dataset.

## Features and Modules

* **Financial Command Center (`modules/dashboard.py`):** A Tkinter and Matplotlib dashboard with summary cards, four visual charts, and a filterable transaction table where you can add, edit, or delete records.
* **Smart Budget Architect (`modules/budget_architect.py`):** Uses a Genetic Algorithm (`models/budget_optimizer.py`) to distribute discretionary income and extra savings while keeping essential expenses fixed and respecting your savings target. Also includes an in-memory What-If Decision Lab.
* **Goal Studio (`modules/goal_studio.py`):** Tracks savings goals, checks if a goal is realistic based on your historical savings capacity, and calculates 3-, 6-, or 9-month emergency funds.
* **Expense Detective (`modules/expense_detective.py`):** Uses the statistical Interquartile Range (IQR) rule (`models/anomaly_detector.py`) and pandas summaries to flag unusual category expenses, analyze spending trends, track frequent small purchases, and compare monthly totals.
* **Forecast & Early Warning (`modules/financial_forecast.py`):** Uses Random Forest Regression (`models/expense_predictor.py`) to predict 1 to 3 months of upcoming expenses, compares accuracy against simple averages, and raises warnings for high spending or savings shortfalls.

## Dataset and Results

The system was tested on a cleaned dataset (`budgetwise_finance_dataset_final.csv`) containing 13,540 transactions across 150 users from 2021 to 2024:
* **Budget Optimization:** The Genetic Algorithm generated valid budgets with zero income violations for all 137 feasible users, while a simple historical-average baseline overspent income for 63 of them.
* **Expense Forecasting:** Random Forest Regression achieved a lower average Mean Absolute Error (Rs. 10,267) than both the 3-month average baseline (Rs. 10,891) and previous-month baseline (Rs. 13,361).
* **Anomaly Detection:** The IQR detector flagged 330 unusual expense transactions (2.9% of expenses) across 117 users with plain-language explanations.

## Folder Layout

* `main.py` — Main menu and starting point for the application.
* `config.py` — Defines expense categories, payment modes, and essential spending rules.
* `data/` — Holds the read-only base dataset and CSV files for budgets, goals, savings, and app transactions.
* `models/` — Contains the Genetic Algorithm, Random Forest forecaster, and IQR anomaly detector.
* `modules/` — Contains the GUI dashboard and console interfaces for all five modules.
* `tools/` — Includes `generate_sample_data.py` for creating sample records.
* `utils/` — Houses `data_handler.py`, input validators, and helper calculation functions.

## How to Run

1. Clone this repository and open the project folder:
   ```bash
   git clone https://github.com
   cd BudgetWise_AI_Project/BudgetWise
   ```

2. Install the required libraries:
   ```bash
   pip install -r requirements.txt
   ```

3. Start the application:
   ```bash
   python main.py
   ```

## Notes and Limitations

* This project was developed as a 5th-semester BS Computer Science course project at Kinnaird College for Women University, Lahore.
* Data is stored locally in CSV files without encryption or user authentication, so it is meant for academic demonstration rather than live banking data.
* Forecasts and budget suggestions are decision-support estimates and should be reviewed before saving.


