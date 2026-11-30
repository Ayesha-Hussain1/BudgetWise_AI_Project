from utils.data_handler import DataHandler

from modules.dashboard import launch_dashboard
from modules.budget_architect import budget_architect
from modules.goal_studio import goal_studio
from modules.expense_detective import expense_detective
from modules.financial_forecast import financial_forecast


def select_user(data):
    users = data.get_available_users()

    if not users:
        raise ValueError("No users found in the transaction dataset.")

    print("\nAVAILABLE USERS")
    print("-" * 35)

    for index, user in enumerate(users, start=1):
        print(f"{index}. {user}")

    while True:
        choice = input(
            "\nEnter user number or user ID: "
        ).strip()

        if choice.isdigit():
            number = int(choice)

            if 1 <= number <= len(users):
                return users[number - 1]

        if choice in users:
            return choice

        print("Invalid user selection. Try again.")


def main():
    print("=" * 55)
    print("                 BUDGETWISE")
    print("         AI-POWERED PERSONAL FINANCE MANAGER")
    print("=" * 55)

    try:
        data = DataHandler()
        print(
            f"\nLoaded {len(data.load_all_transactions()):,} transactions."
        )

        for warning in data.warnings:
            print(f"  Warning: {warning}")

        user_id = select_user(data)
        print(f"\nWelcome! Selected user: {user_id}")

    except Exception as error:
        print(f"\nApplication startup failed: {error}")
        input("\nPress Enter to close.")
        return

    while True:
        print("\n" + "=" * 55)
        print("                  MAIN MENU")
        print("=" * 55)
        print("1. Financial Command Center (GUI)")
        print("2. Smart Budget Architect")
        print("3. Financial Goal Studio")
        print("4. Expense Detective")
        print("5. Financial Forecast & Early Warning")
        print("6. Change User")
        print("7. Refresh Transaction Data")
        print("0. Exit")
        print("=" * 55)

        choice = input("Select a module: ").strip()

        try:
            if choice == "1":
                user_id = launch_dashboard(data, user_id) or user_id

            elif choice == "2":
                budget_architect(data, user_id)

            elif choice == "3":
                goal_studio(data, user_id)

            elif choice == "4":
                expense_detective(data, user_id)

            elif choice == "5":
                financial_forecast(data, user_id)

            elif choice == "6":
                user_id = select_user(data)
                print(f"Switched to user {user_id}.")

            elif choice == "7":
                data.refresh()
                print("Transaction data refreshed.")

                if user_id not in data.get_available_users():
                    print("The selected user is no longer available.")
                    user_id = select_user(data)

            elif choice == "0":
                print("\nThank you for using BudgetWise!")
                break

            else:
                print("Invalid selection. Choose 0–7.")

        except Exception as error:
            print(f"\nModule error: {error}")
            print("The application is still running. You can return to the menu.")

        input("\nPress Enter to return to the main menu.")


if __name__ == "__main__":
    main()