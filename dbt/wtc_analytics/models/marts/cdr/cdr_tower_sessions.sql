{{ config(materialized='table') }}

with ordered_events as (
    select
        data_usage_id as record_id,
        msisdn,
        tower_id,
        event_datetime,
        lag(tower_id) over (
            partition by msisdn
            order by event_datetime, data_usage_id
        ) as previous_tower_id
    from {{ ref('stg_cdr_data_usage') }}
),

flagged_events as (
    select
        record_id,
        msisdn,
        tower_id,
        event_datetime,
        case
            when previous_tower_id = tower_id then 0
            else 1
        end as is_new_run
    from ordered_events
),

numbered_runs as (
    select
        record_id,
        msisdn,
        tower_id,
        event_datetime,
        sum(is_new_run) over (
            partition by msisdn
            order by event_datetime, record_id
            rows between unbounded preceding and current row
        ) as run_id
    from flagged_events
),

qualifying_sessions as (
    select
        msisdn,
        tower_id,
        run_id,
        min(event_datetime) as session_start,
        max(event_datetime) as session_end,
        count(*)::bigint as event_count,
        (array_agg(record_id order by event_datetime, record_id))[1]
            as first_record_id,
        (array_agg(record_id order by event_datetime desc, record_id desc))[1]
            as last_record_id
    from numbered_runs
    group by msisdn, tower_id, run_id
    having count(*) >= 3
)

select
    md5(
        jsonb_build_array(
            msisdn,
            tower_id,
            first_record_id,
            last_record_id
        )::text
    ) as session_id,
    msisdn,
    tower_id,
    session_start,
    session_end,
    event_count,
    first_record_id,
    last_record_id
from qualifying_sessions
