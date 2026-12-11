-- Every customer row must carry exactly the cost and balance of its phone
-- number's hour in cdr_hourly_wak_balance, and that phone number must be
-- the account's current phone number.
select customer.customer_balance_id
from {{ ref('crm_customer_balances') }} as customer
left join {{ ref('cdr_hourly_wak_balance') }} as balance
    on balance.msisdn = customer.msisdn
    and balance.hour = customer.hour
where balance.msisdn is null
    or customer.hourly_cost_wak <> balance.hourly_cost_wak
    or customer.cumulative_wak_balance <> balance.cumulative_wak_balance
    or customer.event_count <> balance.event_count
    or customer.msisdn <> (
        select accounts.phone_number
        from {{ ref('stg_crm_accounts') }} as accounts
        where accounts.account_id = customer.account_id
        order by accounts.modified_ts desc, accounts.raw_id desc
        limit 1
    )
