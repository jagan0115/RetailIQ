# RetailIQ decision support

All three views use the active database and the signed-in user's existing access. The examples below refer to the historical UCI Online Retail snapshot. A new upload or the demo will produce different numbers. No external AI service is needed.

## Explain the sales change

Open **Executive overview → Business insights → Show details**. The same component appears on Sales analytics. Choose a product or country and check how the buyer groups and order counts change. An invoice with several matching lines counts once. Credits are excluded from gross sales and observed unit demand. Anonymous sales count towards revenue and volume, while buyer rates require identifiers.

![Business insights with consecutive period comparisons](screenshots/insights.png)

For each selected range, the prior range ends one day before it starts and contains the same number of calendar days. If the dataset starts too late, RetailIQ asks for a different range. A missing or zero denominator has no growth percentage. The thresholds for highlighting are 10% relative change for revenue and units, and five percentage points for buyer rates. These thresholds are business rules. They do not establish statistical significance or causality.

Revenue equals order count times average order value. Write the prior and current counts as N₀ and N₁ and their respective average values as A₀ and A₁. The two effects below add to the total change and split the interaction equally.

- Order effect = (N₁ − N₀) × (A₁ + A₀) / 2
- Basket effect = (A₁ − A₀) × (N₀ + N₁) / 2

Repeat the calculation using units per order to explain units sold. When either period has no orders, the interface reports the observed change directly.

For the final 90 calendar days ending 9 December 2011, gross revenue rose from £2,088,142.32 to £3,952,382.47. The calculation assigns £1,421,157.73 to the higher order count and £443,082.42 to higher average order value. The two effects sum to £1,864,240.15. This historical seasonal comparison cannot tell us what a promotion caused.

**Repeat buyer rate** counts identified customers with at least two purchases within one period. **Retention** divides the number of identified buyers present in both periods by the number in the earlier one. A comparison of retention rates requires a third equally long period. Of 1,892 prior buyers, 1,306 purchased again, a retention rate of 69.0%. The previous transition had 1,105 returning buyers out of 1,993, or 55.4%. The 13.6 percentage point improvement refers only to buyers identified within these filters. The view also splits return rates by one versus multiple prior orders and flags small groups.

Code lives in [business.py](../backend/app/business.py) and [sales.py](../backend/app/sales.py). The API returns relative fractions for changes in sales measures and percentage point differences for buyer rates. Before and after buyer rates are fractions.

## Test a price change and a late delivery

Open **Inventory → Simulate**. First run the defaults to get identical original and scenario columns. Next try a 10% price increase, 32% independent demand increase, sensitivity of 1 and a five-day supplier delay. Click **Run simulation**. The multiplier becomes 1.32 / 1.10 = 1.20. Use **Reset assumptions** to restore the saved plan.

![An illustrative 90-day inventory scenario](screenshots/scenario.png)

The screenshot also sets opening inventory to two units. Inventory, service levels and costs are simulated. Every run is hypothetical. The endpoint never changes on-hand balances, places a purchase order or updates the trained forecasts.

| Input to POST /api/inventory/simulate | Meaning |
| --- | --- |
| product_id | Required SKU from the inventory table |
| price_change_pct | −80 to +200 percent relative to the historical sales value divided by sold units for this SKU |
| demand_change_pct | −100 to +300 percent change independent of price |
| price_elasticity | Nonnegative sensitivity magnitude from 0 to 3. Default 0 means no modeled price response. |
| supplier_delay_days | Extra whole days on top of lead_time. Combined lead time cannot exceed 90 days. |
| on_hand, lead_time, holding_cost, order_cost, service_level | Optional policy overrides. The API uses a fractional service level and the form uses percent. |

