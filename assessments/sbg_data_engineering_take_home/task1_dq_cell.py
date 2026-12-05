from datetime import date
from itertools import combinations

# CONFIG
record_keys = {
    "quotes": ["quote_id"],
    "sales": ["sale_id"],
    "policies": ["policy_id"],
    "claims": ["claim_id"],
    "customer_history": ["customer_id", "record_start_date"],
}
date_columns = {
    "quotes": ["quote_date"],
    "sales": ["sale_date"],
    "policies": ["policy_start_date", "policy_end_date"],
    "claims": ["claim_date"],
    "customer_history": ["record_start_date", "record_end_date"],
}
numeric_rules = [
    ("quotes", "quoted_premium", None),
    ("sales", "discount_percent", 100),
    ("sales", "commission_rate", 100),
    ("claims", "claim_amount", None),
]
relationships = [
    ("quotes", "customer_id", "customer_history"),
    ("sales", "quote_id", "quotes"),
    ("policies", "sale_id", "sales"),
    ("claims", "policy_id", "policies"),
]
# Motor is retained from the CSV; the brief calls this product Car.
allowed_values = [
    ("quotes", "channel", {"Direct", "Web", "Aggregator"}),
    ("quotes", "product_type", {"Motor", "Van", "Home"}),
    ("policies", "policy_status", {"Active", "Cancelled", "Expired"}),
    ("claims", "claim_status", {"Open", "Closed"}),
    ("customer_history", "current_flag", {"Y", "N"}),
]
outlier_columns = [("quotes", "quoted_premium"), ("claims", "claim_amount")]


# HELPERS
def is_missing(values):
    return values.astype("string").str.strip().fillna("").eq("")


def parse_date(value):
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError:
        return None


def add_issue(name, rule, rows, severity="error"):
    if not rows.empty:
        examples = rows[record_keys[name]].astype("string").drop_duplicates()
        issues.append({
            "dataset": name,
            "rule": rule,
            "severity": severity,
            "affected_record_count": len(rows),
            "example_ids": examples.head(5).to_dict("records"),
        })


# CHECKS
tables = {
    name: table.mask(table.apply(is_missing)).reset_index(drop=True)
    for name, table in datasets.items()
}
issues = []

# Missing values and duplicates.
for name, table in tables.items():
    for column in table.columns:
        add_issue(name, f"Missing {column}", table.loc[table[column].isna()])

    rows = table.dropna(subset=record_keys[name])
    add_issue(name, "Duplicate business key",
              rows.loc[rows.duplicated(record_keys[name], keep=False)])

# References.
for child, column, parent in relationships:
    table = tables[child]
    invalid = table[column].notna() & ~table[column].isin(tables[parent][column])
    add_issue(child, f"Unknown {column}", table.loc[invalid])

# Dates, categories, and business rules.
for name, columns in date_columns.items():
    table = tables[name]
    for column in columns:
        parsed = table[column].map(parse_date)
        invalid = table[column].notna() & parsed.isna()
        add_issue(name, f"Invalid {column}", table.loc[invalid])
        table[column] = parsed

for name, column, allowed in allowed_values:
    table = tables[name]
    invalid = table[column].notna() & ~table[column].isin(allowed)
    add_issue(name, f"Invalid {column}", table.loc[invalid])

# All amounts must be finite and non-negative; percentages have an upper limit.
for name, column, maximum in numeric_rules:
    table = tables[name]
    values = pd.to_numeric(table[column], errors="coerce")
    valid = values.notna() & values.ge(0) & values.lt(float("inf"))
    if maximum is not None:
        valid &= values.le(maximum)
    add_issue(name, f"Invalid {column}", table.loc[table[column].notna() & ~valid])

policy_rows = tables["policies"].dropna(
    subset=["policy_start_date", "policy_end_date"]
)
add_issue("policies", "Policy ends before it starts", policy_rows.loc[
    policy_rows["policy_end_date"] < policy_rows["policy_start_date"]
])

# SCD2: customer windows include their start date and exclude their end date.
history = tables["customer_history"]
periods = history.dropna(subset=["record_start_date", "record_end_date"])
invalid = periods["record_end_date"] <= periods["record_start_date"]
add_issue("customer_history", "Invalid customer date window", periods.loc[invalid])

current = history.loc[history["current_flag"].eq("Y")].dropna(
    subset=["customer_id"]
)
add_issue("customer_history", "Multiple current records", current.loc[
    current.duplicated("customer_id", keep=False)
])

known = history.loc[
    history["record_end_date"].notna() & history["current_flag"].isin(["Y", "N"])
]
inconsistent = known["current_flag"].eq("Y") != known["record_end_date"].eq(date.max)
add_issue("customer_history", "Current flag disagrees with end date",
          known.loc[inconsistent])

periods = periods.loc[~invalid].dropna(subset=["customer_id"])
overlapping = set()
for _, customer in periods.groupby("customer_id"):
    for first, second in combinations(customer.itertuples(), 2):
        if (
            first.record_start_date < second.record_end_date
            and second.record_start_date < first.record_end_date
        ):
            overlapping.update([first.Index, second.Index])
add_issue("customer_history", "Overlapping customer windows",
          periods.loc[sorted(overlapping)])

# Outliers: flag for review using 1.5 times the interquartile range.
for name, column in outlier_columns:
    rows = tables[name].dropna(subset=record_keys[name]).drop_duplicates()
    rows = rows.loc[~rows.duplicated(record_keys[name], keep=False)]
    values = pd.to_numeric(rows[column], errors="coerce")
    values = values.loc[values.ge(0) & values.lt(float("inf"))]
    if len(values) >= 4:
        lower_quartile, upper_quartile = values.quantile([0.25, 0.75])
        spread = upper_quartile - lower_quartile
        outliers = values.loc[
            (values < lower_quartile - 1.5 * spread) |
            (values > upper_quartile + 1.5 * spread)
        ]
        add_issue(name, f"Potential {column} outlier", rows.loc[outliers.index],
                  severity="warning")


# RUN
dq_report = pd.DataFrame(issues, columns=[
    "dataset", "rule", "severity", "affected_record_count", "example_ids"
])
dq_report.to_csv(OUTPUT_DIR / "data_quality_report.csv", index=False)
display(dq_report)
