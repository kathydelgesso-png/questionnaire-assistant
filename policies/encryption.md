# Encryption

## Purpose
ExampleCo protects customer data with encryption while the data moves over networks and while the data is stored.

## Data in transit
Customer data is encrypted in transit with TLS 1.2 or later. Traffic between production services is encrypted in transit. Customer data is not sent with a plaintext protocol.

## Data at rest
Customer data in production databases is encrypted at rest. Customer data in object storage is encrypted at rest. Employee laptops use full-disk encryption. Removable media is not used for customer data.

## Key management
Encryption keys are stored in a managed key service, separate from the data they protect. Access to encryption keys is limited to the services that use them. Encryption keys are rotated on a schedule and after a key may have been exposed. Encryption keys are not placed in source code.
