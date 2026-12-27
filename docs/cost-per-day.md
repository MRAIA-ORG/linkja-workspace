# Cost per day worksheet

Use this sheet to calculate what linkja costs your network for each day. Write your own quantities and rates in it.

- The [roadmap](roadmap.md) gives the parts of the cost under "Cost per day".
- The [glossary](../GLOSSARY.md) defines **Site** and **Aggregator**.
- The [CSV template](cost-per-day.csv) has the same rows as the tables below.

## Before you start

- Select one currency. Use it for all rows.
- `site_count` multiplies the setup hours and the run hours that you write for one Site.
- The rate for Site staff is one rate: the network average across Sites.
- One-time costs divide by `3 * 365`, which spreads them over 3 years.

## How to use the sheet

1. Write your values in the Quantity column and the Rate or Cost column.
2. Some rows need no value. The text below each table identifies those cells.
3. Calculate each Result with the formula in its row. Go from the top table to the bottom table.
4. Do not round a Result before you use it in a subsequent row.
5. Read your cost per day in the Result cell of `total_cost_each_day`.

In a formula, `quantity_input` is the Quantity cell of the same row. `rate_or_cost_input` is the Rate or Cost cell of the same row. An item ID is the Result of that row.

The CSV template holds each formula as plain text. A spreadsheet does not calculate it. Calculate each value, then write it in `result_output`.

## Network inputs

| Item ID | Label | Unit | Quantity | Rate or Cost | Formula | Result |
|---|---|---|---|---|---|---|
| `site_count` | Number of sites in the network | `sites` | | | `Copy quantity_input` | |
| `runs_each_year` | Linkage runs each year | `runs` | | | `Copy quantity_input` | |

What to write:

- `site_count`: Quantity is the number of Sites in the network. Keep the Rate or Cost cell empty.
- `runs_each_year`: Quantity is the number of linkage runs each year. Keep the Rate or Cost cell empty.

## One-time costs

| Item ID | Label | Unit | Quantity | Rate or Cost | Formula | Result |
|---|---|---|---|---|---|---|
| `onetime_steps_1_to_6` | Work for roadmap steps 1 to 6 | `hours` | | | `Compute quantity_input * rate_or_cost_input` | |
| `onetime_privacy_review` | Privacy review in roadmap step 7 | `hours_or_reviews` | | | `Compute quantity_input * rate_or_cost_input` | |
| `onetime_site_setup` | Setup at each site | `hours_each_site` | | | `Compute quantity_input * rate_or_cost_input * site_count` | |
| `onetime_each_day` | One-time cost spread across 3 years | `currency_each_day` | | | `Compute (onetime_steps_1_to_6 + onetime_privacy_review + onetime_site_setup) / (3 * 365)` | |

What to write:

- `onetime_steps_1_to_6`: the total hours and the hourly rate. For a flat quote, write 1 as Quantity and the quote as Rate or Cost.
- `onetime_privacy_review`: the hours and the hourly rate. For a flat fee, write 1 as Quantity and the fee as Rate or Cost.
- `onetime_site_setup`: the setup hours at one Site and the average hourly rate of Site staff across Sites.
- `onetime_each_day`: Keep the Quantity cell and the Rate or Cost cell empty.

## Yearly fixed costs

| Item ID | Label | Unit | Quantity | Rate or Cost | Formula | Result |
|---|---|---|---|---|---|---|
| `yearly_aggregator_machine` | Aggregator machine cost each year | `units` | | | `Compute quantity_input * rate_or_cost_input` | |
| `yearly_aggregator_storage` | Aggregator storage cost each year | `units` | | | `Compute quantity_input * rate_or_cost_input` | |
| `yearly_code_upkeep` | Code upkeep each year (security, Java, OpenSSL updates) | `hours_each_year` | | | `Compute quantity_input * rate_or_cost_input` | |
| `yearly_fixed_each_day` | Yearly fixed cost divided by 365 | `currency_each_day` | | | `Compute (yearly_aggregator_machine + yearly_aggregator_storage + yearly_code_upkeep) / 365` | |

What to write:

- `yearly_aggregator_machine`: the number of machines and the yearly cost of one machine. For one plan that covers all machines, write 1 as Quantity.
- `yearly_aggregator_storage`: the number of storage units and the yearly cost of one unit. For one plan that covers all storage, write 1 as Quantity.
- `yearly_code_upkeep`: the upkeep hours each year and the hourly rate of the upkeep staff.
- `yearly_fixed_each_day`: Keep the Quantity cell and the Rate or Cost cell empty.

## Run staff costs

| Item ID | Label | Unit | Quantity | Rate or Cost | Formula | Result |
|---|---|---|---|---|---|---|
| `run_site_staff` | Staff time at each site for one run | `hours_each_site_each_run` | | | `Compute quantity_input * rate_or_cost_input * site_count` | |
| `run_aggregator_staff` | Staff time at the aggregator for one run | `hours_each_run` | | | `Compute quantity_input * rate_or_cost_input` | |
| `run_staff_each_day` | Run staff cost divided by 365 | `currency_each_day` | | | `Compute (run_site_staff + run_aggregator_staff) * runs_each_year / 365` | |

What to write:

- `run_site_staff`: the staff hours at one Site for one run. Also the average hourly rate of Site staff across Sites.
- `run_aggregator_staff`: the staff hours at the Aggregator for one run and the hourly rate of Aggregator staff.
- `run_staff_each_day`: Keep the Quantity cell and the Rate or Cost cell empty.

## Total

| Item ID | Label | Unit | Quantity | Rate or Cost | Formula | Result |
|---|---|---|---|---|---|---|
| `total_cost_each_day` | Total estimated cost for each day | `currency_each_day` | | | `Compute onetime_each_day + yearly_fixed_each_day + run_staff_each_day` | |

What to write:

- `total_cost_each_day`: Keep the Quantity cell and the Rate or Cost cell empty.
