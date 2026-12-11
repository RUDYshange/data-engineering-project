{% docs crm_customer_balances %}

CRM Data 1. One row represents one CRM account in one hour in which the
account's phone number had CDR usage. It flattens the account's user details,
latest address and devices next to that hour's cost and the running balance.

Costs come from `cdr_hourly_wak_balance`: data at 49 ZAR per GiB billed per
byte, voice at 1 ZAR per minute billed per second, converted to WAK with the
hour's average `MRVZAR` and `WAKMRV` mid-prices. `cumulative_wak_balance`
accumulates `hourly_cost_wak` over all earlier hours for the phone number.

CRM tables keep every change-data-capture version of a record, so the model
uses the latest version of each account, address and device (highest
`modified_ts`, then `raw_id`). Accounts link to usage through
`phone_number = msisdn`.

An account can own several devices. `devices` lists all of them, and the
`primary_device_*` columns describe the most recently modified one.

Several accounts can share a phone number. Usage is recorded per phone number,
so each of those accounts shows the same hourly cost and balance; the costs
cannot be split between them.

{% enddocs %}
