# How to explain RetailIQ

## A two-minute walkthrough

A retail analyst wants to know what sold, which customers came back and what to order next. RetailIQ starts with an invoice workbook. One invoice can contain many products, so it separates headers from lines. It keeps credits apart from gross sales and retains anonymous sales for revenue, while excluding unidentified buyers from customer-level analysis.

The executive page compares the selected window with an equally long window immediately before it. The team can filter sales by country and product, then open the ledger to see where the figures came from. A separate inventory page connects daily product demand to an illustrative stock policy. The source provides no actual stock levels or costs, so the application labels these inputs as simulated.

The service evaluates five forecasting families in chronological order. It selects a winner using two validation windows, measures that frozen choice on later days and refits the winner on observed history. The forecast horizon starts immediately after the dataset ends. A product that rarely sells can have very high percentage errors. The measured results below illustrate why the inventory page should be used for scenarios.

## Demonstration route

1. In Datasets, identify the source and compare raw rows with cleaned lines. For the official workbook, 541,909 raw rows become 531,205 merchandise lines. Confirm the excluded counts in [the schema guide](../database/SCHEMA.md).
2. Open Executive overview. Select all dates, clear product and country filters and reconcile 19,773 sale orders with £10,247,219.32 gross revenue. The selected country or SKU will change the result. Check the invoice ledger in Sales analytics.
3. Explain why net sales are £9,771,318.16. The difference of £475,901.16 is the value of credits after cleaning. The source uses C-prefixed cancellations. This import found zero separately classified returns, which cannot establish an absence of real-world returns.
4. Open Demand forecasting. Compare the all-products model with SKU 47566. A Random Forest won aggregate validation while a naïve baseline won for that SKU. Aggregate test WAPE was 23.84% and the SKU's was 97.42%. Random splits would let future demand influence training.
5. In Inventory, choose Simulate. Increase lead time while leaving demand and costs unchanged. Compare safety stock, reorder point and projected unfilled units. One order arrives after the stated lead time. No real purchase is created.
6. In Customers, show the monthly cohort triangle. Month zero is the first purchase month. A blank future month has no observation. A zero means the cohort was observable but had no repeat buyer.
7. In Market basket, compare reciprocal product rules. Support is shared, while confidence changes with the starting product. A bundle offer would need an experiment to demonstrate incremental sales.
8. In Anomaly detection, inspect a reason before acknowledging. The system screens orders, dates and simulated stock. The absence of labeled fraud outcomes prevents a fraud-accuracy claim.
9. Ask the assistant “Why have sales decreased?” It first checks whether gross revenue actually declined, then compares orders and average order value. It gives a descriptive comparison, without making a causal claim.
10. Export a sales CSV, a model evaluation workbook and an inventory PDF. Show how the [Power BI guide](../powerbi/README.md) relates the reporting tables.

## Where the hard decisions are

- **Distinct counts.** A buyer can visit several days. Summing daily buyers overstates period reach. Track unique buyer IDs across the complete filter window.
- **Partial periods.** The last date is 9 December 2011. A raw December to November comparison mixes nine days with a full month. The app uses a prior interval of equal length. Seasonality can still distort the result.
- **Missing history.** A zero is imputed for an unobserved date after a product starts selling. This conflates closure, unrecorded sales and true zero demand. The target is recorded sales, with no adjustment for lost sales.
- **Forecast selection.** Validation determines model and hyperparameters. Testing measures generalization once. High-value SKU selection uses whole-snapshot revenue for precomputation, so those results cannot be generalized to the entire product catalog.
- **Derived labels.** Cluster IDs have no business meaning. The naming function compares profile medians with the distribution. Multiple clusters can receive the same business label.
- **Scope.** Dashboard filters are local to sales. Training, RFM, basket analysis and alerts use the whole active dataset. The assistant accepts six supported question families. All dates are relative to the data.
