-- 1. Top five products per country by gross sales. DENSE_RANK preserves ties.
WITH grouped AS (
    SELECT country, product_id, product_name, SUM(amount) AS revenue
    FROM v_retail_lines
    WHERE kind = 'sale'
    GROUP BY country, product_id, product_name
), ranked AS (
    SELECT country, product_id, product_name, revenue,
           DENSE_RANK() OVER (PARTITION BY country ORDER BY revenue DESC) AS position_in_country,
           revenue / NULLIF(SUM(revenue) OVER (PARTITION BY country), 0) AS market_share
    FROM grouped
)
SELECT * FROM ranked WHERE position_in_country <= 5
ORDER BY country, position_in_country, product_id;

-- 2. Seven-calendar-day rolling sales and change vs the same day last week.
WITH rolling AS (
    SELECT date, revenue,
           LAG(revenue, 7) OVER (ORDER BY date) AS prior_week,
           SUM(revenue) OVER (ORDER BY date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) AS running_sales,
           ROW_NUMBER() OVER (ORDER BY date) AS observed_days
    FROM v_daily_sales
)
SELECT date, revenue, CASE WHEN observed_days >= 7 THEN running_sales END AS seven_day_sales,
       (revenue - prior_week) / NULLIF(prior_week, 0) AS weekly_change
FROM rolling ORDER BY date;

-- 3. Calendar-month retention by cohort. No values beyond data coverage.
SELECT cohort, age_months, cohort_size, active_customers,
       1.0 * active_customers / NULLIF(cohort_size, 0) AS retention
FROM v_monthly_cohorts ORDER BY cohort, age_months;

-- 4. ABC by share of gross sales preceding this SKU. Stable tie breaker.
WITH sorted AS (
    SELECT product_id, product_name, revenue,
           COALESCE(SUM(revenue) OVER (
               ORDER BY revenue DESC, product_id
               ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
           ), 0) / NULLIF(SUM(revenue) OVER (), 0) AS prior_share
    FROM v_product_performance
)
SELECT product_id, product_name, revenue, prior_share,
       CASE WHEN prior_share < 0.80 THEN 'A'
            WHEN prior_share < 0.95 THEN 'B' ELSE 'C' END AS abc
FROM sorted ORDER BY revenue DESC, product_id;

-- 5. Latest model per series, including the store-wide series (NULL).
WITH versions AS (
    SELECT id, product_id, model, trained_at, mae, rmse, wape,
           ROW_NUMBER() OVER (
               PARTITION BY product_id ORDER BY trained_at DESC, id DESC
           ) AS revision_rank
    FROM forecast_runs
), points AS (
    SELECT run_id, date, units,
           ROW_NUMBER() OVER (PARTITION BY run_id ORDER BY date) AS step
    FROM demand_forecasts
)
SELECT v.product_id, v.model, v.mae, v.rmse, v.wape,
       SUM(CASE WHEN p.step <= 7 THEN p.units ELSE 0 END) AS next_seven_days,
       SUM(CASE WHEN p.step <= 30 THEN p.units ELSE 0 END) AS next_thirty_days,
       SUM(p.units) AS next_ninety_days
FROM versions v JOIN points p ON p.run_id = v.id
WHERE v.revision_rank = 1
GROUP BY v.id, v.product_id, v.model, v.mae, v.rmse, v.wape ORDER BY v.product_id;

-- 6. Return and cancellation events divided by all invoice events, not by lines.
WITH events AS (
    SELECT d.month_start, t.kind, COUNT(*) AS n
    FROM transactions t JOIN dates d ON t.date = d.day
    GROUP BY d.month_start, t.kind
)
SELECT month_start,
       1.0 * SUM(CASE WHEN kind = 'return' THEN n ELSE 0 END) / SUM(n) AS return_rate,
       1.0 * SUM(CASE WHEN kind = 'cancellation' THEN n ELSE 0 END) / SUM(n) AS cancellation_rate
FROM events GROUP BY month_start ORDER BY month_start;

-- 7. Cross-sell candidates ranked by confidence, with at least 20 co-purchases.
WITH candidates AS (
    SELECT antecedent_id, consequent_id, pair_count, confidence, lift,
           ROW_NUMBER() OVER (
               PARTITION BY antecedent_id ORDER BY confidence DESC, lift DESC, consequent_id
           ) AS preference
    FROM basket_rules WHERE pair_count >= 20 AND lift > 1
)
SELECT antecedent_id, consequent_id, pair_count, confidence, lift
FROM candidates WHERE preference <= 3 ORDER BY antecedent_id, preference;
