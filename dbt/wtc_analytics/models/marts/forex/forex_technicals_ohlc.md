{% docs forex_technicals_ohlc %}

One row represents one currency pair and one observed bar in the M1, M30, or
H1 interval. A tick's price is its bid/ask midpoint. Open and close are the
first and last midpoint in timestamp order (tick ID breaks timestamp ties);
high and low are the maximum and minimum midpoints.

Only intervals containing at least one tick are emitted. Missing intervals
are not forward-filled, so indicator periods count observed bars rather than
elapsed clock intervals. Source timestamps are preserved as provided.

EMA-8 and EMA-21 use the open price, are seeded from the first observed bar's
open, and then use `k = 2 / (N + 1)` as recorded in Decision 12. True Range is
`H - L` for the first bar, then
`max(H - L, |H - previous C|, |L - previous C|)`.

Decision 12 permits Wilder/EMA smoothing for ATR but the referenced
spreadsheet was not present in the available project folders. This model uses
the conventional Wilder ATR interpretation: the first ATR is the arithmetic
mean of the first N True Range values; later bars use
`((N - 1) * previous ATR + current TR) / N`. ATR values remain null until N
observed bars are available. Confirm this assumption against the team's
spreadsheet before treating it as the final reconciliation.

{% enddocs %}
