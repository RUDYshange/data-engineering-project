with usage_hours as (
    select date_trunc('hour', event_datetime) as hour
    from {{ ref('stg_cdr_data_usage') }}

    union

    select date_trunc('hour', start_time) as hour
    from {{ ref('stg_cdr_voice_calls') }}
),

hourly_rates as (
    select
        date_trunc('hour', tick_timestamp) as hour,
        avg((bid_price + ask_price) / 2::numeric)
            filter (where pair_name = 'MRVZAR') as avg_mrvzar_mid_price,
        avg((bid_price + ask_price) / 2::numeric)
            filter (where pair_name = 'WAKMRV') as avg_wakmrv_mid_price
    from {{ ref('stg_forex_ticks') }}
    where pair_name in ('MRVZAR', 'WAKMRV')
    group by date_trunc('hour', tick_timestamp)
)

select usage_hours.hour
from usage_hours
left join hourly_rates using (hour)
where hourly_rates.avg_mrvzar_mid_price is null
    or hourly_rates.avg_wakmrv_mid_price is null
    or hourly_rates.avg_mrvzar_mid_price <= 0
    or hourly_rates.avg_wakmrv_mid_price <= 0
