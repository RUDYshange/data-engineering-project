select
    raw_id,
    account_id,
    owner_name,
    email,
    phone_number,
    modified_ts
from {{ source('crm', 'accounts_raw') }}
