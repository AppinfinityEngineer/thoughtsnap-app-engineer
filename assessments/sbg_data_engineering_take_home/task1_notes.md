# Task 1 data quality approach

Run the complete code in task1_dq_cell.py as one notebook cell after loading and
profiling. It uses the existing datasets dictionary, Pandas import, and OUTPUT_DIR.

The cell checks missing values, duplicate business keys, all four foreign key
relationships, dates, allowed categories, numeric ranges, policy date order,
amount outliers, and customer history consistency. It produces one concise
data_quality_report.csv containing dataset, rule, severity, affected record
count, and example identifiers.

The 172-line cell has four sections: CONFIG, HELPERS, CHECKS, and RUN.
Configuration lists the record keys, date columns, numeric bounds, relationships,
allowed values, and amount columns to inspect for outliers. Three small helpers
identify missing values, parse dates, and add findings to the report. The checks
are direct, followed by report creation, CSV export, and display.

## Assumptions

- All supplied fields are expected to be populated for this exercise. Nulls and
  whitespace-only strings are reported as missing.
- Motor is retained from the supplied CSV. The Word brief calls this product Car.
- Premiums and claim amounts must be finite and non-negative. Discount and
  commission percentages must also be at most 100.
- Policy end dates must not precede start dates.
- Customer history uses start-inclusive, end-exclusive windows. Versions are
  identified by customer_id and record_start_date. Multiple current records,
  overlapping or invalid windows, and inconsistent current flags are reported.
- Current customer versions use 9999-12-31 as their end date. Python dates support
  this value without replacing it or treating it as a malformed date.
- Outliers are warnings based on 1.5 times the interquartile range. At least four
  usable values are required. The baseline excludes missing keys, exact duplicate
  copies, conflicting keys, negative values, and non-finite amounts.
- The cell validates working copies; the original datasets and source variables
  are preserved. No records are removed from the original inputs.

The supplied data produces 10 findings. The earlier eleventh finding, matching
quotes to multiple customer versions, is deferred to the temporal join in Task 2.
The broader execution audit and additional chronology checks have been removed.

Different findings can affect the same record. A duplicate key with two copies
has two affected rows; that is not the number of rows to delete.

## Natural explanation

I checked for missing values and duplicate keys, then checked that the related
records existed and that dates, categories, and amounts followed the expected
rules. I checked customer history separately because overlapping versions or
multiple current records can make joins ambiguous. Each issue goes into the same
short report with its affected rows and examples. Unusual amounts are warnings
for review, and the raw data stays unchanged.

Seven focused tests verify the source findings, invalid inputs, historical date
boundaries, overlapping windows, outliers, empty tables, and repeatability.
