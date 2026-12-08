# Commodities Market Data ETL Pipeline & Risk Analytics

End-to-end Python ETL pipeline and Streamlit dashboard for WTI Crude, Brent Crude, Natural Gas, and Gold.


Commodities Market Data ETL Pipeline & Risk Analytics

Production-grade incremental ETL pipeline, SQLite time-series warehouse, and quantitative risk dashboard for global energy & metals futures.Architecture • Engineering Trade-Offs • Quantitative Risk • QuickstartExecutive OverviewCommodity trading desks rely on clean, reconciled end-of-day settlement curves across correlated energy and macro benchmarks. This platform automates daily ingestion, schema validation, anomaly quarantine, and risk analytics across four core futures contracts:TickerCommodityExchange / BenchmarkFundamental Price DriversCL=FWTI Crude OilNYMEX Light Sweet CrudeCushing inventory levels, US shale output, refinery utilizationBZ=FBrent Crude OilICE North Sea BenchmarkOPEC+ production quotas, seaborne supply, geopolitical riskNG=FHenry Hub Natural GasNYMEX Natural GasHeating/cooling degree days, LNG export flows, EIA storageGC=FGold FuturesCOMEX Precious MetalsUS real yields, DXY strength, central bank reserve demandSystem Architecture
