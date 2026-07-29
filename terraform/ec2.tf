resource "aws_instance" "app" {
  ami           = var.ec2_ami_id
  instance_type = var.ec2_instance_type

  subnet_id              = aws_subnet.public["2a"].id
  vpc_security_group_ids = [aws_security_group.web.id]
  key_name               = aws_key_pair.ssok_ai.key_name

  root_block_device {
    volume_type = "gp3"
    volume_size = 64
    encrypted   = true
  }

  tags = {
    Name = "ssok-ai-app"
  }
}

resource "aws_eip" "app" {
  domain = "vpc"

  tags = {
    Name = "ssok-ai-app"
  }
}

resource "aws_eip_association" "app" {
  instance_id   = aws_instance.app.id
  allocation_id = aws_eip.app.id
}
