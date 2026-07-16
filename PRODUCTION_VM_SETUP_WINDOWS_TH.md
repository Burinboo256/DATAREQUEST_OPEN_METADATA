# คู่มือติดตั้ง SiDataReq สำหรับ Windows Production VM

คู่มือนี้ครอบคลุมการนำ SiDataReq ไปใช้ในสภาพแวดล้อม Windows โดยรักษา production security controls ของระบบเดิม

> SiDataReq ใช้ Linux container images ได้แก่ PostgreSQL Alpine, Nginx Alpine, Python slim และ Node Alpine จึงไม่สามารถสลับ Docker daemon ไปเป็น Windows containers แล้วรัน Compose ชุดเดิมได้

คู่มือ Ubuntu/Linux ฉบับหลักอยู่ที่ [`PRODUCTION_VM_SETUP_TH.md`](PRODUCTION_VM_SETUP_TH.md)

## 1. เลือก topology ก่อนติดตั้ง

| Windows environment | สถานะสำหรับระบบนี้ | แนวทาง |
| --- | --- | --- |
| Windows Server 2022/2025 | แนะนำสำหรับ production เมื่อองค์กรกำหนด Windows host | เปิด Hyper-V แล้วรัน Ubuntu Server guest ซึ่งติดตั้ง Docker Engine และ SiDataReq |
| Windows 11 Pro/Enterprise VM | ใช้ได้เมื่อองค์กรอนุมัติเป็นกรณีพิเศษ | Docker Desktop + WSL2 + Linux containers; ต้องตรวจ license, support, nested virtualization, user-session dependency และ cold-reboot recovery |
| Windows Server + Docker Desktop | ไม่รองรับ | Docker ระบุว่า Docker Desktop ไม่รองรับ Windows Server |
| Windows Server + Windows containers | ใช้ Compose เดิมไม่ได้ | Images และ shell commands ของระบบเป็น Linux; ต้อง redesign/build/test ใหม่ทั้งหมด |
| Windows Server + WSL2 + Docker Engine แบบติดตั้งเอง | ไม่แนะนำเป็น production path ของคู่มือนี้ | Microsoft รองรับ WSL บน Server แต่ Docker Desktop ไม่รองรับ Server และ LCOW บน Windows Server ถูกยกเลิกแล้ว |

