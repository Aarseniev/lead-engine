#!/bin/bash
# First start only: one database for n8n, one for the leads, each with its own user.
set -e
psql -v ON_ERROR_STOP=1 -U postgres <<SQL
create user n8n with password '$N8N_DB_PASSWORD';
create user leads with password '$LEADS_DB_PASSWORD';
create database n8n owner n8n;
create database leads owner leads;
revoke connect on database n8n from public;
revoke connect on database leads from public;
SQL
