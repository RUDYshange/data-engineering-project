{{ config(materialized='table') }}

with recursive tick_prices as (
    select
        tick_id,
        tick_timestamp,
        pair_name,
        (bid_price + ask_price) / 2::numeric as mid_price
    from {{ ref('stg_forex_ticks') }}
),

bar_ticks as (
    select
        'M1'::text as interval_code,
        date_trunc('minute', tick_timestamp) as bar_start,
        *
    from tick_prices

    union all

    select
        'M30'::text as interval_code,
        date_trunc('hour', tick_timestamp)
            + floor(extract(minute from tick_timestamp) / 30)::integer
                * interval '30 minutes' as bar_start,
        *
    from tick_prices

    union all

    select
        'H1'::text as interval_code,
        date_trunc('hour', tick_timestamp) as bar_start,
        *
    from tick_prices
),

ohlc_bars as (
    select
        interval_code,
        bar_start,
        pair_name,
        (array_agg(mid_price order by tick_timestamp, tick_id))[1]
            as open_price,
        max(mid_price) as high_price,
        min(mid_price) as low_price,
        (array_agg(mid_price order by tick_timestamp desc, tick_id desc))[1]
            as close_price,
        count(*)::bigint as tick_count,
        (array_agg(tick_id order by tick_timestamp, tick_id))[1]
            as first_tick_id,
        (array_agg(tick_id order by tick_timestamp desc, tick_id desc))[1]
            as last_tick_id
    from bar_ticks
    group by interval_code, bar_start, pair_name
),

ordered_bars as (
    select
        *,
        row_number() over (
            partition by interval_code, pair_name
            order by bar_start
        ) as bar_number,
        lag(close_price) over (
            partition by interval_code, pair_name
            order by bar_start
        ) as previous_close
    from ohlc_bars
),

bars_with_true_range as (
    select
        *,
        case
            when previous_close is null then high_price - low_price
            else greatest(
                high_price - low_price,
                abs(high_price - previous_close),
                abs(low_price - previous_close)
            )
        end as true_range
    from ordered_bars
),

bars_with_atr_seed as (
    select
        *,
        sum(true_range) over (
            partition by interval_code, pair_name
            order by bar_start
            rows between 7 preceding and current row
        ) as true_range_sum_8,
        sum(true_range) over (
            partition by interval_code, pair_name
            order by bar_start
            rows between 20 preceding and current row
        ) as true_range_sum_21
    from bars_with_true_range
),

indicators (
    interval_code,
    bar_start,
    pair_name,
    bar_number,
    open_price,
    high_price,
    low_price,
    close_price,
    tick_count,
    first_tick_id,
    last_tick_id,
    previous_close,
    true_range,
    ema_8,
    ema_21,
    atr_8,
    atr_21
) as (
    select
        interval_code,
        bar_start,
        pair_name,
        bar_number,
        open_price,
        high_price,
        low_price,
        close_price,
        tick_count,
        first_tick_id,
        last_tick_id,
        previous_close,
        true_range,
        open_price as ema_8,
        open_price as ema_21,
        null::numeric as atr_8,
        null::numeric as atr_21
    from bars_with_atr_seed
    where bar_number = 1

    union all

    select
        next_bar.interval_code,
        next_bar.bar_start,
        next_bar.pair_name,
        next_bar.bar_number,
        next_bar.open_price,
        next_bar.high_price,
        next_bar.low_price,
        next_bar.close_price,
        next_bar.tick_count,
        next_bar.first_tick_id,
        next_bar.last_tick_id,
        next_bar.previous_close,
        next_bar.true_range,
        next_bar.open_price * (2::numeric / 9)
            + previous_bar.ema_8 * (7::numeric / 9) as ema_8,
        next_bar.open_price * (2::numeric / 22)
            + previous_bar.ema_21 * (20::numeric / 22) as ema_21,
        case
            when next_bar.bar_number < 8 then null::numeric
            when next_bar.bar_number = 8
                then next_bar.true_range_sum_8 / 8
            else previous_bar.atr_8 * (7::numeric / 8)
                + next_bar.true_range * (1::numeric / 8)
        end as atr_8,
        case
            when next_bar.bar_number < 21 then null::numeric
            when next_bar.bar_number = 21
                then next_bar.true_range_sum_21 / 21
            else previous_bar.atr_21 * (20::numeric / 21)
                + next_bar.true_range * (1::numeric / 21)
        end as atr_21
    from indicators as previous_bar
    inner join bars_with_atr_seed as next_bar
        on next_bar.interval_code = previous_bar.interval_code
        and next_bar.pair_name = previous_bar.pair_name
        and next_bar.bar_number = previous_bar.bar_number + 1
)

select
    md5(
        jsonb_build_array(interval_code, pair_name, bar_start)::text
    ) as technical_id,
    interval_code,
    bar_start,
    pair_name,
    bar_number,
    open_price,
    high_price,
    low_price,
    close_price,
    tick_count,
    true_range,
    ema_8,
    ema_21,
    atr_8,
    atr_21,
    first_tick_id,
    last_tick_id
from indicators
