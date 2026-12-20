# Build the RetailIQ report in Power BI Desktop

This directory contains a reproducible reporting package. Start from nine populated CSV extracts, or refresh them from your own local application. Power BI Desktop was unavailable during development. The SQL and CSV exports were exercised on SQLite. The Power Query M, DAX and report layout below require validation in Desktop. No PBIX is included.

## Data source and scope

The checked-in [sample](sample) contains transformed data from Daqing Chen (2015), [Online Retail](https://doi.org/10.24432/C5BW33), UCI Machine Learning Repository, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Retain this attribution with shared adaptations. The source spans 1 December 2010 through 9 December 2011. The last month is partial. See [row exclusions and assumptions](../database/SCHEMA.md) for the transformation record.

- **Observed** invoice dates, quantities, unit prices, merchandise descriptions, country and customer codes come from the source.
- **Derived** sales, cohorts, clusters, forecasts and recommendations come from code in this project. Forecast dates follow the last observed sale window. They describe an out-of-sample period in 2011–12.
- **Simulated** suppliers, depots, on-hand units, procurement costs, lead times and target service levels are generated in [ingest.py](../backend/app/ingest.py). Profit is a simulated gross estimate. Demo mode also simulates transactions.

## Refresh or inspect the included files

Use `powerbi\sample` immediately for the included report. To regenerate from a migrated and seeded database, run the commands below from the repository root. The local exporter honors `DATABASE_URL` and uses one consistent read transaction. Refresh all files together.

```powershell
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe powerbi\export.py
```

The default destination is `powerbi\local`, excluded from Git. Add `--lines` to include full item detail in the same folder. Continue using that switch on future refreshes if you load `Lines`. Otherwise a previously exported line file may be stale. `--sample` rebuilds the checked-in files only for the pinned official release. It cannot be combined with `--lines`. Never commit a private upload, a locally refreshed extract or a PBIX containing private records. [Reporting SQL](views.sql) mirrors the views installed by migration 0002. [Advanced examples](queries.sql) work against these views.

Run [the reconciliation checks](check.py) before building visuals. The first command checks the nine bundled CSVs without opening a database. The second checks the nine freshly exported local files, runs all seven reporting queries and compares their results with the active database.

```powershell
.\.venv\Scripts\python.exe powerbi\check.py
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe powerbi\check.py --local --database
```

Use `--database` without `--local` only when the active database matches the bundled UCI run. If you trained more products or changed data, export fresh files and use the local check. Calendar continuity, additive sales totals, buyer and product keys, cohort sizes, stock provenance and forecast dates are tested before querying SQL. The optional detailed `Lines` export is outside this check.

## Import and model

1. Open a blank Desktop report. Under **Transform data → Manage Parameters**, create a text parameter called `RetailFolder`. Its current value is the absolute path of either `powerbi\sample` or `powerbi\local`.
2. Create a blank query named `LoadRetailIQ`. Open **Advanced Editor** and replace its contents with [LoadRetailIQ.pq](LoadRetailIQ.pq). The function reads UTF-8 quoted fields, promotes headers, handles blanks, preserves identifiers as text and casts numeric and date values. See Microsoft's [Csv.Document](https://learn.microsoft.com/en-us/powerquery-m/csv-document) and [Table.TransformColumnTypes](https://learn.microsoft.com/en-us/powerquery-m/table-transformcolumntypes) references.
3. Create a blank query for each row in the table below. Name each query exactly as shown. In its formula bar use `= LoadRetailIQ("Daily")`, substituting the query name. **Close & Apply**. Check that `Daily[date]` and forecast dates are Date, all surrogate keys are Whole Number, and source product/customer IDs remain Text.
4. Remove auto-detected relationships that differ from the model below. Use the integer surrogate keys because source identifiers can differ only by case. For example, the 3,921 official SKUs collapse to 3,812 if lowercased. The keys are assigned per export. Joining files from two refreshes can silently misattribute results.
5. Add each measure separately with **New measure** from [measures.dax](measures.dax). Use GBP with two decimals for monetary values and percentage with one decimal for rates, growth, retention and probability. The DAX [DIVIDE function](https://learn.microsoft.com/en-us/dax/divide-function-dax) leaves a missing denominator blank. `Inventory[risk]` is already on a 0–100 scale and `Stockout probability` converts it to a fraction.
6. Mark `Daily[date]` as the historical date table. Use the raw Date field on continuous axes instead of an auto hierarchy. Use a **Between** slicer so the prior-window measure gets contiguous dates.

| Query | Grain | Use |
| --- | --- | --- |
| `Dataset` | One source summary | Scope label on every page |
| `Daily` | Every historical calendar date, including zero activity | Date slicers, month labels and reconciliation totals |
| `Markets` | Active day × country | Historical sales measures by date and market |
| `Products` | One SKU with lifetime totals | Product labels, ranking and SKU filters |
| `Customers` | One identified buyer with RFM | Spending and segment mix |
| `Cohorts` | First observed purchase month × activity month | Retention matrix, including observed zeroes |
| `Inventory` | One simulated balance and recommendation per SKU | Reorder list, procurement costs and risk |
| `Forecast` | One SKU × future day for trained products | SKU forecasting and intervals |
| `StoreForecast` | One aggregate future day | Independent store-wide forecast |

Use these single-direction, one-to-many relationships. The Inventory side contains one row per SKU today. Set the relationship explicitly to one-to-many to keep filter direction predictable. The independent snapshots outside the diagram stay disconnected. This protects their scope from unrelated slicers. See [Microsoft's star schema guidance](https://learn.microsoft.com/en-us/power-bi/guidance/star-schema).

```mermaid
flowchart LR
    Daily["Daily · date"] --> Markets["Markets · date"]
    Products["Products · sku_key"] --> Inventory["Inventory · sku_key"]
    Products --> Forecast["Forecast · sku_key"]
    Daily -. date .-> Lines["Lines · optional"]
    Products -. sku_key .-> Lines
    Customers["Customers · buyer_key"] -. buyer_key .-> Lines
```

**Optional drill-through.** Load `Lines` from a `--lines` refresh. Connect by the three dotted keys. Anonymous or credit-only customers have a blank `buyer_key`. Use a separate detail page with `Lines[country]` and `Products[sku_key]` slicers. For a filtered product ranking, create `Detail revenue = CALCULATE(SUM('Lines'[amount]), 'Lines'[kind] = "sale")`. The snapshot `Products[revenue]` always represents the full import. Avoid summing the aggregate revenue and the line fact together. This model deliberately separates historical and future dates.

## Three report pages

Use a 16:9 page with a 24 px margin. Put the source caption below the page title. Use a single accent for selected series and reserve orange for review. Always include labels with conditional colors.

### 1. Sales performance

- Place `Daily[date]` and `Markets[country]` slicers above cards for gross sales, paid orders, units sold, average order value and sales growth.
- Plot `Daily[date]` against gross and net sales. Use `Daily[month]` for a monthly view. Sort a horizontal country bar by gross sales. Below it, show cancellation and return rates and estimated gross profit with the qualifier **Simulated costs**.
- Add a separate table headed **Lifetime product ranking** with `Products[sku_key]`, product name, revenue and units. Sort by gross revenue descending and keep ten products. Disable date and country interactions for that visual. For interactive SKU filtering use the optional line detail page above.
- Validate the unfiltered official extract against **£10,247,219.32** gross sales, **£9,771,318.16** net sales, **19,773** paid invoices and **5,561,384** units. The returns measure is zero because valid UCI credits are C-prefixed and classified as cancellations.

### 2. Customer intelligence

- Use `Customers[segment]` as a slicer. Show identified buyers, repeat buyer rate, mean spend and median recency above a segment-by-buyer-spend bar chart.
- Place frequency on the X axis and monetary value on Y, using `buyer_key` as point detail and segment as legend. Use a logarithmic Y axis if the largest buyers obscure the rest.
- Build a matrix with `Cohorts[cohort]` on rows, `age_months` on columns and `Retention` as the value. Format the background by proportion from zero to one and turn off row totals. Label it **All identified buyers**. This pre-aggregated matrix is independent of the segment slicer. The SQL view includes every observed month. To match the application, restrict `age_months` to 0–11.
- Check **4,334** identified buyers. For December 2010, 884 first observed buyers include 323 active in the following month. Month zero is 100%. Empty future cells are unobserved, whereas 0% means an observed month with no return visits. The first purchase seen in this window might follow earlier purchases outside the data.

### 3. Supply chain planning

- Subtitle this page **Simulated stock, suppliers and costs**. Use Inventory warehouse, ABC class and status slicers for cards showing products at reorder point, recommended units, estimated purchase cost and inventory value. Keep the independent store forecast chart unaffected by SKU and depot filters.
- Create a table with product key and name, warehouse, lead time, on-hand stock, reorder point, coverage, model, status, stockout probability and recommended units. Disable summation on row-level policy settings. Sort by risk descending. Read `model` to distinguish trained estimates from trailing-mean fallbacks.
- Add a single-select product slicer based on `Products[sku_key]` and a forecast chart using `Forecast[date]`, `units`, `lower` and `upper`. Use the **Trained SKU forecast units** measure when showing multiple SKUs. Do not sum interval bounds across products to claim a store interval.
- A separate chart uses `StoreForecast[date]` and **Store forecast units**. This is trained independently across all merchandise. It cannot be added to the selected SKU forecast. Inventory rows can exist without a fitted model. The supplied example includes 3,921 product rows and 90 future store dates.

Save locally with a clear source and reporting date in the filename. After refreshing via the script, use **Refresh** in Desktop and repeat the checks. If switching to demo or uploads, reconcile against the application's own full-range KPIs instead of the public reference totals.
