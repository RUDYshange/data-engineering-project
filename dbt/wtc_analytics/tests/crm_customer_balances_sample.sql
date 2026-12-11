{% if target.name == 'sample' %}
-- Each sample account has usage, an address and one device.
with expected (
    account_id,
    msisdn,
    owner_name,
    city,
    device_count,
    primary_device_name,
    devices
) as (
    values
        (
            10001,
            '0900832094334',
            'Amina Dlamini',
            'Johannesburg',
            1,
            'Example Phone',
            'Example Phone (Mobile, Android)'
        ),
        (
            10002,
            '1819145006871',
            'Thabo Mokoena',
            'Cape Town',
            1,
            'Sample Tablet',
            'Sample Tablet (Tablet, iOS)'
        )
),

actual as (
    select distinct
        account_id,
        msisdn,
        owner_name,
        city,
        device_count,
        primary_device_name,
        devices
    from {{ ref('crm_customer_balances') }}
)

select 'missing' as problem, *
from (select * from expected except select * from actual) as missing
union all
select 'unexpected' as problem, *
from (select * from actual except select * from expected) as unexpected
{% else %}
select 1 where false
{% endif %}
