{% docs cdr_tower_sessions %}

One row represents a contiguous run of CDR data-usage events for one `msisdn`
on one tower. Events are ordered by `event_datetime`, then by the unique
`data_usage_id` to make equal-timestamp ordering deterministic. A tower change
starts a new run; a run is emitted only when it contains at least three rows.
There is no maximum time-gap rule, so a gap alone does not split a run.

The model uses `stg_cdr_data_usage`, the available staging model corresponding
to the plan's proposed `stg_cdr_data`. Voice-call events are not included.
`first_record_id` and `last_record_id` retain references to the source events,
and `session_id` is derived from the subscriber, tower, and those boundary IDs.
The source timestamps are timezone-naive and are preserved without conversion.

{% enddocs %}
