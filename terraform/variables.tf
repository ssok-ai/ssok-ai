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
