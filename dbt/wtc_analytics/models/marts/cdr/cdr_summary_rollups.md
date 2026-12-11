{% docs cdr_summary_rollups %}

One row represents a subscriber, event category and event type in one time
window. The model emits aligned 15-minute, 30-minute and 60-minute windows.
Windows are anchored to the timestamp's calendar hour; the 30-minute windows
start at minute 00 or 30, and the 15-minute windows at minute 00, 15, 30 or 45.

Call rows group by `call_type`; `event_count` is the call count and
`call_duration_seconds` is the sum of call durations. Data rows group by
`data_type`; `event_count` is the source event count and byte columns sum the
upstream and downstream usage. Metrics not applicable to a category are zero.
This long-form grain keeps different call and data types separate without
inflating totals in a join.

Buckets use event timestamps, not ingestion time. The raw timestamps have no
timezone offset, so this model preserves their stored values and does not
perform timezone conversion. A source-timezone decision is still required
before interpreting the bucket starts as local time or UTC.

This is an interval summary, not a tower session model; it does not apply the
separate CDR-2 consecutive-interaction session rule. No relationship test is
defined because the CDR source contract has no foreign-key relationship for
these rollups.

{% enddocs %}
