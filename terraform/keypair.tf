resource "aws_key_pair" "ssok_ai" {
  key_name   = "ssok-ai"
  public_key = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIEUjSjfQZHNZxxafAA9BYtdoaXt9aY33LmXItqcUZj2c ssok-ai"

  tags = {
    Name = "ssok-ai"
  }
}
