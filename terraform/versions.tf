terraform {
  required_version = "~> 1.15"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  # 단일 운영자의 단기 마이그레이션 작업이라 원격 백엔드 없이 로컬 state를 사용한다.
  backend "local" {}
}
