with expected (
    msisdn,
    tower_id,
    session_start,
    session_end,
    event_count,
    first_record_id,
    last_record_id
) as (
    {% if target.name == 'sample' %}
    values
        (
            '0900832094334',
            1629,
            timestamp '2024-01-04 14:35:46.333473',
            timestamp '2024-01-04 14:40:00.000000',
            3::bigint,
            1::bigint,
            4::bigint
        ),
        (
            '0900832094334',
            1629,
            timestamp '2024-01-04 14:43:00.000000',
            timestamp '2024-01-04 14:45:00.000000',
            3::bigint,
            6::bigint,
            8::bigint
        )
    {% else %}
    select
        null::text,
        null::integer,
        null::timestamp,
        null::timestamp,
        null::bigint,
        null::bigint,
        null::bigint
    where false
    {% endif %}
),

actual (
    msisdn,
    tower_id,
    session_start,
    session_end,
    event_count,
    first_record_id,
    last_record_id
) as (
    {% if target.name == 'sample' %}
    select
        msisdn,
        tower_id,
        session_start,
        session_end,
        event_count,
        first_record_id,
        last_record_id
    from {{ ref('cdr_tower_sessions') }}
    {% else %}
    select
        null::text,
        null::integer,
        null::timestamp,
        null::timestamp,
        null::bigint,
        null::bigint,
        null::bigint
    where false
    {% endif %}
),

missing_sessions as (
    select * from expected
    except
    select * from actual
),

unexpected_sessions as (
    select * from actual
    except
    select * from expected
)

select * from missing_sessions
union all
select * from unexpected_sessions
