# How customer, basket and alert insights work

[Model code](../backend/app/intelligence.py) · [Tables](../backend/app/insight_models.py) · [API](../backend/app/insights_api.py) · [Assistant](../backend/app/assistant.py) · [Tests](../tests/test_intelligence.py)

The import workflow calls `refresh_insights` inside the same database transaction that loads the snapshot. It reads the active dataset and stores the analysis so page requests do not retrain models. A replacement rebuilds segments, rules and alerts, including acknowledgement state. Preserve any required review history separately before importing. Reports describe the whole active snapshot unless a date range is explicitly shown.

## Customer lifecycle

Start with **one row per sale invoice**. Exclude anonymous invoices only for customer-level calculations. A buyer with three items in one invoice contributes one purchase. Returns and cancellations do not add purchases or reduce the gross spend measure.

| Field | Calculation |
| --- | --- |
| Recency | Calendar days from the last sale to the last date in the dataset |
| Frequency | Number of sale invoices for the customer |
| Monetary value | Sum of gross sale line amounts in GBP |
| Repeat rate | Customers with two or more purchases divided by identified buyers |
| Tenure | Days since the first observed sale, used only to interpret a profile |

K-Means minimizes squared distance. A large variable measured in pounds can dominate a smaller one measured in orders. We compress skew with `log1p`, standardize each RFM feature, and run 10 initializations with seed 42 for each candidate.

1. Evaluate k from 1 to the smallest of 8, the number of distinct profiles and the customer count minus one.
2. Plot inertia (within-cluster sum of squares). The elbow is where the normalized reduction in inertia exceeds a straight-line reduction by the largest amount, with a minimum k of two.
3. Measure silhouette on a fixed sample of up to 1,500 customers. This controls pairwise distance cost. One cluster has no silhouette score.
4. Prefer candidates with at least 75% of one-cluster inertia removed and silhouette of at least 0.25. If none qualify, consider every scored candidate. Among scores within 0.03 of the best remaining score, choose the k nearest the elbow, breaking ties toward fewer clusters. These are explicit operating choices. A business may prefer fewer groups.
5. With fewer than six buyers, identical profiles or no valid partition, return a single unsegmented group. With no identified customers, no group is created.

### How a label is assigned

Compare cluster medians with population statistics in the order below. Higher recency in days means **longer since last purchase**. Each row describes the median member, so an individual on the edge can differ from the group label.

| Label | Rule |
| --- | --- |
| At risk | Recency above the median and at least the 60th percentile, with more than one order and frequency at least the median |
| Inactive | Recency above the median and at least the 75th percentile |
| High value | Spend above the median and at least the 75th percentile |
| Loyal | Multiple orders with frequency at least the median |
| New | Tenure in the youngest quartile and recency at or below the median |
| Occasional | Remaining profiles |

Two clusters can describe the same lifecycle stage. The API combines identical labels and reports **mean** RFM values for display. Numeric cluster IDs persist in `customer_segments` for auditing. The earliest observed sale may be well after a buyer's real first purchase.

### Retention and repeat activity

Group buyers by first observed purchase month, then count distinct active members in each of the first twelve months including month zero. Divide by the original cohort size. A zero is an observed month without a purchase. A null is a future month. Later participation can rise again after a gap. This is monthly revisit behavior, so a buyer need not have appeared in every intervening month. Treat partial months cautiously.

## Basket analysis

Apriori uses the fact that a frequent pair cannot be more frequent than either of its items. Deduplicate product presence per sale invoice. Discard infrequent single products, then count pairs among the survivors via a sparse binary invoice-by-SKU matrix multiplied by its transpose in product space (`X.T @ X`). Anonymous sale invoices and single-item baskets count in the denominator.

| For the direction A → B | Formula | Example with four invoices, three containing A, two B and two both |
| --- | --- | --- |
| Support | count(A and B) / orders | 2 / 4 = 50% |
| Confidence | count(A and B) / count(A) | 2 / 3 ≈ 66.7% |
| Lift | Confidence / share of orders containing B | (2 / 3) / (2 / 4) ≈ 1.33 |

In this example the reverse direction has 100% confidence. Both directions have identical support and lift. Lift above one means co-occurrence exceeds what independence suggests. A merchandising test is still necessary to measure incremental sales.

