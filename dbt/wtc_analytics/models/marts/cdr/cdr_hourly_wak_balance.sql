{{ config(materialized='table') }}

with data_events as (
    select
        date_trunc('hour', event_datetime) as hour,
        msisdn,
        (
            (up_bytes::numeric + down_bytes::numeric)
            * 49::numeric
            / 1073741824::numeric
        ) as cost_zar,
        data_usage_id,
        null::bigint as voice_call_id
    from {{ ref('stg_cdr_data_usage') }}
),

voice_events as (
    select
        date_trunc('hour', start_time) as hour,
        msisdn,
        call_duration_sec::numeric / 60::numeric as cost_zar,
        null::bigint as data_usage_id,
        voice_call_id
    from {{ ref('stg_cdr_voice_calls') }}
),

events as (
    select * from data_events
    union all
    select * from voice_events
),

hourly_usage as (
    select
        hour,
        msisdn,
        sum(cost_zar) as hourly_cost_zar,
        count(*)::bigint as event_count,
        min(data_usage_id) as data_usage_id,
        min(voice_call_id) as voice_call_id
    from events
    group by hour, msisdn
),

tick_mid_prices as (
    select
        tick_id,
        tick_timestamp,
        date_trunc('hour', tick_timestamp) as hour,
        pair_name,
        (bid_price + ask_price) / 2::numeric as mid_price
    from {{ ref('stg_forex_ticks') }}
    where pair_name in ('MRVZAR', 'WAKMRV')
),

hourly_fx_rates as (
    select
        hour,
        avg(mid_price) filter (where pair_name = 'MRVZAR')
            as avg_mrvzar_mid_price,
        avg(mid_price) filter (where pair_name = 'WAKMRV')
            as avg_wakmrv_mid_price,
        min(tick_id) filter (where pair_name = 'MRVZAR')
            as mrvzar_tick_id,
        min(tick_id) filter (where pair_name = 'WAKMRV')
            as wakmrv_tick_id
    from tick_mid_prices
    group by hour
),

hourly_costs as (
    select
        usage.hour,
        usage.msisdn,
        usage.hourly_cost_zar,
        usage.event_count,
        usage.data_usage_id,
        usage.voice_call_id,
        rates.avg_mrvzar_mid_price,
        rates.avg_wakmrv_mid_price,
        rates.mrvzar_tick_id,
        rates.wakmrv_tick_id,
        usage.hourly_cost_zar
            / (
                rates.avg_mrvzar_mid_price
                * rates.avg_wakmrv_mid_price
            ) as hourly_cost_wak
    from hourly_usage as usage
    inner join hourly_fx_rates as rates
        on usage.hour = rates.hour
    where rates.avg_mrvzar_mid_price > 0
        and rates.avg_wakmrv_mid_price > 0
),

balances as (
    select
        *,
        sum(hourly_cost_wak) over (
            partition by msisdn
            order by hour
            rows between unbounded preceding and current row
        ) as cumulative_wak_balance
    from hourly_costs
)

select
    md5(jsonb_build_array(hour, msisdn)::text) as balance_id,
    hour,
    msisdn,
    event_count,
    hourly_cost_zar,
    avg_mrvzar_mid_price,
    avg_wakmrv_mid_price,
    hourly_cost_wak,
    cumulative_wak_balance,
    data_usage_id,
    voice_call_id,
    mrvzar_tick_id,
    wakmrv_tick_id
from balances
