-- Portable SQL for SQLite and PostgreSQL. The Alembic upgrade installs these views.
CREATE VIEW v_retail_lines AS
SELECT i.id AS item_id, i.transaction_id, t.date, t.hour, t.country, t.customer_id,
       t.kind, t.dataset_id, ds.kind AS source_kind, i.product_id,
       p.name AS product_name, i.quantity, i.unit_price, i.amount,
       CASE WHEN t.kind = 'sale' THEN i.amount ELSE -i.amount END AS net_amount,
       s.unit_cost AS simulated_unit_cost
FROM transaction_items i
JOIN transactions t ON t.id = i.transaction_id
JOIN products p ON p.id = i.product_id
JOIN datasets ds ON ds.id = t.dataset_id
JOIN inventory s ON s.product_id = i.product_id;

-- Days without sales remain available for rolling calendar windows.
CREATE VIEW v_daily_sales AS
SELECT d.day AS date,
       COUNT(DISTINCT CASE WHEN l.kind = 'sale' THEN l.transaction_id END) AS orders,
       SUM(CASE WHEN l.kind = 'sale' THEN l.quantity ELSE 0 END) AS units,
       SUM(CASE WHEN l.kind = 'sale' THEN l.amount ELSE 0 END) AS revenue,
       COALESCE(SUM(l.net_amount), 0) AS net_revenue,
       SUM(CASE WHEN l.kind = 'sale' THEN l.amount - l.quantity * l.simulated_unit_cost
           ELSE 0 END) AS estimated_profit,
       COUNT(DISTINCT CASE WHEN l.kind = 'cancellation' THEN l.transaction_id END) AS cancellations,
       COUNT(DISTINCT CASE WHEN l.kind = 'return' THEN l.transaction_id END) AS returns
FROM dates d LEFT JOIN v_retail_lines l ON l.date = d.day
GROUP BY d.day;

CREATE VIEW v_product_performance AS
SELECT product_id, product_name,
       SUM(CASE WHEN kind = 'sale' THEN amount ELSE 0 END) AS revenue,
       SUM(CASE WHEN kind = 'sale' THEN quantity ELSE 0 END) AS units,
       SUM(net_amount) AS net_revenue,
       SUM(CASE WHEN kind = 'sale' THEN amount - quantity * simulated_unit_cost
           ELSE 0 END) AS estimated_profit
FROM v_retail_lines
GROUP BY product_id, product_name;

-- One month per buyer before the window function prevents double counting.
CREATE VIEW v_monthly_cohorts AS
WITH months AS (
    SELECT DISTINCT month_start, year * 12 + month AS serial_month FROM dates
), visits AS (
    SELECT DISTINCT t.customer_id, d.month_start AS visit
    FROM transactions t JOIN dates d ON d.day = t.date
    WHERE t.kind = 'sale' AND t.customer_id IS NOT NULL
), assigned AS (
    SELECT customer_id, visit, MIN(visit) OVER (PARTITION BY customer_id) AS cohort
    FROM visits
), counts AS (
    SELECT cohort, visit, COUNT(*) AS active_customers
    FROM assigned GROUP BY cohort, visit
)
SELECT base.cohort, m.month_start AS activity_month, m.serial_month - c.serial_month AS age_months,
       base.active_customers AS cohort_size, COALESCE(a.active_customers, 0) AS active_customers
FROM counts base
JOIN months c ON c.month_start = base.cohort
JOIN months m ON m.month_start >= base.cohort
LEFT JOIN counts a ON a.cohort = base.cohort AND a.visit = m.month_start
WHERE base.cohort = base.visit;
