{{ config(materialized='table') }}

-- CRM Data 1: one row per CRM account per hour of usage, flattening the
-- account's user, address and device details next to the hourly cost and
-- running WAK balance of the account's phone number.

with latest_accounts as (
    -- The raw table keeps every CDC version; use each account's latest.
    select distinct on (account_id)
        account_id,
        owner_name,
        email,
        phone_number
    from {{ ref('stg_crm_accounts') }}
    order by account_id, modified_ts desc, raw_id desc
),

latest_addresses as (
    select distinct on (account_id)
        account_id,
        street_address,
        city,
        state,
        postal_code,
        country
    from {{ ref('stg_crm_addresses') }}
    order by account_id, modified_ts desc, raw_id desc
),

latest_devices as (
    select distinct on (device_id)
        device_id,
        account_id,
        device_name,
        device_type,
        device_os,
        modified_ts,
        raw_id
    from {{ ref('stg_crm_devices') }}
    order by device_id, modified_ts desc, raw_id desc
),

account_devices as (
    -- An account can own several devices; flatten them to one row.
    select
        account_id,
        count(*)::integer as device_count,
        string_agg(
            device_name || ' (' || device_type || ', ' || device_os || ')',
            '; '
            order by device_id
        ) as devices,
        (array_agg(device_id order by modified_ts desc, raw_id desc))[1]
            as primary_device_id,
        (array_agg(device_name order by modified_ts desc, raw_id desc))[1]
            as primary_device_name,
        (array_agg(device_type order by modified_ts desc, raw_id desc))[1]
            as primary_device_type,
        (array_agg(device_os order by modified_ts desc, raw_id desc))[1]
            as primary_device_os
    from latest_devices
    where account_id is not null
    group by account_id
)

select
    md5(jsonb_build_array(accounts.account_id, balances.hour)::text)
        as customer_balance_id,
    balances.hour,
    accounts.account_id,
    balances.msisdn,
    accounts.owner_name,
    accounts.email,
    addresses.street_address,
    addresses.city,
    addresses.state,
    addresses.postal_code,
    addresses.country,
    coalesce(devices.device_count, 0) as device_count,
    devices.devices,
    devices.primary_device_id,
    devices.primary_device_name,
    devices.primary_device_type,
    devices.primary_device_os,
    balances.event_count,
    balances.hourly_cost_zar,
    balances.avg_mrvzar_mid_price,
    balances.avg_wakmrv_mid_price,
    balances.hourly_cost_wak,
    balances.cumulative_wak_balance
from {{ ref('cdr_hourly_wak_balance') }} as balances
inner join latest_accounts as accounts
    on accounts.phone_number = balances.msisdn
left join latest_addresses as addresses
    on addresses.account_id = accounts.account_id
left join account_devices as devices
    on devices.account_id = accounts.account_id
