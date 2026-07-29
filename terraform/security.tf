resource "aws_security_group" "web" {
  name        = "ssok-ai-web-sg"
  description = "nginx (80/443) public, ssh restricted"
  vpc_id      = aws_vpc.main.id

  ingress {
    description = "http"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    description = "https"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    description = "yk@min.codes"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["222.111.162.239/32"]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "ssok-ai-web-sg"
  }
}

resource "aws_security_group" "db" {
  name        = "ssok-ai-db-sg"
  description = "mariadb, web sg only"
  vpc_id      = aws_vpc.main.id

  ingress {
    description     = "mariadb from web"
    from_port       = 3306
    to_port         = 3306
    protocol        = "tcp"
    security_groups = [aws_security_group.web.id]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "ssok-ai-db-sg"
  }
}
