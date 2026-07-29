resource "aws_vpc" "main" {
  cidr_block           = "10.0.0.0/16"
  enable_dns_support   = true
  enable_dns_hostnames = true

  tags = {
    Name = "ssok-ai-vpc"
  }
}

resource "aws_internet_gateway" "main" {
  vpc_id = aws_vpc.main.id

  tags = {
    Name = "ssok-ai-igw"
  }
}

resource "aws_subnet" "public" {
  for_each = {
    "2a" = { cidr = "10.0.0.0/24", az = "ap-northeast-2a" }
    "2c" = { cidr = "10.0.1.0/24", az = "ap-northeast-2c" }
  }

  vpc_id                  = aws_vpc.main.id
  cidr_block              = each.value.cidr
  availability_zone       = each.value.az
  map_public_ip_on_launch = true

  tags = {
    Name = "ssok-ai-public-${each.key}"
  }
}

# RDS 서브넷 그룹은 최소 2개 AZ가 필요해 프라이빗 서브넷도 2개로 구성
resource "aws_subnet" "private" {
  for_each = {
    "2a" = { cidr = "10.0.10.0/24", az = "ap-northeast-2a" }
    "2c" = { cidr = "10.0.11.0/24", az = "ap-northeast-2c" }
  }

  vpc_id            = aws_vpc.main.id
  cidr_block        = each.value.cidr
  availability_zone = each.value.az

  tags = {
    Name = "ssok-ai-private-${each.key}"
  }
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.main.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.main.id
  }

  tags = {
    Name = "ssok-ai-public-rt"
  }
}

resource "aws_route_table_association" "public" {
  for_each       = aws_subnet.public
  subnet_id      = each.value.id
  route_table_id = aws_route_table.public.id
}

# NAT 게이트웨이 없이 로컬 라우트만 존재 (비용 절감, 프라이빗 서브넷은 RDS 전용)
resource "aws_route_table" "private" {
  vpc_id = aws_vpc.main.id

  tags = {
    Name = "ssok-ai-private-rt"
  }
}

resource "aws_route_table_association" "private" {
  for_each       = aws_subnet.private
  subnet_id      = each.value.id
  route_table_id = aws_route_table.private.id
}
