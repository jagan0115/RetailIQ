# RetailIQ interview and viva practice

Practice these answers in your own words. For each one, point to the code, a chart or a test that supports your claim. The UCI results below describe one historical run. The offline demo has different numbers.

## Product and data engineering

**1. What decision does this application help make?**

A retail team can identify revenue changes, investigate unusual orders and decide which products to reorder. A planner can vary lead time and observe how the suggested order changes. All procurement inputs are simulated.

**2. Walk through one request from the browser to the database.**

A React component calls the typed helper in [api.ts](../frontend/src/api.ts). Vite forwards the local `/api` request to FastAPI. An authentication dependency validates the bearer token, the route calls SQLAlchemy, and a JSON response supplies the chart.

**3. What is the difference between observed, derived and simulated data?**

The UCI file contains observed sale and cancellation lines. Calculated revenue and forecasts are derived. Stock, costs, warehouse assignments and lead times are simulated. In demo mode the invoice lines are simulated too.

**4. Why choose UCI Online Retail?**

It has invoice identifiers, quantities, dates, prices, customer IDs and geographic information at transaction-line level. That supports multiple analyses on one schema. It lacks stock history, procurement costs, marketing exposure and verified fraud outcomes.

**5. How does ingestion work?**

The loader validates column aliases and row bounds, normalizes identifiers and dates, rejects invalid rows and removes exact duplicates. It then creates dimensions, invoice headers, lines and simulated supply data before refreshing derived tables and training eligible forecasts.

**6. How do you preserve information about data quality?**

Each import records its origin, coverage and row count. The metadata includes raw, invalid, duplicate, anonymous, cancellation and return counts. Uploaded files can also carry a digest. These let a reviewer reconcile losses between raw and cleaned totals.

**7. Why preserve missing customer IDs?**

The transaction can still represent a genuine purchase. It contributes to total revenue and baskets. Combining all unknown buyers into one customer would create a fictitious high-frequency account, so customer analyses omit them.

**8. How are reversals handled?**

An invoice beginning with C is classified as a cancellation. A negative quantity on another invoice is a return. Stored magnitudes are positive and the transaction kind controls the sign in net calculations. The source cannot always link a credit to its original sale.

**9. Why can a true repeat purchase survive deduplication?**

Two purchases with different invoice numbers or timestamps are distinct observations. Only exact normalized duplicates are dropped. Identical legitimate lines remain a possible source of undercount, so the duplicate count is exposed.

**10. What should happen when an import fails halfway?**

The database transaction rolls back so readers keep the previous committed snapshot. An already written model artifact can remain on disk. A production cleanup job should remove unreferenced artifacts after checking retention requirements.

## SQL, reporting and business metrics

**11. What is the grain of the sales fact?**

One transaction item. Each invoice may contribute many rows. An order count therefore needs distinct sale invoice IDs or a preliminary invoice aggregation. See [sales.py](../backend/app/sales.py).

**12. What makes the reporting layer a star schema?**

A central line fact carries keys for date, product and customer plus numerical measures. Dimensions supply descriptions and calendar attributes. Inventory and forecasts are separate facts at their own grain. Combining facts through common dimensions prevents a join from multiplying totals.

**13. What does a foreign key enforce?**

It requires each non-null reference to identify an existing parent row. For example, a transaction item must reference an invoice and a product. SQLite requires enabling foreign keys on each connection.

**14. How would you investigate a slow dashboard query?**

Capture the query parameters and examine its execution plan. Compare rows scanned with rows returned, then consider indexes or aggregation. The transaction table includes date and kind indexes. Each additional index has a storage and write cost.

**15. What is the difference between a CTE and a window function?**

A common table expression names a query result for later steps. A window function computes values across related rows while keeping individual rows visible. In [queries.sql](../powerbi/queries.sql) the first query aggregates product revenue in a CTE and ranks within each country using a window.

**16. How do DENSE_RANK and ROW_NUMBER differ?**

Equal revenue gets the same dense rank. ROW_NUMBER gives each record a unique sequence position. For selecting a single latest model version, the query sorts by training time and adds the run ID as a deterministic tie-breaker.

**17. Why does the date dimension include zero-sale days?**

A seven-row window should represent seven calendar days. Omitting days with no sales silently extends the time span. A calendar table supports complete periods and consistent joins to reporting tools.

**18. How are gross revenue, net revenue and estimated profit different?**

Gross revenue sums positive sale amounts. Net revenue subtracts returns and cancellations. Estimated profit subtracts simulated sale costs from gross revenue. It omits many expenses, so it cannot support an audited profitability claim.

**19. How should one calculate average order value across countries?**

Divide total gross sales by total qualifying orders. A simple average of country AOVs gives a small market the same weight as a large market and can produce a misleading result.

**20. What does the returning-customer metric mean here?**

