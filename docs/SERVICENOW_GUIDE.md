# ServiceNow Integration Guide — ResolveDesk AI

## Overview

`integrations/servicenow.py` integrates ResolveDesk AI with the ServiceNow Table REST API (`/api/now/table/incident` and `/api/now/table/sys_user_group`).

## Modes of Operation

### 1. Mock Integration Mode (Default)
- Enabled automatically when `SERVICENOW_MODE=mock` or when `SERVICENOW_INSTANCE_URL`, `SERVICENOW_USERNAME`, or `SERVICENOW_PASSWORD` are unset.
- Generates realistic mock `sys_id` and `INCxxxxxx` incident numbers and persists all request/response payloads in `servicenow_sync_logs` with `mode = "mock"`.
- **Important**: No claim is made that live ServiceNow connectivity has been tested without access to a real ServiceNow Developer/Enterprise instance.

### 2. Live Integration Mode
Configure `.env`:
```env
SERVICENOW_MODE=live
SERVICENOW_INSTANCE_URL=https://dev12345.service-now.com
SERVICENOW_USERNAME=api_integration_user
SERVICENOW_PASSWORD=your-secret-password
```

## Capabilities Implemented
- **Create Incident**: `POST /api/now/table/incident` (`POST /api/v1/servicenow/sync`)
- **Retrieve Incidents**: `GET /api/now/table/incident` (`GET /api/v1/servicenow/incidents`)
- **Update Incident Status**: `PATCH /api/now/table/incident/{sys_id}`
- **Retrieve Assignment Groups**: `GET /api/now/table/sys_user_group` (`GET /api/v1/servicenow/assignment-groups`)
- **Category Mapping**: Maps all 10 ResolveDesk AI categories to ServiceNow `category` and `subcategory` values.
- **Rate Limit & Error Handling**: Retries transient failures and HTTP `429` (`Retry-After`) with exponential backoff, recording outcomes in `servicenow_sync_logs`.
