select
    id as tick_id,
    timestamp as tick_timestamp,
    pair_name,
    bid_price,
    ask_price,
    spread
from {{ source('forex', 'forex_ticks_raw') }}
