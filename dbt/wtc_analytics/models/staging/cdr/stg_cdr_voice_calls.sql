select
    id as voice_call_id,
    msisdn,
    tower_id,
    call_type,
    dest_nr,
    call_duration_sec,
    start_time
from {{ source('cdr', 'voice_calls_raw') }}
