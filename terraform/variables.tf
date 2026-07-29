variable "aws_region" {
  type    = string
  default = "ap-northeast-2"
}

variable "aws_profile" {
  type    = string
  default = "ssokai"
}

variable "db_instance_class" {
  type    = string
  default = "db.t4g.small"
}

# 마이그레이션된 AMI를 대상 계정으로 복사한 뒤 plan 시점에 값 전달 (기본값 없음)
variable "ec2_ami_id" {
  type = string
}

variable "ec2_instance_type" {
  type    = string
  default = "t3a.xlarge" # 소스와 동일 사양
}

variable "db_master_password" {
  type      = string
  sensitive = true
}
