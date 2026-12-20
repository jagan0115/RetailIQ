# RetailIQ on a resume

**RetailIQ | Python, SQL, FastAPI, React, TypeScript, scikit-learn, XGBoost, Power BI**

Choose the two or three bullets most relevant to the role.

- Built a validated retail ingestion pipeline for 541,909 UCI invoice rows, retaining 531,205 merchandise lines and separating sale orders from credit invoices in a relational reporting model.
- Developed a React and FastAPI analytics dashboard with country, product and date filters, role-based access, and CSV, Excel and PDF exports for five report families.
- Compared five daily forecasting families using expanding-window validation. The selected Random Forest achieved 23.84% WAPE on a 28-day aggregate holdout versus 28.56% for a weekly seasonal baseline.
- Segmented 4,334 identified buyers using scaled RFM features and K-Means, and implemented monthly retention cohorts, pairwise Apriori rules and anomaly review.
- Built an inventory simulator using forecast demand, lead time, service level and simulated costs to compare reorder quantities, safety stock and projected shortages.
- Prepared nine reconciled Power BI extracts with DAX measures, Power Query transformations and SQL reporting views for sales, customers and supply planning.

## How to substantiate the claims

The measurements use [UCI Online Retail](https://doi.org/10.24432/C5BW33). The [evaluation notes](ML_EXPLANATION.md) describe the experiment. Run the application, select the full date range and inspect the model table before quoting a result. Explain what you implemented, how AI assistance was used, and what you independently verified.

These bullets make no claims about live deployment, prevented fraud, realized cost savings or a published Power BI report. The inventory inputs are simulated and the Power BI deliverable is a reproducible build kit. SKU-level forecast error was materially higher than the aggregate result.
