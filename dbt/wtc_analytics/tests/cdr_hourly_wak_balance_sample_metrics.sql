{% if target.name == 'sample' %}
with expected (
    msisdn,
    hour,
    hourly_cost_zar,
    avg_mrvzar_mid_price,
    avg_wakmrv_mid_price,
    hourly_cost_wak,
    cumulative_wak_balance
) as (
    values
        (
            '0900832094334',
            timestamp '2024-01-04 05:00:00',
            1306::numeric / 60,
            3::numeric,
            4::numeric,
            (1306::numeric / 60) / 12,
            (1306::numeric / 60) / 12
        ),
        (
            '1819145006871',
            timestamp '2024-01-04 06:00:00',
            179::numeric / 60,
            5::numeric,
            3::numeric,
            (179::numeric / 60) / 15,
            (179::numeric / 60) / 15
        ),
        (
            '0900832094334',
            timestamp '2024-01-04 14:00:00',
            794703::numeric * 49 / 1073741824,
            3::numeric,
            4::numeric,
            (794703::numeric * 49 / 1073741824) / 12,
            (1306::numeric / 60) / 12
                + (794703::numeric * 49 / 1073741824) / 12
        ),
        (
            '1819145006871',
            timestamp '2024-01-04 14:00:00',
            131072::numeric * 49 / 1073741824,
            3::numeric,
            4::numeric,
            (131072::numeric * 49 / 1073741824) / 12,
            (179::numeric / 60) / 15
                + (131072::numeric * 49 / 1073741824) / 12
        )
),

actual as (
    select *
    from {{ ref('cdr_hourly_wak_balance') }}
),

missing_or_incorrect as (
    select expected.*
    from expected
    left join actual
        on actual.msisdn = expected.msisdn
        and actual.hour = expected.hour
    where actual.balance_id is null
        or abs(actual.hourly_cost_zar - expected.hourly_cost_zar) > 0.0000000001
        or actual.avg_mrvzar_mid_price
            is distinct from expected.avg_mrvzar_mid_price
        or actual.avg_wakmrv_mid_price
            is distinct from expected.avg_wakmrv_mid_price
        or abs(actual.hourly_cost_wak - expected.hourly_cost_wak) > 0.0000000001
        or abs(
            actual.cumulative_wak_balance
            - expected.cumulative_wak_balance
        ) > 0.0000000001
),

unexpected as (
    select actual.msisdn, actual.hour
    from actual
    left join expected
        on actual.msisdn = expected.msisdn
        and actual.hour = expected.hour
    where expected.msisdn is null
)

select * from missing_or_incorrect
union all
select
    unexpected.msisdn,
    unexpected.hour,
    null::numeric,
    null::numeric,
    null::numeric,
    null::numeric,
    null::numeric
from unexpected
{% else %}
select
    null::text as msisdn,
    null::timestamp as hour,
    null::numeric as hourly_cost_zar,
    null::numeric as avg_mrvzar_mid_price,
    null::numeric as avg_wakmrv_mid_price,
    null::numeric as hourly_cost_wak,
    null::numeric as cumulative_wak_balance
where false
{% endif %}
