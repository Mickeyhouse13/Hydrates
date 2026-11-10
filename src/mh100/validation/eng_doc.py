"""Small Markdown builder used by the engineering report generators (keeps every calculation block in the same fixed structure)."""
from __future__ import annotations

CLASSES = ("LITERATURE-VERIFIED", "MANUFACTURER-SPECIFIED", "ANALYTICALLY-CALCULATED", "NUMERICALLY-SIMULATED", "ASSUMED", "EXPERIMENTALLY-UNVALIDATED")


def g(x, n=4):
    """General number format with n significant figures."""
    if isinstance(x, str):
        return x
    return f"{x:.{n}g}"


def e(x, n=3):
    return f"{x:.{n}e}"


class Doc:
    def __init__(self):
        self.lines: list[str] = []

    def h(self, level, text):
        self.lines += ["", "#" * level + " " + text, ""]

    def p(self, text=""):
        self.lines += [text, ""]

    def bullets(self, items):
        self.lines += [f"- {i}" for i in items] + [""]

    def table(self, headers, rows):
        self.lines.append("| " + " | ".join(str(h) for h in headers) + " |")
        self.lines.append("|" + "|".join("---" for _ in headers) + "|")
        for r in rows:
            self.lines.append("| " + " | ".join(str(c) for c in r) + " |")
        self.lines.append("")

    def code(self, text):
        self.lines += ["```", text.rstrip("\n"), "```", ""]

    def calc(self, title, classes, equation, reference, assumptions, variables, substitution, result, sensitivity, comparison, consequence):
        """One calculation, always the same ten items. `variables`: list of (symbol, meaning, SI unit); `substitution`: list of lines (step-by-step)."""
        bad = [c for c in classes if c not in CLASSES]
        if bad:
            raise ValueError(f"unknown classification {bad}")
        self.h(3, title)
        self.p("**Classification:** " + " · ".join(classes))
        self.p("**Governing equation**")
        self.code(equation)
        self.p("**Reference:** " + reference)
        self.p("**Physical assumptions:** " + assumptions)
        self.p("**Variables**")
        self.table(["symbol", "meaning", "SI unit"], variables)
        self.p("**Substitution and derivation**")
        self.code("\n".join(substitution))
        self.p("**Result:** " + result)
        self.p("**Sensitivity and uncertainty:** " + sensitivity)
        self.p("**Comparison with published experiment:** " + comparison)
        self.p("**Consequence for the reactor:** " + consequence)

    def text(self):
        return "\n".join(self.lines).rstrip() + "\n"