**Bounds.** Store pairs supported by at least two orders and 0.1% of invoices. Keep at most the 2,500 most frequent eligible products. Limit storage to 100,000 unordered pairs by raising the count threshold if necessary, excluding ties that would exceed the limit. The endpoint reports `min_count`, `products`, `eligible_products` and `product_cap_applied`. Lowering a display filter cannot restore excluded pairs. The dashboard can filter directional rules by confidence, support, lift, SKU or name. It does not mine triples.

## Anomaly review

The following screens are for investigation. The data provides no verified fraud labels. The score ranks attention within a screen and has no probability interpretation.

| Screen | Method and trigger |
| --- | --- |
| Order quantity or order value | With at least 20 sales, fit a 100-tree Isolation Forest on log-transformed invoice units and value. Flag scores above both 0.55 and the 99th percentile, or an absolute robust z score ≥ 3.5. The larger absolute z names the primary dimension. |
| Sales spike | Gross revenue on an observed trading day exceeds its baseline by at least 3.5 robust deviations. Use matching weekdays for long histories, falling back to pooled trading days when there are 7–48 days. |
| Cancellations | Of sale and cancellation invoices, compare daily cancellation counts with a binomial model at the overall cancellation share. Require at least 20 invoices overall, three cancellations that day and a one-sided tail below 1%. These are screening thresholds with no multiple-testing correction. |
| Inventory | Compare **simulated** on-hand stock with full-history mean daily units times simulated lead days. Mark ratios below 0.5 or above 6 when expected demand is at least one unit. This historical check answers a different question from the forward-looking replenishment plan. |

A robust z score uses the median and normal-consistent median absolute deviation. When that is zero the implementation uses the standard deviation, then a unit denominator if all observations match. Invoice severity uses the larger of the isolation score and `z / (z + 2)` with absolute z. The latter transformation also scores high sales days. Cancellation strength is `-log10(tail)`, bounded at 12, divided by one plus itself. For a stock ratio r the score is `1 − r` on low stock and `1 − 3 / r` on high stock.

Scores ≥ 0.75 are high, ≥ 0.60 are medium and lower scores are low. Pending records appear first, with trading anomalies before simulated inventory cases. Acknowledgement records the user and UTC time once. It neither changes source data nor trains a detector. Simulated data should never be used as grounds for action against a person.

## Local assistant

The assistant matches keywords to a short, auditable list of Python functions. It never executes a prompt as SQL or sends data to an external service. The response contains the data origin, scope, inclusive dates and evidence rows.

| Ask | Scope |
| --- | --- |
| Which products generated the highest revenue this month? | Top five products by gross revenue through the last observed day |
| Why have sales decreased? | Gross revenue, order count and AOV against the immediately preceding equal-length period. If revenue rose, the response says so. It cannot infer a causal mechanism. |
| What will be the expected demand next month? | Full next calendar month from the all-products forecast. A missing model produces an explicit gap. Asking for the next 30 days instead uses a rolling window. |
| Which products need replenishment? | Up to five priorities under simulated assumptions, using the inventory API's calculation |
| Which customers are at risk of becoming inactive? | Highest spenders in the at-risk group. If none, an explicitly labelled fallback checks repeat buyers in the oldest recency quartile. |
| Which products are frequently purchased together? | The five most frequent distinct qualifying pairs with the stronger direction shown first |

Relative sales windows support this month, last month, the last 7, 30 or 90 days and all time. Dates resolve against the data cutoff. For UCI the latest month is partial. Unrecognized questions receive a list of supported subjects. Free-form SQL, arbitrary date parsing, follow-up context and country-specific queries are outside this assistant's scope. For custom filters use Sales Analytics.

## Reconciliation example from the UCI import

For 1 December 2010 through 9 December 2011 the cleaned snapshot contained 19,773 sale invoices and 4,334 identified buyers. The repeat rate was 65.27%. Six clusters (elbow 3, sampled silhouette 0.3075) mapped to five commercial labels. The relatively modest silhouette means that boundaries overlap.

| At risk | High value | Inactive | Loyal | New |
| ---: | ---: | ---: | ---: | ---: |
| 982 | 972 | 996 | 576 | 808 |

The pair analysis retained 2,500 of 3,907 purchased SKUs with a minimum pair count of 39. The defaults yielded 13,895 directional rules. The alert queue contained 146 quantity cases, 666 order-value cases, 12 sales spikes and 34 cancellation signals. A further 1,711 cases concerned **simulated** inventory. These values refer to this specific pipeline run, with the checked workbook and dependency versions. A custom import will have different results.