Let p be the price change as a fraction, d the independent demand change and e the assumed sensitivity. The new price is original price × (1 + p). Multiply each daily forecast and the demand standard deviation by (1 + d) × (1 + p)⁻ᵉ. The original forecast comes from the selected SKU model or the labeled trailing mean. The sensitivity is supplied by the user. Historical invoices alone do not identify a causal price response. If the SKU has no positive sales, price and financial values are unavailable.

The [inventory policy](ML_EXPLANATION.md#inventory-assumptions-and-formulas) recomputes safety stock, EOQ, reorder quantity and risk for each plan. A single receipt, when recommended, arrives after the effective lead time. Unfilled demand is lost. The chart compares end-of-day balances for the original plan, the scenario with its recommended order and the scenario without a purchase.

- Revenue = units actually fulfilled × scenario price.
- Gross profit = revenue − simulated procurement cost of fulfilled units.
- Holding cost = sum of daily ending balances × annual cost per unit / 365.
- Contribution = gross profit − holding cost − one order fee if a purchase was recommended.

The model excludes overhead, taxes, credits, subsequent reorders and the cash cost of unsold stock. Price, profit and unit effects are estimates. Full precision is used before rounding, so displayed figures may differ by a penny. See [inventory.py](../backend/app/inventory.py).

## Read an individual prediction

Open **Demand forecasting → Forecast drivers**. Choose **By day** and select a date. Each SHAP value is a signed number of units relative to the model's reference prediction. Reductions appear on the left, increases on the right. Expand the list to inspect all 13 inputs. **Across horizon** ranks the mean absolute contribution for each feature over the selected 7, 30 or 90 days.

![Daily SHAP decomposition](screenshots/drivers.png)

For 11 December 2011, the UCI aggregate Random Forest has a model average of 15,098.75 units and a net feature effect of +6,587.85. Together they predict 21,686.60 units. Actual observations in this dataset end on 9 December. Later dates use earlier predictions in their lag and rolling inputs. A feature contribution explains the model's computation. It does not establish what would happen if a retailer intervened.

### How attribution works

1. The authenticated GET /api/forecast/explanation endpoint takes the run_id from the forecast and a horizon. It reconstructs the model using the selected parameters, seed and historical series. It never reads an uploaded model or unpickles a file from an HTTP request. A bounded cache retains at most 12 replays.
2. [explanations.py](../backend/app/explanations.py) compares all 90 dates and predictions against the database, even when the user selects a shorter horizon. A mismatch returns HTTP 409 instead of displaying unrelated effects.
3. XGBoost uses its native TreeSHAP predictions with pred_contribs enabled. The final column supplies the bias. Random Forest uses an exact tree-path-dependent SHAP implementation in [tree_shap.py](../backend/app/tree_shap.py). Both use the existing locked dependencies.
4. For each forest leaf, unknown features follow the training branch proportions. Known features follow the observation. All repeated splits on one feature switch together. For a feature j, write pⱼ for its unknown branch probability along the path and qⱼ for its match indicator. Multiply the leaf value by qⱼ − pⱼ and integrate the product of (1 − t)pₖ + tqₖ for the other distinct path features over t from 0 to 1. This averages marginal contributions over feature orderings. The integrand has degree at most the path depth minus one, so Gauss–Legendre quadrature with half the maximum depth rounded up is exact apart from floating-point rounding.
5. The implementation verifies that model average plus SHAP effects equals the raw prediction. Any adjustment to prevent negative units appears separately. Naive, seasonal naive and moving average winners show the actual recurrence. These baselines have no fitted tree to explain.

The [numerical tests](../tests/test_decisions.py) compare the forest algorithm with every ordering of three features on small trees containing repeated splits. They also verify XGBoost additivity, shortage timing, pricing math, customer filtering and rejection of inconsistent forecasts. The UCI run reproduced all 360 daily values, including 270 tree predictions and 90 naive predictions. The largest absolute difference between the displayed forecast stored to four decimal places and the unrounded SHAP reconstruction was under 0.000061 units. That measures calculation consistency, separate from out-of-sample accuracy.