อ้างอิงข้อจำกัดจาก [Docker Desktop for Windows](https://docs.docker.com/desktop/setup/install/windows-install/), [Docker Desktop Windows FAQ](https://docs.docker.com/desktop/troubleshoot-and-support/faqs/windowsfaqs/), [Microsoft Linux containers on Windows](https://learn.microsoft.com/en-us/virtualization/windowscontainers/deploy-containers/set-up-linux-containers) และ [Microsoft container support policy](https://learn.microsoft.com/en-us/troubleshoot/windows-server/containers/support-for-windows-containers-docker-on-premises-scenarios)

## 2. Topology A — Windows Server + Hyper-V + Ubuntu guest

นี่คือเส้นทาง production ที่แนะนำเมื่อ infrastructure ต้องใช้ Windows Server เป็น host

```mermaid
flowchart LR
    U[ผู้ใช้] -->|HTTPS 443| LB[TLS load balancer / reverse proxy]
    LB -->|Private network| L[Ubuntu Server guest]
    subgraph W[Windows Server Hyper-V host]
        L
    end
    L --> D[Docker Compose: Nginx, frontend, backend, PostgreSQL]
    D --> X[OIDC / OpenMetadata / scanner / SMTP]
```

### 2.1 ข้อกำหนด

- Windows Server 2022 หรือ 2025 ที่ patch แล้ว
- CPU virtualization extensions และ SLAT
- ถ้า Windows Server เองเป็น VM ต้องให้เจ้าของ hypervisor เปิด nested virtualization
- resource สำหรับ Ubuntu guest เริ่มต้น 4 vCPU, RAM 8 GB และ SSD 80 GB แล้วปรับตาม workload
- external virtual switch หรือ VLAN ที่ให้ Ubuntu guest มี static IP/DNS ของตนเอง
- backup ของ guest configuration แยกจาก application/database backup

การติดตั้ง Hyper-V อย่างเป็นทางการดู [Install Hyper-V](https://learn.microsoft.com/en-us/windows-server/virtualization/hyper-v/get-started/Install-Hyper-V) หากเป็น nested VM ดู [Nested virtualization troubleshooting](https://learn.microsoft.com/en-us/troubleshoot/windows-server/high-availability/hyper-v-nested-virtualization)

### 2.2 ติดตั้ง Hyper-V

เปิด Windows PowerShell แบบ Run as Administrator:

```powershell
Install-WindowsFeature -Name Hyper-V -IncludeManagementTools -Restart
```

หลัง reboot:

```powershell
Get-WindowsFeature Hyper-V
Get-VMHost
```

ถ้า Windows Server เป็น guest บน Hyper-V อีกชั้น เจ้าของ outer host ต้องปิด VM แล้วเปิด virtualization extensions:

```powershell
Set-VMProcessor -VMName "<Windows-Server-VM-Name>" -ExposeVirtualizationExtensions $true
```

คำสั่งนี้รันบน outer Hyper-V host ไม่ใช่ภายใน Windows Server guest

### 2.3 สร้าง network สำหรับ Ubuntu guest

ตรวจชื่อ NIC:

```powershell
Get-NetAdapter
```

สร้าง external switch ใน maintenance window เพราะการผูก virtual switch อาจทำให้ network สะดุด:

```powershell
New-VMSwitch -Name "Production-External" -NetAdapterName "<Physical-NIC-Name>"
```

ถ้าองค์กรใช้ VLAN ให้ Network Team กำหนด switch/VLAN ตามมาตรฐานขององค์กร ดู [Create a Hyper-V virtual switch](https://learn.microsoft.com/en-us/windows-server/virtualization/hyper-v/get-started/create-a-virtual-switch-for-hyper-v-virtual-machines)

### 2.4 สร้าง Ubuntu guest

ใช้ Hyper-V Manager สร้าง Generation 2 VM:

1. เลือก external switch ที่เตรียมไว้
2. กำหนดอย่างน้อย 4 vCPU, RAM 8 GB และ virtual disk 80 GB
3. เปิด Secure Boot โดยเลือก template ที่รองรับ Microsoft UEFI Certificate Authority สำหรับ Ubuntu
4. ติดตั้ง Ubuntu Server 24.04 LTS
5. กำหนด static IP, DNS, NTP, patching และ SSH key ตามมาตรฐานองค์กร
6. ห้าม expose Hyper-V management interface ให้ user network

จากนั้นทำทุกขั้นตอนใน [`PRODUCTION_VM_SETUP_TH.md`](PRODUCTION_VM_SETUP_TH.md) ภายใน Ubuntu guest ตั้งแต่การติดตั้ง Docker จนถึง production acceptance

### 2.5 TLS และ firewall

ทางเลือกที่แนะนำ:

- TLS terminate ที่ corporate load balancer แล้วส่งต่อไปยัง Ubuntu guest private IP
- หรือ TLS terminate ที่ Nginx บน Ubuntu guest ตามคู่มือ Linux

Windows host ไม่ต้องเปิด port ของ PostgreSQL, backend หรือ frontend หากใช้ external switch ผู้ใช้ควรเข้าถึง Ubuntu guest เฉพาะ port ที่ Network Team อนุมัติ

### 2.6 Backup ที่ต้องมีสองระดับ

1. Application backup: PostgreSQL dump และ attachment volume จาก recovery point เดียวกัน
2. VM/platform backup: Ubuntu guest configuration และ virtual disk ตามนโยบาย Hyper-V

ห้ามถือ VM snapshot เป็น database backup เพียงอย่างเดียว ต้องทดสอบ application-level restore แยกต่างหาก

## 3. Topology B — Windows 11 + Docker Desktop

ใช้ topology นี้เฉพาะเมื่อ Security/Platform อนุมัติเป็นลายลักษณ์อักษร เหมาะกับ production-like, UAT หรือ single-node deployment ที่องค์กรรับข้อจำกัดได้

Docker ระบุว่า Docker Desktop รองรับ Windows 10/11 ที่ยังอยู่ใน servicing timeline ไม่รองรับ Windows Server และการใช้งานเชิงพาณิชย์ในองค์กรขนาดใหญ่ต้องตรวจ subscription terms ดู [Windows installation requirements](https://docs.docker.com/desktop/setup/install/windows-install/)

ถ้า Windows 11 เองเป็น VM ต้องเปิด nested virtualization และตรวจ support matrix ของ hypervisor/Docker subscription ก่อน

### 3.1 Prerequisites

- Windows 11 Pro หรือ Enterprise ที่ patch แล้ว
- RAM อย่างน้อย 8 GB; สำหรับ stack นี้แนะนำ 16 GB ขึ้นไปบน host
- WSL 2 version 2.1.5 หรือใหม่กว่า
- hardware/nested virtualization เปิดใช้งาน
- Docker Desktop ใช้ Linux containers
- static IP, DNS, TLS edge และ outbound route ไป external integrations
- บัญชี service/operator ที่องค์กรควบคุม

### 3.2 ติดตั้งและตรวจ WSL2

เปิด PowerShell แบบ Run as Administrator:

```powershell
wsl.exe --install
```

reboot แล้วตรวจ:

```powershell
wsl.exe --update
wsl.exe --version
wsl.exe --status
wsl.exe --list --verbose
```

Microsoft อธิบายขั้นตอนและ distribution management ที่ [Install WSL](https://learn.microsoft.com/en-us/windows/wsl/install)

### 3.3 ติดตั้ง Docker Desktop

ดาวน์โหลด installer จาก [Docker Desktop for Windows](https://docs.docker.com/desktop/setup/install/windows-install/) และตรวจ checksum/release policy ตามกระบวนการองค์กร

ในการตั้งค่า Docker Desktop:

1. ใช้ WSL 2 backend
2. ใช้ Linux containers
3. กำหนด CPU/RAM/disk limit ให้เพียงพอ
4. กำหนด disk image ไว้บน volume ที่มี capacity monitoring และ backup policy
5. ปิด Kubernetes หากไม่ได้ใช้งาน
6. กำหนด update policy และ maintenance window

ตรวจหลังติดตั้ง:

```powershell
docker version
docker compose version
docker info --format '{{.OSType}}'
```

ค่าบรรทัดสุดท้ายต้องเป็น:

```text
linux
```

หากเป็น `windows` ให้สลับกลับ Linux containers ก่อนทำขั้นตอนต่อไป

### 3.4 ตรวจ unattended operation

ก่อนอนุมัติ production ต้องทดสอบครบ:

- Windows restart โดยไม่มีผู้ดูแลเปิด interactive session
- Docker engine และ Compose stack กลับมาทำงานตาม RTO
- Windows Update/Docker Desktop update ไม่ทำให้ stack หยุดโดยไม่มี alert
- monitoring ตรวจพบกรณี Docker Desktop ไม่เริ่ม
- operator สามารถกู้ระบบผ่าน approved service account

ถ้าไม่ผ่านข้อใดข้อหนึ่ง ให้ใช้ Topology A หรือ Linux VM โดยตรง

## 4. ติดตั้ง source code บน Windows 11

เปิด PowerShell ด้วย approved deployment account:

```powershell
New-Item -ItemType Directory -Force C:\SiDataReq | Out-Null
git clone https://github.com/Burinboo256/DATAREQUEST_OPEN_METADATA.git C:\SiDataReq\app
Set-Location C:\SiDataReq\app
git fetch --tags
git checkout <approved-tag-or-commit>
git rev-parse HEAD
```

บันทึก commit SHA หรือ image digest ใน change record

## 5. TLS และ network บน Windows 11

Production runtime บังคับ HTTPS และ secure cookie จึงห้ามให้ผู้ใช้เข้า `http://<windows-ip>:8080` โดยตรง

### แบบที่แนะนำ: Corporate TLS load balancer

1. DNS `sidatareq.example.org` ชี้ไปที่ load balancer
2. Load balancer terminate TLS และส่งต่อไป Windows VM port 8080
3. ส่ง headers `Host`, `X-Real-IP`, `X-Forwarded-For` และ `X-Forwarded-Proto: https`
4. Windows Firewall อนุญาต port 8080 เฉพาะ IP ของ load balancer

```powershell
New-NetFirewallRule `
  -DisplayName "SiDataReq from approved load balancer" `
  -Direction Inbound `
  -Action Allow `
  -Protocol TCP `
  -LocalPort 8080 `
  -RemoteAddress <LOAD_BALANCER_IP> `
  -Profile Domain
```

ตรวจ rule:

```powershell
Get-NetFirewallRule -DisplayName "SiDataReq from approved load balancer" |
  Get-NetFirewallPortFilter
```

syntax ของ Windows Firewall cmdlet ดู [New-NetFirewallRule](https://learn.microsoft.com/en-us/powershell/module/netsecurity/new-netfirewallrule)

### TLS reverse proxy อยู่บน Windows VM เดียวกัน

ถ้าองค์กรมี approved Windows TLS proxy ให้เปลี่ยน service `nginx` ใน `docker-compose.production.yml` เป็น:

```yaml
ports:
  - "127.0.0.1:8080:80"
```

TLS proxy ต้องเปิด port 443, ส่ง headers เดิม และ proxy ไป `http://127.0.0.1:8080` ห้ามใช้ unapproved desktop proxy เป็น production edge

## 6. Production environment บน Windows

```powershell
Set-Location C:\SiDataReq\app
Copy-Item .env.production.example .env.production
```

จำกัด ACL ให้ deployment account และ Administrators เท่านั้น:

```powershell
$Identity = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
icacls .env.production /inheritance:r
icacls .env.production /grant:r "${Identity}:(R,W)" "BUILTIN\Administrators:(F)"
icacls .env.production
```

`.env.production` ถูก `.gitignore` แล้ว แต่ secret manager ขององค์กรยังเป็นตัวเลือกที่ควรใช้

สร้าง secret แบบ cryptographically secure ซึ่งใช้ได้กับ Windows PowerShell 5.1:

```powershell
function New-HexSecret([int]$Bytes = 32) {
  $Buffer = New-Object byte[] $Bytes
  $Rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
  try {
    $Rng.GetBytes($Buffer)
  } finally {
    $Rng.Dispose()
  }
  -join ($Buffer | ForEach-Object { $_.ToString('x2') })
}

New-HexSecret 24  # PostgreSQL URL-safe password
New-HexSecret 32  # APP_SECRET_KEY
New-HexSecret 32  # METRICS_TOKEN; ต้องเป็นคนละค่ากับ APP_SECRET_KEY
```

แก้ `.env.production` โดยใช้ค่าตาม environment จริง ตัวอย่างส่วนหลัก:

```dotenv
POSTGRES_DB=sidatareq
POSTGRES_USER=sidatareq_app
POSTGRES_PASSWORD=<unique-url-safe-password>
DATABASE_URL=postgresql+psycopg://sidatareq_app:<same-password>@postgres:5432/sidatareq

APP_SECRET_KEY=<unique-secret-at-least-32-characters>
METRICS_TOKEN=<different-secret-at-least-32-characters>
CORS_ORIGINS=https://sidatareq.example.org
ALLOWED_HOSTS=sidatareq.example.org
APP_FRONTEND_URL=https://sidatareq.example.org

OPENMETADATA_BASE_URL=https://openmetadata.example.org
OPENMETADATA_API_TOKEN=<read-only-backend-token>
MALWARE_SCANNER_URL=https://scanner.example.org/scan
MALWARE_SCANNER_TOKEN=<scanner-token-if-required>
```

ต้องตั้ง OIDC หรือ local authentication อย่างน้อยหนึ่งแบบ ใช้รายละเอียดและ role mapping จากคู่มือ Linux ส่วน “สร้าง production environment”

## 7. Validate ก่อน deploy

`docker compose config` สามารถแสดง secret หลัง interpolation ได้ จึงใช้ `--quiet` และห้าม redirect output ไป log:

```powershell
Set-Location C:\SiDataReq\app

docker compose `
  --env-file .env.production `
  -f docker-compose.production.yml `
  config --quiet

docker compose `
  --env-file .env.production `
  -f docker-compose.production.yml `
  build --pull backend frontend

docker compose `
  --env-file .env.production `
  -f docker-compose.production.yml `
  run --rm --no-deps backend `
  python -c "from app.core.config import get_settings; get_settings().validate_runtime(); print('production configuration: OK')"
```

ห้ามเปลี่ยน `APP_ENV` เป็น development เพื่อข้าม validation

## 8. Migration และเริ่มระบบ

```powershell
docker compose `
  --env-file .env.production `
  -f docker-compose.production.yml `
  up -d postgres

docker compose `
  --env-file .env.production `
  -f docker-compose.production.yml `
  exec -T postgres `
  sh -c 'pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"'

docker compose `
  --env-file .env.production `
  -f docker-compose.production.yml `
  run --rm backend alembic upgrade head

docker compose `
  --env-file .env.production `
  -f docker-compose.production.yml `
  up -d

docker compose `
  --env-file .env.production `
  -f docker-compose.production.yml `
  ps
```

ห้ามรัน `autogov-seed` ใน production

ตรวจ log ล่าสุดโดยไม่ส่ง token หรือข้อมูลผู้ใช้ไป ticket:

```powershell
docker compose `
  --env-file .env.production `
  -f docker-compose.production.yml `
  logs --tail=200 backend nginx
```

## 9. Health และ acceptance

จาก client ที่อยู่หลัง network path จริง:

```powershell
curl.exe --fail --silent --show-error https://sidatareq.example.org/api/health
curl.exe --fail --silent --show-error https://sidatareq.example.org/api/health/database
curl.exe --fail --silent --show-error https://sidatareq.example.org/api/health/openmetadata
curl.exe --fail --silent --show-error https://sidatareq.example.org/api/health/integrations
```

metrics:

```powershell
curl.exe --fail --silent --show-error `
  -H "Authorization: Bearer <metrics-token-from-secret-manager>" `
  https://sidatareq.example.org/api/health/metrics
```

ทดสอบ login/logout, role mapping, session revocation, request/approval, scanner, OpenMetadata degradation, monitoring alert และ desktop/mobile browser acceptance ด้วย synthetic identities/data

## 10. Backup บน Windows

ห้ามใช้ PowerShell 5.1 native binary redirection กับ `pg_dump -Fc` โดยตรง คู่มือนี้ให้ PostgreSQL เขียนไฟล์ใน container แล้วใช้ `docker cp` เพื่อรักษา binary format

```powershell
$Timestamp = (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')
$BackupDir = "D:\SiDataReqBackups\$Timestamp"
New-Item -ItemType Directory -Force $BackupDir | Out-Null

docker compose `
  --env-file .env.production `
  -f docker-compose.production.yml `
  exec -T postgres `
  sh -c 'pg_dump -Fc -U "$POSTGRES_USER" "$POSTGRES_DB" -f /tmp/postgres.dump'

$PostgresContainer = docker compose `
  --env-file .env.production `
  -f docker-compose.production.yml `
  ps -q postgres

docker cp "${PostgresContainer}:/tmp/postgres.dump" "$BackupDir\postgres.dump"

docker run --rm `
  --mount type=volume,src=autogov-production_attachment_data,dst=/data,readonly `
  --mount "type=bind,src=$BackupDir,dst=/backup" `
  alpine:3.22 `
  tar czf /backup/attachments.tgz -C /data .

Get-FileHash "$BackupDir\postgres.dump", "$BackupDir\attachments.tgz" `
  -Algorithm SHA256 |
  Format-Table Path,Hash
```

เก็บ backup บน encrypted off-host storage ไม่ใช่ local disk อย่างเดียว จากนั้น restore เข้า isolated database/volume และวัด RPO/RTO จริง ห้ามใช้ Docker Desktop disk image หรือ VM snapshot เป็น application backup เพียงอย่างเดียว

## 11. Upgrade และ rollback

ก่อน upgrade:

1. ยืนยัน approved commit/image digest, CI, vulnerability scan, SBOM และ signature
2. สำรอง PostgreSQL/attachment และทดสอบว่า backup อ่านได้
3. ตรวจ migration/rollback impact
4. กำหนด maintenance window

```powershell
Set-Location C:\SiDataReq\app
git fetch --tags
git checkout <approved-new-tag-or-commit>

docker compose --env-file .env.production -f docker-compose.production.yml build --pull
docker compose --env-file .env.production -f docker-compose.production.yml run --rm backend alembic upgrade head
docker compose --env-file .env.production -f docker-compose.production.yml up -d
```

application rollback:

```powershell
git checkout <previous-approved-tag-or-commit>
docker compose --env-file .env.production -f docker-compose.production.yml build
docker compose --env-file .env.production -f docker-compose.production.yml up -d
```

ใช้ Alembic downgrade เฉพาะหลัง data-loss review และ change approval

## 12. Troubleshooting

### Docker daemon ไม่ตอบ

```powershell
Get-Service com.docker.service
docker version
wsl.exe --status
wsl.exe --list --verbose
```

ห้าม reset Docker Desktop หรือ unregister WSL distribution ก่อนยืนยัน backup เพราะอาจลบ container data/volumes

### `no matching manifest` หรือ OSType เป็น `windows`

Docker daemon อยู่ใน Windows containers mode ให้เปลี่ยนกลับ Linux containers ระบบนี้ไม่รองรับ Windows containers

### Browser เข้า 8080 ได้โดยตรง

ปิด network path ดังกล่าวทันที ให้ firewall อนุญาตเฉพาะ load balancer หรือ bind `127.0.0.1` เมื่อ TLS proxy อยู่เครื่องเดียวกัน

### Login loop

ตรวจ public URL เป็น HTTPS, callback ตรงกับ IdP, load balancer ส่ง `Host` และ `X-Forwarded-Proto: https`, Windows time sync ถูกต้อง และ user ไม่สลับระหว่าง IP กับ hostname

### Disk เต็ม

ตรวจทั้ง Windows volume, Docker Desktop disk image, PostgreSQL volume, attachment volume และ container logs จากนั้นแก้ capacity/retention ตาม runbook ห้ามลบ Docker volumes เพื่อคืนพื้นที่โดยไม่มี backup

## 13. Windows production acceptance checklist

- [ ] เลือก Topology A หรือได้รับ approval สำหรับ Topology B
- [ ] ยืนยันว่า Docker daemon ใช้ Linux containers
- [ ] DNS/TLS และ certificate chain ผ่านจาก client network
- [ ] ผู้ใช้เข้า 8080 โดยตรงไม่ได้
- [ ] เปิด firewall เฉพาะ source/port ที่อนุมัติ
- [ ] `.env.production` ACL จำกัดและไฟล์ไม่ถูก Git track
- [ ] Production runtime validation ผ่าน
- [ ] Cold reboot กลับมาให้บริการภายใน RTO โดยไม่พึ่ง interactive intervention
- [ ] OIDC/local authentication, role mapping, logout และ revocation ผ่าน
- [ ] OpenMetadata/scanner/SMTP/metrics/alerts ผ่าน
- [ ] PostgreSQL และ attachment restore ผ่าน RPO/RTO
- [ ] Upgrade/rollback drill ผ่าน
- [ ] CI, SBOM, signature และ scan evidence ถูกเก็บ
- [ ] Security, Data Governance, Windows/Platform Operations และ Application Owner ลงนาม

## เอกสารอ้างอิง

- [Docker Desktop installation on Windows](https://docs.docker.com/desktop/setup/install/windows-install/)
- [Docker Desktop Windows FAQ](https://docs.docker.com/desktop/troubleshoot-and-support/faqs/windowsfaqs/)
- [Docker Desktop WSL2 best practices](https://docs.docker.com/desktop/features/wsl/best-practices/)
- [Microsoft: Install WSL](https://learn.microsoft.com/en-us/windows/wsl/install)
- [Microsoft: WSL on Windows Server](https://learn.microsoft.com/en-us/windows/wsl/install-on-server)
- [Microsoft: Linux containers on Windows](https://learn.microsoft.com/en-us/virtualization/windowscontainers/deploy-containers/set-up-linux-containers)
- [Microsoft: Windows container support policy](https://learn.microsoft.com/en-us/troubleshoot/windows-server/containers/support-for-windows-containers-docker-on-premises-scenarios)
- [Microsoft: Install Hyper-V](https://learn.microsoft.com/en-us/windows-server/virtualization/hyper-v/get-started/Install-Hyper-V)
- [Microsoft: Hyper-V nested virtualization](https://learn.microsoft.com/en-us/troubleshoot/windows-server/high-availability/hyper-v-nested-virtualization)
- [Microsoft: Windows Firewall cmdlet](https://learn.microsoft.com/en-us/powershell/module/netsecurity/new-netfirewallrule)
