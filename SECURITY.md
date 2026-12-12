# Security

This project is a synthetic-data demonstration. Do not provide real customer data, private company code, API tokens, personal information or confidential policy documents.

Never commit `.env` files or screenshots containing credentials. Revoke and rotate any credential accidentally published. GitHub Actions runs only mock-provider tests without cloud secrets.

External model providers are disabled by default. Do not deploy this demonstration as a customer-facing support service without authentication, authorization, abuse controls, rate limits, auditing and actual business approval rules.
