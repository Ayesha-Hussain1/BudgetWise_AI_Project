"""Small helpers for the console-based modules."""
import math


def header(title):
    print("\n" + "=" * 60)
    print(f"  {title}")
    print("=" * 60)


def ask_str(prompt, default=None, allow_empty=False):
    suffix = f" [{default}]" if default not in (None, "") else ""
    while True:
        value = input(f"{prompt}{suffix}: ").strip()
        if not value and default is not None:
            return str(default)
        if value or allow_empty:
            return value
        print("  This field cannot be empty.")


def ask_float(prompt, minimum=None, default=None):
    suffix = f" [{default:g}]" if default is not None else ""
    while True:
        raw = input(f"{prompt}{suffix}: ").strip().replace(",", "")
        if not raw and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("  Enter a valid number.")
            continue
        if not math.isfinite(value):
            print("  Number must be finite.")
            continue
        if minimum is not None and value < minimum:
            print(f"  Value must be at least {minimum:g}.")
            continue
        return value


def ask_int(prompt, minimum, maximum, default=None):
    suffix = f" [{default}]" if default is not None else ""
    while True:
        raw = input(f"{prompt}{suffix}: ").strip()
        if not raw and default is not None:
            return default
        if raw.lstrip("-").isdigit() and minimum <= int(raw) <= maximum:
            return int(raw)
        print(f"  Enter a whole number between {minimum} and {maximum}.")


def ask_choice(prompt, options):
    """Show a numbered list; return the 0-based index chosen."""
    for i, option in enumerate(options, start=1):
        print(f"  {i}. {option}")
    return ask_int(prompt, 1, len(options)) - 1


def confirm(prompt):
    while True:
        answer = input(f"{prompt} (y/n): ").strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False


def table(headers, rows):
    rows = [[str(c) for c in r] for r in rows]
    widths = [max([len(str(h))] + [len(r[i]) for r in rows])
              for i, h in enumerate(headers)]
    line = "  ".join(str(h).ljust(w) for h, w in zip(headers, widths))
    print(line)
    print("-" * len(line))
    for r in rows:
        print("  ".join(c.ljust(w) for c, w in zip(r, widths)))
