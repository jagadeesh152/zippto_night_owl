# Zippto Night Owl: Order Analysis

Does free midnight-to-4 AM delivery build customer habits, or just burn cash? This notebook analyses Zippto's assessment data with Python and Pandas.

## Headline findings
- Night orders per assigned user: **+14.9%** with free delivery.
- Night adoption: no clear difference (21.2% vs 21.5%).
- Contribution per user: **down 4.3%** before refunds.
- Late deliveries: 32.18% of delivered orders.

## Project structure
    zippto_order_analysis.ipynb
    requirements.txt
    README.md
    data/
        orders.csv.gz   (or orders.csv)
        customers.csv
        experiment_assignment.csv
        stores.csv
        riders.csv
        cost_rider_by_hour.csv
        cost_sheet.json

## Run
    pip install -r requirements.txt
    jupyter notebook zippto_order_analysis.ipynb
Choose **Restart & Run All**. The notebook writes `orders_clean.csv`, which keeps test rows flagged by `is_test`.

## Method
- One row per `order_id`.
- `legacy_pos` times converted from UTC to IST; city spellings mapped to four names.
- Test rows kept in the clean data and excluded from business KPIs.
- Experiment compared across all assigned users.

## Limitations
New-customer growth cannot be measured, the window is 8 weeks, and refund treatment is an assumption.

## Data
The data belongs to the assessment provider. Check that you may publish it before adding `data/` to a public repository.
