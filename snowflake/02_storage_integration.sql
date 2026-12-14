USE ROLE ACCOUNTADMIN;
USE WAREHOUSE DELIVERY_WH;

-- 1. Create the integration (IF NOT EXISTS keeps the External ID stable)
CREATE STORAGE INTEGRATION IF NOT EXISTS DELIVERY_S3_INTEGRATION
    TYPE = EXTERNAL_STAGE
    STORAGE_PROVIDER = 'S3'
    ENABLED = TRUE
    STORAGE_AWS_ROLE_ARN = 'arn:aws:iam::394753861425:role/delivery-snowflake-role'
    STORAGE_ALLOWED_LOCATIONS = (
        's3://delivery-analytics-raw-haat-de-01/raw/'
    );

-- 2. Describe the integration
DESC INTEGRATION DELIVERY_S3_INTEGRATION;


-- 4. Grant usage to the ingestion role
GRANT USAGE ON INTEGRATION DELIVERY_S3_INTEGRATION
    TO ROLE INGESTION_ROLE;



