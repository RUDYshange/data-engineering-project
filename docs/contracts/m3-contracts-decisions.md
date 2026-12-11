# Decisions for Contracts
## Decision 2

Status definitions

- Confirmed by curriculum: Directly demonstrated or specified in the official curriculum.

- Confirmed by starter project: Supported by the supplied repository, database configuration, generator code or actual sample data.

- Proposed — team approval needed: A recommended implementation choice that has not yet been approved by all members.

- Pending confirmation: Additional information from another member or the team is required before the decision can be finalised.

## Decision 2 — API Timestamp Format

The curriculum provides the following example API request:

GET /data_usage?msisdn=2712345678&start_time=20240101010203&end_time=20240101010203

This explicitly demonstrates a 14-digit timestamp format:
YYYYMMDDHHMMSS (20240101010203)

**Usage-item timestamp**

The curriculum's example includes an additional timestamp inside each usage item: 

"start_time": "2024-01-01 00:00:00"

This timestamp has a different purpose from the outer request timestamps.

- Outer start_time: Beginning of the requested time range.

- Outer end_time: End of the requested time range.

- Inner usage[].start_time: Beginning of an individual usage-summary interval.

# Decision 9 — Where D6 Gets CDR Records

**Consume CDR messages from Redpanda**

M1 downloads and reads the SFTP files, converts individual records into messages and publishes them to Redpanda.

The M3 persistence service then consumes those messages and saves the original records in PostgreSQL.

SFTP server

    |
    v
M1 - Download and parse CSV files

    |
    v
Redpanda topics

    |
    v
M3 persistence service

    |
    v
PostgreSQL

**Reasons for getting from Redpanda**

- M1 is already responsible for downloading and parsing the SFTP files.

- M3 avoids implementing a second independent CSV downloader and parser.

- The persistence service can consume the same original records that are published for downstream processing.

- The team can establish one consistent event structure that multiple services use.

# Decision 10 — Raw PostgreSQL Tables and Deduplication Keys

**Existing database structure**

The supplied PostgreSQL initialisation script creates the following database:

wtc_analytics

It also creates four schemas:

- cdr_data

- crm_data

- forex_data

- prepared_layers

The Day 2 plan requires raw tables under:

- cdr_data

- crm_data

- forex_data

**CDR mobile data source columns**

Based on the cdr_data.csv

| CSV column | Example | Proposed PostgreSQL type | Reason |
|---|---|---|---|
| `msisdn` | `0900832094334` | TEXT | A phone number is an identifier. Text preserves leading zeroes. |
| `tower_id` | `1629` | INTEGER | The supplied generator produces integer tower identifiers. |
| `up_bytes` | `145907` | BIGINT | Stores uploaded byte quantities as whole numbers. |
| `down_bytes` | `648496` | BIGINT | Stores downloaded byte quantities as whole numbers. |
| `data_type` | `audio` | TEXT | Stores the type of data usage. |
| `ip_address` | `141.194.189.23` | INET | PostgreSQL type for Internet Protocol addresses. |
| `website_url` | `http://www.mendoza.com/` | TEXT | Stores website addresses. |
| `event_datetime` | `2024-01-04 14:35:46.333473` | TIMESTAMP(6), provisional | Preserves six fractional-second digits. |

**CDR voice source columns**

Based on cdr_voice.csv

| CSV column | Example | Proposed PostgreSQL type | Reason |
|---|---|---|---|
| `msisdn` | `1819145006871` | TEXT | Preserves the customer's phone number. |
| `tower_id` | `526` | INTEGER | The supplied generator produces integer identifiers. |
| `call_type` | `voice` | TEXT | Stores the type of call. |
| `dest_nr` | `0176741985045` | TEXT | Preserves leading zeroes in destination numbers. |
| `call_duration_sec` | `1106` | INTEGER | Stores call duration in whole seconds. |
| `start_time` | `2024-01-04 05:51:10.268317` | TIMESTAMP(6), provisional | Preserves six fractional-second digits. |

**Data type note:** CSV files do not formally specify database data types. These types are proposed based on the supplied sample values and generator code.

**Timezone note:** The supplied PostgreSQL configuration uses UTC. However, the source CSV timestamps do not contain an explicit timezone offset.

M1 must confirm which timezone the generated timestamps represent before the final timestamp column type and conversion rules are agreed.

**Selected deduplication approach**

The Day 2 plan identifies the following candidate combination for mobile data: **msisdn + event_datetime + tower_id + website_url**

**Known limitation of the composite-key approach**

Important: This approach is not guaranteed to identify every individual real-world event uniquely.

Two legitimate events could have identical values across the selected columns.

For example, the same customer could interact with the same website through the same tower at the same recorded time.

If all selected key values are identical, PostgreSQL would treat the records as duplicates when the corresponding unique constraint is applied.

This creates a risk that a legitimate event could be rejected as a duplicate.

# Decision 13 — API Status Rules

**Selected status-code approach**

| Status code | Name | Usage |
|---|---|---|
| 200 | OK | Request is valid and processed successfully, and matching usage information is returned. |
| 400 | Bad Request | Required parameters are missing, values are incorrectly formatted, or the starting time is later than the ending time. |
| 401 | Unauthorized | Basic Authentication credentials are missing or invalid. |
| 404 | Not Found | The requested API endpoint does not exist, or a valid request produces no matching usage records. |
| 405 | Method Not Allowed | Client uses an unsupported request method, such as POST when the endpoint only supports GET. |
| 500 | Internal Server Error | An unexpected error occurs inside the API. |
| 503 | Service Unavailable | A required dependency, such as ScyllaDB, is unavailable. |

**Important distinction:**

- 200 OK means the request was successfully processed and matching usage information is returned in the usage list.

- 404 Not Found means the request was valid, but there were no matching usage records.

## FastAPI validation consideration

FastAPI is the proposed Python framework for the Usage API.

FastAPI normally returns 422 Unprocessable Content for many automatic request-validation failures.

If the group agrees to use 400 Bad Request for invalid or missing parameters, the implementation will need to customise FastAPI's default validation-error behaviour.

Additional status codes such as 403 Forbidden and 429 Too Many Requests could be considered later if the project introduces permission levels or request-rate limits.

They are not included in the initial selected contract because those features are not currently part of the described API requirements.

Current decision: Propose 200, 400, 401, 404, 405, 500 and 503 as the API status codes. A valid request that returns no matching usage records will receive 404. The implementation will return 200 when matching usage information exists.

## Draft API Response Model

**Response field descriptions**

| Field | Meaning |
|---|---|
| `msisdn` | Customer's mobile phone number. |
| Outer `start_time` | Beginning of the requested time range. |
| Outer `end_time` | End of the requested time range. |
| `usage` | List of customer usage-summary records. |
| `category` | Broad usage category, such as `data` or `call`. |
| `usage_type` | Specific usage type, such as `video`, `audio` or `voice`. |
| `total` | Calculated amount of usage. |
| `measure` | Unit used for the total, such as `bytes` or `seconds`. |
| Inner `start_time` | Starting timestamp of the individual usage-summary interval. |

**Agreed response timestamp representation**

- Outer start_time: Echo the 14-digit request value.

- Outer end_time: Echo the 14-digit request value.

- Inner usage[].start_time: Use the timestamp representation demonstrated in the curriculum example, subject to the agreed summary interval and timezone handling.