It is the share of identified buyers making at least two purchases within the selected scope. A buyer with one purchase before the period and one during it can count as a single purchaser. The definition is window-dependent.

**21. Why could December sales appear to collapse in UCI?**

The final observation is 9 December 2011. Comparing nine days to all of November distorts the result. Use comparable windows, inspect weekday composition and disclose incomplete periods.

**22. What is the role of DAX in Power BI?**

DAX measures recompute when slicers change the filter context. For example, a ratio should divide two filtered totals. A calculated column computes one stored value per row at refresh time.

## Demand forecasting and monitoring

**23. What is the prediction target?**

Daily fulfilled sale units for one SKU or for the store aggregate, summed across countries. Closed days, unavailable items and genuinely zero demand can look alike. The model cannot infer all unmet demand.

**24. Why avoid a shuffled train/test split?**

A random split can expose later demand patterns to training and put nearby correlated observations into both partitions. A chronological split mimics the planning decision at a particular date.

**25. How does the code prevent leakage in rolling features?**

For a prediction on day t, the history buffer ends on day t − 1. At a forecast origin, later inputs append model predictions. The actual future values are reserved for scoring.

**26. Which temporal features are useful?**

Lags 1, 7, 14 and 28 capture short memory and weekly repetition. Seven- and 28-day means smooth noise. Weekly mean changes represent recent trend. Sine and cosine encode repeating calendar positions without an abrupt year boundary.

**27. Why keep naive models?**

They make a strong, cheap benchmark. Seasonal naive forecasts the same weekday from the preceding week. Beating that baseline under the same date split is more informative than reporting one model's test error in isolation.

**28. How do Random Forest and XGBoost differ?**

Random Forest averages independently randomized trees. Gradient boosting adds trees sequentially to reduce the current loss. Which performs better is an empirical question, and the code compares both on identical validation dates.

**29. How are hyperparameters and the winning model selected?**

Each family is evaluated on two expanding training prefixes. The code chooses the configuration with the lowest pooled validation MAE, then selects the lowest-MAE family. The final test block does not participate in selection.

**30. Explain MAE, RMSE and WAPE.**

MAE averages absolute errors in units. RMSE takes the square root of the mean squared error and penalizes large misses more strongly. WAPE divides the sum of absolute errors by total absolute actual volume. When total volume is zero, WAPE is undefined.

**31. What did your measured UCI experiment show?**

On the aggregate 28-day holdout ending 9 December 2011, Random Forest achieved MAE 6,482.16 daily units, RMSE 13,197.65 and WAPE 23.84%. Seasonal naive MAE was 7,766.86. That is about 16.5% lower MAE on this one holdout. [Read the experiment](ML_EXPLANATION.md).

**32. Can you claim the same WAPE at a 90-day horizon?**

No. The longest audited UCI block here is 28 days. The application extrapolates to 90 days, where recursive errors can grow. A credible 90-day claim requires additional backtests with 90-day holdouts.

**33. What does the forecast interval represent?**

A daily band uses an empirical 80th percentile of absolute validation errors around each point forecast, with a zero lower bound. The band reuses model selection data and its coverage is not guaranteed. Adding daily bounds cannot reliably estimate uncertainty in the total.

**34. How are versions tracked?**

Each successful training run gets a UUID. The database stores the series, model, metrics, candidate evaluations and daily predictions. A Joblib artifact stores the fitted state or baseline history. A dataset replacement rebuilds the active analytical history.

**35. How does the drift check work?**

A two-sample Kolmogorov–Smirnov statistic compares two consecutive 28-day windows. A p-value below 0.05 prompts review. Calendar effects and autocorrelation can affect this diagnostic. It does not establish that predictive accuracy has worsened.

## Inventory decisions

**36. Explain safety stock and the reorder point.**

With fixed lead time L and independent daily demand fluctuations of standard deviation σ, lead-time uncertainty scales as σ√L. Multiply that by a service-level z score and round up for safety stock. Add expected lead-time demand for the reorder point.

**37. How does economic order quantity work?**

EOQ balances ordering and holding costs. Its continuous solution is √(2DK/H), where D is annual units, K is cost per order and H is annual holding cost per unit. Doubling K increases EOQ by a factor of √2 before rounding.

**38. What happens if supplier lead time doubles?**

Under a steady demand forecast, expected lead-time demand doubles and the safety buffer rises approximately by √2. The reorder point rises. EOQ can remain unchanged because its formula has no explicit lead-time term.

**39. What if a SKU has no trained forecast?**

The inventory calculation uses a trailing average over up to 28 calendar days. The row identifies the baseline. This keeps coverage visible and avoids attributing an aggregate model's performance to every product.

**40. How are ABC classes assigned?**

