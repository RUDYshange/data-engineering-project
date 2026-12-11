with ordered_bars as (
    select
        *,
        lag(close_price) over (
            partition by interval_code, pair_name
            order by bar_start
        ) as expected_previous_close,
        lag(ema_8) over (
            partition by interval_code, pair_name
            order by bar_start
        ) as previous_ema_8,
        lag(ema_21) over (
            partition by interval_code, pair_name
            order by bar_start
        ) as previous_ema_21,
        lag(atr_8) over (
            partition by interval_code, pair_name
            order by bar_start
        ) as previous_atr_8,
        lag(atr_21) over (
            partition by interval_code, pair_name
            order by bar_start
        ) as previous_atr_21,
        avg(true_range) over (
            partition by interval_code, pair_name
            order by bar_start
            rows between 7 preceding and current row
        ) as expected_atr_8_seed,
        avg(true_range) over (
            partition by interval_code, pair_name
            order by bar_start
            rows between 20 preceding and current row
        ) as expected_atr_21_seed
    from {{ ref('forex_technicals_ohlc') }}
),

checks as (
    select *
    from ordered_bars
    where high_price < low_price
        or open_price < low_price
        or open_price > high_price
        or close_price < low_price
        or close_price > high_price
        or (
            expected_previous_close is null
            and abs(true_range - (high_price - low_price)) > 0.0000000001
        )
        or (
            expected_previous_close is not null
            and abs(
                true_range - greatest(
                    high_price - low_price,
                    abs(high_price - expected_previous_close),
                    abs(low_price - expected_previous_close)
                )
            ) > 0.0000000001
        )
        or (
            bar_number = 1
            and (
                abs(ema_8 - open_price) > 0.0000000001
                or abs(ema_21 - open_price) > 0.0000000001
            )
        )
        or (
            bar_number > 1
            and (
                abs(
                    ema_8 - (
                        open_price * (2::numeric / 9)
                        + previous_ema_8 * (7::numeric / 9)
                    )
                ) > 0.0000000001
                or abs(
                    ema_21 - (
                        open_price * (2::numeric / 22)
                        + previous_ema_21 * (20::numeric / 22)
                    )
                ) > 0.0000000001
            )
        )
        or (
            bar_number < 8 and atr_8 is not null
        )
        or (
            bar_number = 8
            and (
                atr_8 is null
                or abs(atr_8 - expected_atr_8_seed) > 0.0000000001
            )
        )
        or (
            bar_number > 8
            and (
                atr_8 is null
                or abs(
                    atr_8 - (
                        previous_atr_8 * (7::numeric / 8)
                        + true_range * (1::numeric / 8)
                    )
                ) > 0.0000000001
            )
        )
        or (
            bar_number < 21 and atr_21 is not null
        )
        or (
            bar_number = 21
            and (
                atr_21 is null
                or abs(atr_21 - expected_atr_21_seed) > 0.0000000001
            )
        )
        or (
            bar_number > 21
            and (
                atr_21 is null
                or abs(
                    atr_21 - (
                        previous_atr_21 * (20::numeric / 21)
                        + true_range * (1::numeric / 21)
                    )
                ) > 0.0000000001
            )
        )
)

select
    technical_id,
    interval_code,
    pair_name,
    bar_start
from checks
