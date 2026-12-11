{{ config(materialized='table') }}

with data_events as (
    select
        msisdn,
        event_datetime as event_timestamp,
        'data'::text as usage_category,
        data_type as usage_type,
        0::bigint as call_duration_seconds,
        up_bytes::bigint as up_bytes,
        down_bytes::bigint as down_bytes
    from {{ ref('stg_cdr_data_usage') }}
),

call_events as (
    select
        msisdn,
        start_time as event_timestamp,
        'call'::text as usage_category,
        call_type as usage_type,
        call_duration_sec::bigint as call_duration_seconds,
        0::bigint as up_bytes,
        0::bigint as down_bytes
    from {{ ref('stg_cdr_voice_calls') }}
),

events as (
    select * from data_events
    union all
    select * from call_events
),

windowed_events as (
    select
        15::integer as window_minutes,
        date_trunc('hour', event_timestamp)
            + floor(extract(minute from event_timestamp) / 15)::integer
                * interval '15 minutes' as window_start,
        *
    from events

    union all

    select
        30::integer as window_minutes,
        date_trunc('hour', event_timestamp)
            + floor(extract(minute from event_timestamp) / 30)::integer
                * interval '30 minutes' as window_start,
        *
    from events

    union all

    select
        60::integer as window_minutes,
        date_trunc('hour', event_timestamp) as window_start,
        *
    from events
),

aggregated as (
    select
        window_minutes,
        window_start,
        msisdn,
        usage_category,
        usage_type,
        count(*)::bigint as event_count,
        sum(call_duration_seconds)::bigint as call_duration_seconds,
        sum(up_bytes)::bigint as up_bytes,
        sum(down_bytes)::bigint as down_bytes,
        sum(up_bytes + down_bytes)::bigint as total_bytes
    from windowed_events
    group by
        window_minutes,
        window_start,
        msisdn,
        usage_category,
        usage_type
)

select
    md5(
        jsonb_build_array(
            window_minutes,
            window_start,
            msisdn,
            usage_category,
            usage_type
        )::text
    ) as rollup_id,
    window_minutes,
    window_start,
    msisdn,
    usage_category,
    usage_type,
    event_count,
    call_duration_seconds,
    up_bytes,
    down_bytes,
    total_bytes
from aggregated
