# ssok-ai Terraform

ssok-ai 타깃 AWS 계정(`348962335324`, `ap-northeast-2`)의 인프라를 코드로 관리합니다.

## State 저장 위치 (중요)

**State는 로컬이 아니라 AWS S3 원격 백엔드에 저장됩니다.**

- 버킷: `ssok-ai-tfstate-348962335324` (버전 관리 + 서버측 암호화 + 퍼블릭 접근 차단)
- 키: `ssok-ai/terraform.tfstate`
- 리전: `ap-northeast-2`
- 락: OpenTofu 네이티브 S3 락 (`use_lockfile = true`) — 별도 DynamoDB 불필요
- 설정 위치: `versions.tf`의 `backend "s3"` 블록, 버킷 리소스는 `backend.tf`

State 파일에는 민감정보가 포함되므로 로컬에 내려받아 방치하지 마세요. `*.tfstate*`는 `.gitignore` 처리되어 있습니다.

## 도구

- **OpenTofu 1.12** (Terraform CLI 아님) — `mise`로 관리 (`mise.toml`)
- AWS CLI 프로필 `ssokai` 사용 (`variables.tf`의 `aws_profile` 기본값)

## 사용법

DB 마스터 비밀번호는 코드/디스크에 두지 않고 Secrets Manager(`ssok-ai/app-env`의 `DB_PASSWORD`)에서 주입합니다. 아래 래퍼 레시피를 사용하세요:

```bash
just tofu plan      # 비밀번호를 Secrets Manager에서 주입 후 tofu plan
just tofu apply     # 동일하게 apply
```

`just` 없이 직접 실행하려면 `TF_VAR_db_master_password`를 환경변수로 주입해야 합니다.

## 구성 파일

| 파일 | 내용 |
|---|---|
| `versions.tf` | OpenTofu/provider 버전, S3 백엔드 설정 |
| `providers.tf` | AWS provider (리전·프로필·기본 태그) |
| `variables.tf` | 입력 변수 |
| `backend.tf` | State 저장용 S3 버킷 |
| `networking.tf` | VPC·서브넷·IGW·라우팅 |
| `security.tf` | 보안 그룹 (web / db) |
| `keypair.tf` | EC2 SSH 키페어 |
| `ec2.tf` | 애플리케이션 EC2 인스턴스 + EIP |
| `rds.tf` | MariaDB RDS + 파라미터/서브넷 그룹 |
| `outputs.tf` | 출력값 |
