#!/usr/bin/env just --justfile
#
# mod tf 'terraform/justfile'


aws_profile := "ssokai"
env_secret := "ssok-ai/app-env"

default:
    @just --list

# Print the app .env stored in AWS Secrets Manager
env-print:
    @aws secretsmanager get-secret-value --secret-id {{env_secret}} --profile {{aws_profile}} --query SecretString --output text
