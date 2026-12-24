# Demand forecasting and inventory planning

This guide follows a sale from the database into a forecast, then into a reorder decision. For segmentation, baskets and anomaly detection see [Customer, basket and anomaly intelligence](INTELLIGENCE.md). The [demand notebook](../notebooks/Demand_walkthrough.ipynb) reproduces the experiment without writing to the database.

## Define the target before choosing a model

A sale contributes positive units to its invoice date. Cancellations and returns have their own transaction types and do not enter the target. The series combines countries. Its first day is the import start date for the all-products series, or the first sale of the product for a SKU. Missing days before the end of the dataset count as zero. Forecasts begin the day after the latest imported date, even for a historical dataset.

These observations measure fulfilled sales. A stockout, shop closure or missing record can all look like zero demand. The source contains no lost-sales observations. An unusually large wholesale order also has a real impact on the score and remains in the series.

The importer trains the aggregate series and up to three eligible SKUs with the highest gross revenue among products with at least 77 days of history. That ranking determines which forecasts to precompute and uses the whole snapshot. It does not enter the forecasting features. Performance of these selected SKUs is not a representative sample of the entire catalog. An admin can train another SKU on demand. A series shorter than 77 days gets no learned forecast or invented error statistics.

## Reproduce one experiment

1. Open the demand notebook in VS Code using the same virtual environment as the backend. Install `ipykernel` in that environment if requested. Use the seeded demo or UCI database.
2. Run the cells in order. Compare weekday medians with means. Large gaps suggest occasional bulk orders. The lag-seven correlation describes persistence at the same weekday.
3. Change `scope` to a product ID for a SKU-specific experiment. Check the first sale date and the share of zero days.
4. Inspect validation trials, test metrics and the saved forecast comparison. A result depends on the chosen data, library versions, training scope and date range. The notebook itself never updates a production run.

## Time ordering and feature design

[forecast.py](../backend/app/forecast.py) computes a training row for date t using only observations through t − 1. It uses lags 1, 7, 14 and 28, the trailing 7- and 28-day means, 28-day population standard deviation, the change between the last two seven-day means, elapsed days, and sine/cosine pairs for weekday and day of year. The first 28 observations supply context. No centered moving averages or random splits are used.

For n observations, the block length b is `min(28, 7 × floor((n − 56) / 21))`. This leaves at least 56 initial days and three whole-week blocks. The code trains progressively as additional observations become available.

| Step | Observed prefix length | Days forecast | Use |
| --- | ---: | ---: | --- |
| Validation 1 | n − 3b | b | Compare configurations |
| Validation 2 | n − 2b | b | Compare configurations again with an expanded prefix |
| Test | n − b | b | Measure generalization after choosing the winner |
| Deployment | n | 90 | Persist the chosen refit and daily path |

At each boundary the model predicts the entire next block. Every step appends its prediction to the history buffer, so the next prediction cannot inspect actual future sales. This fixed-origin recursive strategy matches a planning cycle where no new observations arrive during the horizon. Its errors can accumulate. A 28-day backtest cannot validate 90-day accuracy. The 7- and 30-day views are prefixes of the same 90-day path.

| Candidate | Tuned configurations |
| --- | --- |
| Naive | Repeat the last observed daily total |
| Seasonal naive | Repeat the last observed week |
| Moving average | Recursive 7- or 28-day mean |
| Random Forest | 40 trees, minimum 3 samples per leaf, maximum depth 4 or 8 |
| XGBoost | Histogram trees, 48 boosting rounds, learning rate 0.08, maximum depth 2 or 4 |

The two validation blocks contribute equally to pooled MAE. Choose the lowest validation MAE per family and then overall. Ties use the earlier listed candidate. Holdout scores never affect selection. The tree estimators use seed 42 and one worker. Forecasts are clipped at zero, and fractional values represent expected units.

## Read the scores

For actual units y, forecast f and error e = y − f, **MAE** is the mean of |e|, **RMSE** is the square root of the mean of e², and **WAPE** is 100 × sum(|e|) / sum(|y|). The first two are in units per day. WAPE is a percentage error that may exceed 100%. Zero total observed sales makes WAPE undefined and the API returns null. Lower is better.

### Measured UCI Online Retail example

The cleaned aggregate in the local SQLite run covered 2010-12-01 to 2011-12-09. It contained 5,561,384 sold units over 374 calendar days. Validation began on 2011-09-17 and 2011-10-15. The last 28 days, 2011-11-12 to 2011-12-09 inclusive, formed the test block. The notebook refit reproduced the persisted 90-day path within 0.001 units.

| Model | Validation MAE | Test MAE | Test RMSE | Test WAPE |
| --- | ---: | ---: | ---: | ---: |
| Random Forest, depth 8 | 6,757.70 | 6,482.16 | 13,197.65 | 23.84% |
| Seasonal naive | 7,712.52 | 7,766.86 | 14,163.26 | 28.56% |
| XGBoost, depth 4 | 7,948.69 | 7,175.87 | 13,735.32 | 26.39% |
| Moving average, 7 days | 9,989.73 | 12,006.28 | 18,272.37 | 44.15% |
| Naive | 11,255.20 | 11,989.86 | 18,321.83 | 44.09% |

The large gap between RMSE and MAE shows that a few days had especially large misses. Weekly seasonality made the weekly baseline competitive. These are historical forecasts of observed sales, with one holdout interval. They provide no evidence about future savings or performance at another retailer.

### Error bands and drift

