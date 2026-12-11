{% docs cdr_hourly_wak_balance %}

One row represents one subscriber's CDR usage in one timestamp hour. Data is
billed at 49 ZAR per GiB (1,073,741,824 bytes); voice is billed at 1 ZAR per
minute, prorated by call duration in seconds. Data and voice costs are added
to produce the hour's ZAR cost.

For each event hour, the conversion rate for each required pair is the
arithmetic mean of the tick mid-prices in that same hour, where a mid-price is
the mean of bid and ask. The ZAR cost is converted to WAK as
`hourly_cost_zar / (avg_MRVZAR_mid_price * avg_WAKMRV_mid_price)`, matching
the stream worker's conversion formula. No tick from another hour is carried
forward; an hour without positive average prices for both pairs is reported by
the FX coverage data test and has no balance row.

The cumulative balance is the running sum of hourly WAK costs per subscriber,
ordered by the timezone-naive source hour. Source timestamps are preserved as
stored; no timezone conversion, EMA, ATR, or session inference is applied.
`data_usage_id`, `voice_call_id`, `mrvzar_tick_id`, and `wakmrv_tick_id` are
nullable lineage references to the lowest source IDs in their category for
the hour and subscriber (for CDR) or hour and pair (for forex). A null CDR
reference means that category had no events in that subscriber-hour.

{% enddocs %}
