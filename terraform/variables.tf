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

# 대상 계정으로 마이그레이션된 앱 AMI
variable "ec2_ami_id" {
  type    = string
  default = "ami-072b4e7f71c1043ab"
}

variable "ec2_instance_type" {
  type    = string
  default = "t3a.xlarge" # 소스와 동일 사양
}

variable "db_master_password" {
  type      = string
  sensitive = true
}
