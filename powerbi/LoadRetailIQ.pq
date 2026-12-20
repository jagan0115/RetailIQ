// Power Query function. Define a text parameter RetailFolder before invoking.
(tableName as text) as table =>
let
    Folder = Text.TrimEnd(RetailFolder, {"\", "/"}),
    Content = File.Contents(Folder & "\" & tableName & ".csv"),
    Csv = Csv.Document(Content, [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Csv, [PromoteAllScalars=true]),
    Fields = Table.ColumnNames(Headers),
    Blanks = Table.ReplaceValue(Headers, "", null, Replacer.ReplaceValue, Fields),
    Dates = {"date","start_date","end_date","activity_month","cohort"},
    Integers = {
        "rows","sku_key","buyer_key","age_months","cohort_size","active_customers","orders",
        "cancellations","returns","recency","frequency","on_hand","lead_time","safety_stock",
        "reorder_point","eoq","recommended","hour","item_id","quantity","dataset_id"
    },
    Decimals = {
        "units","daily_demand","risk","service_level","turnover","coverage","lower","upper"
    },
    Money = {
        "revenue","net_revenue","estimated_profit","monetary","holding_cost","unit_cost",
        "order_cost","unit_price","amount","net_amount","simulated_unit_cost"
    },
    TypeOf = (field as text) =>
        if List.Contains(Dates, field) then type date
        else if List.Contains(Integers, field) then Int64.Type
        else if List.Contains(Decimals, field) then type number
        else if List.Contains(Money, field) then Currency.Type
        else type text,
    Typed = Table.TransformColumnTypes(Blanks, List.Transform(Fields, each {_, TypeOf(_)}), "en-US"),
    Output = if tableName = "Daily" then
        Table.AddColumn(Typed, "month", each Date.StartOfMonth([date]), type date)
        else Typed
in
    Output
