{% docs staging_modeling_decisions %}

These staging models expose one row per persisted raw event or CRM change record.
They retain the source identifiers and values, with only identifiers renamed to
make their meaning clear. They do not deduplicate events or collapse CRM records
to a current-state view.

The raw event identifiers are the staging unique keys. CDR's proposed natural
deduplication combinations are not guaranteed to identify real-world events
uniquely, so staging does not use them to drop records.

Source timestamps are kept as timezone-naive timestamps because the raw DDL and
generators provide timestamps without timezone offsets. A later model must not
assume a local timezone without an agreed source-timezone decision.

These feeds have no common session key. Staging therefore does not infer a CDR
session boundary. Forex staging retains each tick without calculating
indicators. The downstream `forex_technicals_ohlc` model builds observed M1,
M30, and H1 bars and calculates EMA/ATR according to Decision 12; its interval,
ordering, and smoothing choices are documented with that model.

Only CRM addresses and devices have an explicit account relationship in the
available source contract. CDR and forex events are independent feeds, so
staging does not invent cross-feed relationships.

{% enddocs %}