Sort by gross revenue from highest to lowest. Use the share accumulated before the current product. A starts below 80%, B spans 80% to below 95%, and C includes the remainder. Ordering tied SKUs by ID makes boundary behavior repeatable.

**41. Why can a recommended order still leave lost sales?**

The order arrives after the complete lead time. When existing stock is exhausted before the receipt, the simulator records unmet units. It assumes one receipt and lost sales, with no backorders.

## Customer behavior, baskets and exceptions

**42. What does RFM tell you?**

Recency measures days since last purchase, frequency counts invoices and monetary value sums gross spend. The three variables distinguish a large one-time order from sustained repeat business.

**43. Why transform and scale before K-Means?**

Squared Euclidean distance is sensitive to measurement units. Spending in pounds can dominate frequency. A log transform compresses skew and standardization puts each input on a comparable scale.

**44. How did you choose the number of segments?**

The code evaluates inertia and sampled silhouette, screens for useful variance reduction and separation, then prefers a near-best candidate close to the elbow. UCI produced six numeric clusters and five descriptive labels. Two profiles shared a label. [Read the selection rule](INTELLIGENCE.md).

**45. Why can cohort retention increase from one month to the next?**

It measures the share of original buyers active in each month. A customer can skip a month and return. Future months have null values to distinguish unobserved activity from observed zero activity.

**46. Explain Apriori in plain language.**

If coffee filters appear in only five orders, no pair containing those filters can appear in more than five. Pruning infrequent single products therefore removes impossible candidates cheaply. This project mines pairs and counts them by sparse matrix multiplication.

**47. How do support, confidence and lift differ?**

Support is the share of baskets containing both products. Confidence is the fraction of A baskets also containing B. Lift divides confidence by B's overall share. High confidence can occur simply because B is common, so check lift and the raw co-occurrence count too.

**48. Why combine Isolation Forest with statistical rules?**

The forest identifies unusual combinations of log units and value. Robust deviations make the magnitude of a miss easy to inspect. Separate daily and inventory rules address different units of analysis.

**49. How would you measure anomaly detection quality?**

Obtain labeled outcomes or run a blinded review of both flagged and sampled unflagged cases. Estimate precision at the review team's capacity and measure missed events. Without those labels, only the screening volume and examples are defensible.

**50. How does the assistant avoid invented answers?**

Known intents call fixed queries or existing analytics functions. Replies include dates, source and evidence. Missing models trigger an explanation. An unknown topic receives supported questions. The assistant cannot execute free-form SQL.

## Security, deployment and evaluation

**51. How do authentication and authorization differ?**

Authentication verifies identity. The application checks password hashes and issues expiring signed tokens. Authorization determines permitted operations. The backend reloads the user's role and restricts imports and retraining to admins.

**52. How do you limit upload and export risks?**

Uploads use server-controlled staging, size and schema checks, constrained workbook parsing and validated row types. Spreadsheet exports escape strings beginning with formula markers. Additional operational controls should include upload limits at the reverse proxy and monitoring resource use.

**53. Which tests would you show during a demo?**

Show the four-invoice basket test with a hand-computed answer, the forecast test that changes the holdout without changing selection, and the alert test that acknowledges twice and checks that the original review time survives. Each checks a specific failure mode.

**54. Why support both SQLite and PostgreSQL?**

SQLite makes a local demonstration simple. PostgreSQL supports a shared service with more capable concurrency. SQLAlchemy and Alembic provide a common schema path. Both backends still need independent integration tests before a production rollout.

**55. What would you change first for a larger retailer?**

Move import and training jobs to a durable queue with database-backed coordination. Keep immutable dataset snapshots and audit records, reconcile stock history with actual receipts and add horizon-specific backtests. The current process-local lock assumes one API worker.

**56. How would you demonstrate business impact honestly?**

Backtest a specific historical forecast, then run a controlled replenishment or bundle trial with real cost and stock data. Compare stockouts, inventory cost or incremental margin against a baseline policy. A simulated recommendation alone cannot demonstrate realized savings.

**57. How can revenue grow while average order value falls?**

Order count can increase enough to outweigh a smaller basket. RetailIQ multiplies the change in order count by the average basket value across the periods, then assigns the remaining revenue change to basket value.

**58. Why distinguish repeat buying from retention?**

A customer can order twice this month but be entirely new. Repeat buying asks who ordered multiple times within a period. Retention asks which customers from the previous period purchased again.

**59. What does a positive SHAP contribution of 20 mean?**

A feature contributes 20 units above the model's expected prediction when averaged over feature coalitions. Changing that feature in the real world may have a different effect. Correlation and the choice of background distribution affect the attribution.

**60. Why can a higher simulated price increase profit even when demand falls?**

A higher price increases the margin per sold unit. If stock already limits sales, some of the lost demand would have been unfilled anyway. Check the assumed elasticity and compare fulfilled units, shortages and costs separately.
