{% if target.name == 'sample' %}
with expected (
    bar_start,
    open_price,
    high_price,
    low_price,
    close_price,
    true_range,
    ema_8,
    ema_21,
    atr_8,
    atr_21
) as (
    values
        (
            timestamp '2024-01-01 00:00:00',
            1.2445::numeric,
            1.2645::numeric,
            1.2445::numeric,
            1.2645::numeric,
            0.02::numeric,
            1.2445::numeric,
            1.2445::numeric,
            null::numeric,
            null::numeric
        ),
        (
            timestamp '2024-01-01 20:00:00',
            1.4445::numeric,
            1.4645::numeric,
            1.4445::numeric,
            1.4645::numeric,
            0.02::numeric,
            1.40972970934097680397093411175::numeric,
            1.35936436280241436864020760470::numeric,
            0.02::numeric,
            0.02::numeric
        )
),

actual as (
    select *
    from {{ ref('forex_technicals_ohlc') }}
    where interval_code = 'H1'
        and pair_name = 'MRVZAR'
),

missing_or_incorrect as (
    select expected.*
    from expected
    left join actual using (bar_start)
    where actual.technical_id is null
        or abs(actual.open_price - expected.open_price) > 0.0000000001
        or abs(actual.high_price - expected.high_price) > 0.0000000001
        or abs(actual.low_price - expected.low_price) > 0.0000000001
        or abs(actual.close_price - expected.close_price) > 0.0000000001
        or abs(actual.true_range - expected.true_range) > 0.0000000001
        or abs(actual.ema_8 - expected.ema_8) > 0.0000000001
        or abs(actual.ema_21 - expected.ema_21) > 0.0000000001
        or actual.atr_8 is distinct from expected.atr_8
        or actual.atr_21 is distinct from expected.atr_21
)

select * from missing_or_incorrect
{% else %}
select
    null::timestamp as bar_start,
    null::numeric as open_price,
    null::numeric as high_price,
    null::numeric as low_price,
    null::numeric as close_price,
    null::numeric as true_range,
    null::numeric as ema_8,
    null::numeric as ema_21,
    null::numeric as atr_8,
    null::numeric as atr_21
where false
{% endif %}
