select
    session_id,
    event_count
from {{ ref('cdr_tower_sessions') }}
where event_count < 3
