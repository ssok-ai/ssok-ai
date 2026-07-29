resource "aws_db_subnet_group" "main" {
  name       = "ssok-ai-db-subnet-group"
  subnet_ids = [for s in aws_subnet.private : s.id]

  tags = {
    Name = "ssok-ai-db-subnet-group"
  }
}

resource "aws_db_parameter_group" "main" {
  name   = "ssok-ai-db-params"
  family = "mariadb11.4"

  parameter {
    name  = "character_set_server"
    value = "utf8mb4"
  }

  parameter {
    name  = "collation_server"
    value = "utf8mb4_unicode_ci"
  }

  parameter {
    name  = "character_set_client"
    value = "utf8mb4"
  }

  parameter {
    name  = "character_set_connection"
    value = "utf8mb4"
  }

  parameter {
    name  = "character_set_results"
    value = "utf8mb4"
  }

  tags = {
    Name = "ssok-ai-db-params"
  }
}

resource "aws_db_instance" "main" {
  identifier     = "ssok-ai-db"
  engine         = "mariadb"
  engine_version = "11.4"

  instance_class    = var.db_instance_class
  allocated_storage = 20
  storage_type      = "gp3"
  storage_encrypted = true

  db_subnet_group_name   = aws_db_subnet_group.main.name
  parameter_group_name   = aws_db_parameter_group.main.name
  vpc_security_group_ids = [aws_security_group.db.id]
  publicly_accessible    = false
  multi_az               = false

  # MariaDB 사용자명에 하이픈 불가라 언더스코어 사용
  username = "ssok_ai"
  # 비밀번호를 state/git에 남기지 않기 위해 AWS Secrets Manager로 마스터 암호를 관리
  manage_master_user_password = true
  db_name                     = null

  backup_retention_period   = 7
  skip_final_snapshot       = false
  final_snapshot_identifier = "ssok-ai-db-final-snapshot"
  deletion_protection       = true

  tags = {
    Name = "ssok-ai-db"
  }
}
