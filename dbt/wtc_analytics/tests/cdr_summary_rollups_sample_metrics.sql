with expected (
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
) as (
    {% if target.name == 'sample' %}
    values
        (
            15, timestamp '2024-01-04 14:30:00', '0900832094334',
            'data', 'audio', 2, 0, 146007, 648696, 794703
        ),
        (
            30, timestamp '2024-01-04 14:30:00', '0900832094334',
            'data', 'audio', 2, 0, 146007, 648696, 794703
        ),
        (
            60, timestamp '2024-01-04 14:00:00', '0900832094334',
            'data', 'audio', 2, 0, 146007, 648696, 794703
        ),
        (
            15, timestamp '2024-01-04 05:45:00', '0900832094334',
            'call', 'voice', 2, 1306, 0, 0, 0
        ),
        (
            30, timestamp '2024-01-04 05:30:00', '0900832094334',
            'call', 'voice', 2, 1306, 0, 0, 0
        ),
        (
            60, timestamp '2024-01-04 05:00:00', '0900832094334',
            'call', 'voice', 2, 1306, 0, 0, 0
        )
    {% else %}
    select
        null::integer,
        null::timestamp,
        null::text,
        null::text,
        null::text,
        null::bigint,
        null::bigint,
        null::bigint,
        null::bigint,
        null::bigint
    where false
    {% endif %}
),

actual as (
    select *
    from {{ ref('cdr_summary_rollups') }}
)

select expected.*
from expected
left join actual
    on actual.window_minutes = expected.window_minutes
    and actual.window_start = expected.window_start
    and actual.msisdn = expected.msisdn
    and actual.usage_category = expected.usage_category
    and actual.usage_type = expected.usage_type
where actual.rollup_id is null
    or actual.event_count is distinct from expected.event_count
    or actual.call_duration_seconds is distinct from expected.call_duration_seconds
    or actual.up_bytes is distinct from expected.up_bytes
    or actual.down_bytes is distinct from expected.down_bytes
    or actual.total_bytes is distinct from expected.total_bytes
