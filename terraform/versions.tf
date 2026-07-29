terraform {
  required_version = "~> 1.12"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  # 로컬 → S3 원격 백엔드. OpenTofu 네이티브 락(use_lockfile) 사용, DynamoDB 불필요.
  backend "s3" {
    bucket       = "ssok-ai-tfstate-348962335324"
    key          = "ssok-ai/terraform.tfstate"
    region       = "ap-northeast-2"
    profile      = "ssokai"
    encrypt      = true
    use_lockfile = true
  }
}
