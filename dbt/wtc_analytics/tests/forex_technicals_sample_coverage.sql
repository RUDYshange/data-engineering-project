{% if target.name == 'sample' %}
with expected as (
    select intervals.interval_code, pairs.pair_name
    from (values ('M1'::text), ('M30'::text), ('H1'::text)) as intervals(interval_code)
    cross join (values ('MRVZAR'::text), ('WAKMRV'::text)) as pairs(pair_name)
),

actual as (
    select interval_code, pair_name, count(*) as bar_count
    from {{ ref('forex_technicals_ohlc') }}
    group by interval_code, pair_name
)

select expected.interval_code, expected.pair_name
from expected
left join actual using (interval_code, pair_name)
where actual.bar_count is null or actual.bar_count < 21
{% else %}
select null::text as interval_code, null::text as pair_name
where false
{% endif %}
