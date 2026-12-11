select
    id as data_usage_id,
    msisdn,
    tower_id,
    up_bytes,
    down_bytes,
    data_type,
    ip_address,
    website_url,
    event_datetime
from {{ source('cdr', 'data_usage_raw') }}