The daily error band extends by the empirical 80th percentile of absolute validation errors of the chosen configuration, rounded to the next observed error. The lower edge is floored at zero. This heuristic reuses selection data, pools different lead times and extrapolates the width beyond the validation horizon. It has no guaranteed coverage and adding daily endpoints does not make a calibrated interval for total demand.

A two-sample Kolmogorov–Smirnov diagnostic compares the last 28 days against the preceding 28. A p-value below 0.05 flags a distribution shift for review. Ties, time dependence, seasonality and repeated testing can distort this diagnostic. Review the series before deciding whether to retrain. Drift is recomputed on training, so new transactions must enter through a data refresh.

## Explaining forecast drivers

The selected tree model exposes signed SHAP values per day and mean absolute values across the requested horizon. The baseline families display their own recursive rules. The [decision support guide](DECISION_SUPPORT.md) covers the algorithm, validation safeguards, and price and supplier scenarios.

## Inventory assumptions and formulas

[inventory.py](../backend/app/inventory.py) uses the latest 90-day path for each trained SKU. Every other SKU gets a constant trailing-mean baseline over the last 28 calendar days or all available days when shorter. The source label on each row distinguishes the two. Never allocate the aggregate path to a SKU or sum the aggregate and SKU rows in an export.

Warehouse, supplier, costs, service target and on-hand stock are simulated even on UCI data. Ingestion uses a seeded generator and recent sales for plausible starting conditions. The inputs on the inventory screen affect one hypothetical scenario. Changing them leaves the original snapshot untouched.

Let L be a fixed supplier lead time in days, Q₀ on-hand units, S the service target as a fraction, H the annual GBP holding cost per unit and K the GBP cost of placing an order. Let d be mean forecast units per day over 90 days, D = 365d, μ the sum of the first L forecasts, and σ the population standard deviation of recent daily sales over the same window as the fallback. Φ is the standard Normal cumulative distribution function.

| Quantity | Definition and interpretation |
| --- | --- |
| Safety stock | ceil(Φ⁻¹(S) × σ × √L). This assumes independent daily fluctuations and constant lead time. |
| Reorder point | ceil(μ + safety stock). Includes forecast demand during the lead time. |
| EOQ | ceil(√(2 × D × K / H)). Assumes steady annualized volume, no quantity discounts, no minimum lots and no capital constraints. |
| Stockout risk | 100 × [1 − Φ((Q₀ − μ)/(σ√L))]. If σ is zero, risk is 100% when stock is below μ and 0% otherwise. This is an approximate risk under the model. |
| Coverage | Q₀ / d days. Zero forecast demand returns null. |
| Turnover | D / (safety stock + EOQ/2) estimated turns per year, assuming a standard inventory cycle. A zero denominator returns null. The dataset contains no historical inventory snapshots. |
| Suggested order | When Q₀ ≤ reorder point and d > 0, order the larger of EOQ and the gap to the reorder point. Otherwise order zero. |
| Overstock | Flag when Q₀ exceeds the reorder point plus one EOQ. This is a policy threshold. |
| ABC | Sort products by descending gross revenue with SKU as tie-breaker. The share accounted for before the product determines A below 80%, B from 80% to below 95%, and C otherwise. Products with no sales get C. |

**Worked scenario.** Suppose projected daily sales are 10 units, recent standard deviation is 2, lead time is two days, starting stock is 15, target service is 95%, order cost is £10 and annual holding cost is £2 per unit. Safety stock is ceil(1.645 × 2 × √2) = 5, reorder point is 25, EOQ is ceil(√36,500) = 192, and the suggested order is 192 units. Five units of demand are lost by the end of day two even if the order is placed immediately.

The simulation compares that one immediate order against a no-order path. The receipt arrives at the beginning of day L + 1. Each day deducts forecast demand, floors inventory at zero and counts shortages as lost sales. No further orders, backorders, returns or transfer delays are modeled. A 90-day horizon with a 90-day lead time shows no receipt. Intermittent demand can produce an all-zero point forecast, so review sparse products manually.

## Operations and audit trail

- Admin `POST /api/models/train?product_id=__all__` retrains all-product **aggregate demand only**. Supply a SKU instead to refit that SKU. `GET /api/models` shows active work and the latest 100 successful versions. `GET /api/forecast?product_id=__all__&horizon=30` returns the path, historical observations, candidate scores and the last ten versions for that scope.
- `forecast_runs` stores a UUID, selected method, dates, package versions, all eight validation trials and monitoring statistics. `model_evaluations` stores five tuned candidates for each run. `demand_forecasts` stores 90 daily predictions. The DB serves predictions without loading pickle files. A successful rerun appends a new version.
- The `models/` directory receives a UUID-named Joblib artifact containing the fitted estimator where applicable, history, selected configuration and metadata. Baselines retain the history and parameters required to reproduce their path. Only use trusted local artifacts. The application never accepts model uploads. Protect and back up the artifact directory with the database.
- Forecast reads log scope through the run ID, requested horizon and total. During a concurrent write, the service skips the `prediction_logs` insert and emits an application log instead. The process-local write lock assumes one API worker and that independent CLI imports are run while the server is stopped.
- A dataset replacement rebuilds the active analytics tables, including run history and prediction logs. Historical dataset metadata survives. Old local artifacts can remain after replacement or a transaction rollback. Archive records externally before rotating a production dataset, or add run retention and a shared job queue before scaling this deployment.
- Run `python -m pytest tests/test_ml.py -q` from the project root with `PYTHONPATH=backend`. Tests modify the hidden holdout to prove model choice is stable, then exercise authenticated retraining, artifact persistence, prediction logs, scenario math and role restrictions.
