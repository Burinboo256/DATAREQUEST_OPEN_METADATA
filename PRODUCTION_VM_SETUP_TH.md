# คู่มือติดตั้ง SiDataReq บน Production VM

คู่มือนี้ใช้สำหรับติดตั้ง SiDataReq บน VM เครื่องเดียวด้วย Docker Compose และเปิดให้ผู้ใช้ในเครือข่ายเข้าผ่าน HTTPS โดยสมมติว่า VM ใช้ Ubuntu Server 24.04 LTS, มี static IP และมี DNS เช่น `sidatareq.example.org`

สำหรับ Windows Server/Windows 11 ดู [`PRODUCTION_VM_SETUP_WINDOWS_TH.md`](PRODUCTION_VM_SETUP_WINDOWS_TH.md)

> ห้ามใช้ development Compose, mock authentication, mock OpenMetadata, HTTP หรือข้อมูล seed ใน production

## 1. สถาปัตยกรรม

```mermaid
flowchart LR
    U[ผู้ใช้ในเครือข่าย] -->|HTTPS 443| E[TLS reverse proxy / load balancer]
    E -->|HTTP 127.0.0.1:8080<br/>หรือ private VM IP| N[Container Nginx]
    N --> F[React static frontend]
    N --> B[FastAPI backend]
    B --> P[(PostgreSQL volume)]
    B --> A[(Attachment volume)]
    B --> OM[External OpenMetadata HTTPS]
    B --> IDP[External OIDC HTTPS]
    B --> AV[External malware scanner HTTPS]
    B --> SMTP[External SMTP TLS]
```

Production Compose ติดตั้งเฉพาะ frontend, backend, PostgreSQL และ Nginx เท่านั้น OpenMetadata, identity provider, malware scanner และ SMTP ต้องเป็นบริการภายนอกที่ VM เข้าถึงได้

## 2. สิ่งที่ต้องเตรียม

### VM

ขนาดเริ่มต้นที่แนะนำสำหรับระบบขนาดเล็กคือ 4 vCPU, RAM 8 GB และ SSD อย่างน้อย 80 GB แล้วปรับตามจำนวนผู้ใช้, log, attachment และ retention จริง

- Ubuntu Server 24.04 LTS แบบ 64 บิต
- static IP และเวลาเครื่องที่ sync ด้วย NTP
- DNS A/AAAA record สำหรับชื่อ production
- disk หรือ backup destination ที่เข้ารหัสและอยู่นอก VM
- outbound HTTPS ไปยัง image registry, OpenMetadata, OIDC และ scanner
- outbound SMTP ตาม port ขององค์กร

### ข้อมูลจากองค์กร

- TLS certificate จาก corporate CA หรือ public CA
- OpenMetadata HTTPS URL และ read-only API token
- OIDC issuer/client หรือการอนุมัติให้ใช้ local authentication
- HTTPS malware scanner URL/token
- SMTP TLS configuration ถ้าใช้ local authentication
- secret manager, monitoring/alert route, backup RPO/RTO และเจ้าของระบบ

### Firewall

อนุญาต inbound เฉพาะ:

- TCP 22 จาก management subnet หรือ bastion เท่านั้น
- TCP 443 จากเครือข่ายผู้ใช้
- TCP 80 เฉพาะกรณี redirect หรือ ACME HTTP challenge

ห้ามเปิด TCP 5432, 8000, 5173 หรือ Redis ออกสู่เครือข่าย

Docker ระบุว่า published container ports อาจข้ามกฎ UFW/firewalld บางส่วนได้ ดังนั้นต้องกำหนด bind address ให้ชัดและใช้กฎใน `DOCKER-USER` หรือ firewall ชั้นเครือข่ายร่วมด้วย ดู [Docker firewall limitations](https://docs.docker.com/engine/install/ubuntu/#firewall-limitations) และ [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/)

## 3. ติดตั้ง Docker Engine และ Compose

ใช้ repository ทางการของ Docker ไม่ใช้ convenience script ใน production ขั้นตอนล่าสุดอยู่ที่ [Install Docker Engine on Ubuntu](https://docs.docker.com/engine/install/ubuntu/) และ [Install the Compose plugin](https://docs.docker.com/compose/install/linux/)

```bash
sudo apt update
sudo apt install -y ca-certificates curl git
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc

sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF

sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo docker version
sudo docker compose version
```

ผู้ใช้ที่อยู่ในกลุ่ม `docker` มีสิทธิ์ใกล้เคียง root คู่มือนี้จึงใช้ `sudo docker` และแนะนำให้ deploy ผ่านบัญชีเฉพาะหรือ automation ที่องค์กรควบคุม

## 4. ติดตั้ง source code

เลือก release tag หรือ commit ที่ผ่าน CI แล้ว ห้าม deploy จาก branch ที่เปลี่ยนตลอดโดยไม่มี release approval

```bash
sudo install -d -o "$USER" -g "$USER" /opt/sidatareq
git clone https://github.com/Burinboo256/DATAREQUEST_OPEN_METADATA.git /opt/sidatareq/app
cd /opt/sidatareq/app
git fetch --tags
git checkout <approved-tag-or-commit>
git rev-parse HEAD
```

บันทึก commit SHA หรือ image digest ลงใน change record

## 5. ตั้งค่า DNS และ TLS

### แบบ A: TLS reverse proxy อยู่บน VM เดียวกัน

แก้ port ของ service `nginx` ใน `docker-compose.production.yml` ให้รับเฉพาะ loopback:

```yaml
ports:
  - "127.0.0.1:8080:80"
```

ติดตั้ง host Nginx:

```bash
sudo apt install -y nginx
```

สร้าง `/etc/nginx/sites-available/sidatareq` โดยเปลี่ยน hostname และ certificate path:

```nginx
server {
    listen 80;
    server_name sidatareq.example.org;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl;
    server_name sidatareq.example.org;

    ssl_certificate /etc/ssl/certs/sidatareq-fullchain.pem;
    ssl_certificate_key /etc/ssl/private/sidatareq-key.pem;

    client_max_body_size 6m;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header X-Forwarded-Host $host;
        proxy_set_header X-Forwarded-Port 443;
    }
}
```

เปิดใช้งานและตรวจ syntax:

```bash
sudo ln -s /etc/nginx/sites-available/sidatareq /etc/nginx/sites-enabled/sidatareq
sudo nginx -t
sudo systemctl reload nginx
```

ใช้ certificate จาก corporate CA สำหรับ internal-only hostname หรือใช้ Certbot เมื่อ hostname สาธารณะผ่านเงื่อนไขของ CA ดู [Certbot documentation](https://eff-certbot.readthedocs.io/en/stable/)

เพิ่ม HSTS ที่ TLS edge หลังจากยืนยันแล้วว่าชื่อดังกล่าวรองรับ HTTPS ทุกเส้นทางและมีแผนต่ออายุ certificate ที่ทดสอบแล้ว

### แบบ B: องค์กรมี load balancer อยู่แล้ว

เปลี่ยน published port ให้ผูกกับ private IP ของ VM เช่น:

```yaml
ports:
  - "10.20.30.40:8080:80"
```

อนุญาต port 8080 เฉพาะ source IP ของ load balancer และตั้ง load balancer ให้ส่ง `Host`, `X-Real-IP`, `X-Forwarded-For` และ `X-Forwarded-Proto: https`

## 6. สร้าง production environment

ไฟล์ `.env.production` ถูก `.gitignore` ไว้แล้ว แต่ secret manager ขององค์กรยังเป็นวิธีที่ควรใช้มากกว่าไฟล์บน disk

```bash
cd /opt/sidatareq/app
cp .env.production.example .env.production
chmod 600 .env.production
```

สร้าง secret แต่ละตัวแยกกันและเก็บใน secret manager:

```bash
openssl rand -hex 24  # PostgreSQL password ที่ URL-safe
openssl rand -hex 32  # APP_SECRET_KEY
openssl rand -hex 32  # METRICS_TOKEN
```

แก้ `.env.production` ด้วย editor ที่ไม่บันทึก backup file ลง repository ตัวอย่างสำหรับ `sidatareq.example.org`:

```dotenv
POSTGRES_DB=sidatareq
POSTGRES_USER=sidatareq_app
POSTGRES_PASSWORD=<unique-url-safe-password>
DATABASE_URL=postgresql+psycopg://sidatareq_app:<same-password>@postgres:5432/sidatareq

APP_SECRET_KEY=<unique-64-hex-character-secret>
METRICS_TOKEN=<different-64-hex-character-secret>
CORS_ORIGINS=https://sidatareq.example.org
ALLOWED_HOSTS=sidatareq.example.org
APP_FRONTEND_URL=https://sidatareq.example.org

OPENMETADATA_BASE_URL=https://openmetadata.example.org
OPENMETADATA_API_TOKEN=<read-only-backend-token>

MALWARE_SCANNER_URL=https://scanner.example.org/scan
MALWARE_SCANNER_TOKEN=<scanner-token-if-required>
```

ถ้ารหัสผ่าน PostgreSQL มีอักขระพิเศษ ต้อง percent-encode เฉพาะส่วน password ใน `DATABASE_URL` หรือใช้รหัสที่สร้างแบบ hexadecimal ตามตัวอย่าง ห้ามใช้ `autogov/autogov`

### OIDC ซึ่งเป็นตัวเลือกที่แนะนำ

ลงทะเบียน callback ที่ identity provider:

```text
https://sidatareq.example.org/api/auth/oidc/callback
```

ตั้งค่า:

```dotenv
OIDC_ISSUER_URL=https://identity.example.org
OIDC_CLIENT_ID=sidatareq
OIDC_CLIENT_SECRET=<secret-manager-value>
OIDC_REDIRECT_URI=https://sidatareq.example.org/api/auth/oidc/callback
OIDC_SCOPES=openid profile email
OIDC_CLIENT_AUTH_METHOD=client_secret_post
OIDC_ALLOWED_ALGORITHMS=RS256
OIDC_ROLE_MAPPING_JSON={"SiDataReq-Requester":"REQUESTER","SiDataReq-Owner":"DATA_OWNER","SiDataReq-Steward":"DATA_STEWARD","SiDataReq-IT":"IT_PROVISIONER","SiDataReq-Security":"SECURITY_REVIEWER","SiDataReq-Admin":"ADMIN","SiDataReq-Auditor":"AUDITOR"}
LOCAL_AUTH_ENABLED=false
```

Security และ Data Governance ต้องอนุมัติ group-to-role mapping โดยเฉพาะกลุ่ม `ADMIN` ก่อนเปิดใช้

### Local authentication

ถ้าไม่ใช้ OIDC ต้องเปิด local authentication และ SMTP TLS:

```dotenv
LOCAL_AUTH_ENABLED=true
LOCAL_AUTH_ALLOWED_DOMAINS=example.org
SMTP_HOST=smtp.example.org
SMTP_PORT=587
SMTP_USERNAME=<service-account>
SMTP_PASSWORD=<secret-manager-value>
SMTP_FROM_EMAIL=sidatareq@example.org
SMTP_USE_SSL=false
SMTP_STARTTLS=true
```

Production จะไม่เริ่มหากไม่ได้เปิด OIDC หรือ local authentication อย่างน้อยหนึ่งแบบ

## 7. ตรวจ configuration ก่อน deploy

คำสั่ง `config` อาจแสดงค่าที่ถูก interpolate แล้ว จึงไม่ควรส่ง output ไปยัง log หรือ ticket ใช้ `--quiet` เท่านั้น:

```bash
cd /opt/sidatareq/app
sudo docker compose --env-file .env.production -f docker-compose.production.yml config --quiet
sudo docker compose --env-file .env.production -f docker-compose.production.yml build --pull backend frontend
sudo docker compose --env-file .env.production -f docker-compose.production.yml run --rm --no-deps backend \
  python -c 'from app.core.config import get_settings; get_settings().validate_runtime(); print("production configuration: OK")'
```

Production validation ต้องผ่านทั้งหมด รวมถึง:

- secret อย่างน้อย 32 ตัวอักษรและไม่ใช่ค่า default
- PostgreSQL credentials ไม่ใช่ development default
- HTTPS frontend/CORS/OpenMetadata/OIDC/scanner
- explicit `ALLOWED_HOSTS`; ห้ามใช้ `*`
- secure cookie, ปิด mock auth และ API docs
- OpenMetadata token, metrics token และ scanner จริง
- OIDC หรือ local authentication ที่ครบถ้วน

## 8. Migration และเริ่มระบบ

สำรองฐานข้อมูลก่อน migration ทุกครั้ง ในการติดตั้งครั้งแรกให้เริ่ม PostgreSQL แล้วรัน migration โดยไม่ seed ข้อมูล:

```bash
sudo docker compose --env-file .env.production -f docker-compose.production.yml up -d postgres
sudo docker compose --env-file .env.production -f docker-compose.production.yml exec -T postgres \
  sh -c 'pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"'

sudo docker compose --env-file .env.production -f docker-compose.production.yml run --rm backend \
  alembic upgrade head

sudo docker compose --env-file .env.production -f docker-compose.production.yml up -d
sudo docker compose --env-file .env.production -f docker-compose.production.yml ps
```

ห้ามรัน `autogov-seed` ใน production

ตรวจ log เฉพาะช่วงล่าสุดและอย่านำ token หรือข้อมูลผู้ใช้ไปแนบ ticket:

```bash
sudo docker compose --env-file .env.production -f docker-compose.production.yml logs --tail=200 backend nginx
```

## 9. ตรวจหลัง deploy

จากเครื่องในเครือข่ายผู้ใช้:

```bash
curl --fail --silent --show-error https://sidatareq.example.org/api/health
curl --fail --silent --show-error https://sidatareq.example.org/api/health/database
curl --fail --silent --show-error https://sidatareq.example.org/api/health/openmetadata
curl --fail --silent --show-error https://sidatareq.example.org/api/health/integrations
```

ผลต้องไม่แสดง token, upstream payload, connection string หรือข้อมูลส่วนบุคคล

ตรวจ metrics จาก monitoring network เท่านั้น:

```bash
curl --fail --silent --show-error \
  -H 'Authorization: Bearer <metrics-token-from-secret-manager>' \
  https://sidatareq.example.org/api/health/metrics
```

รัน certification จาก trusted operator workstation:

```bash
cd backend
python3 -m venv .venv
.venv/bin/python -m pip install -e .
export SIDATAREQ_METRICS_TOKEN='<metrics-token-from-secret-manager>'
.venv/bin/sidatareq-phase9-certify https://sidatareq.example.org
unset SIDATAREQ_METRICS_TOKEN
```

จากนั้นทดสอบด้วย approved test identity:

1. login และ logout
2. group-to-role mapping และ role switch
3. session revocation
4. สร้างและอนุมัติคำขอ synthetic
5. upload ไฟล์สะอาดและไฟล์ทดสอบที่ scanner อนุมัติให้ใช้
6. OpenMetadata catalog และ degradation behavior
7. local registration/email verification/password reset ถ้าเปิด local authentication

## 10. Monitoring และ log

- เก็บ container logs ไปยังระบบกลางและกำหนด retention
- alert เมื่อมี `401`, `403`, `429`, `5xx`, database unavailable หรือ integration degradation ซ้ำ
- scrape `/api/health/metrics` ด้วย token จาก secret manager
- import rule ตั้งต้นจาก `ops/alerts/phase9-prometheus.yml`
- ตรวจว่าทุก alert มี owner และ route ที่ทดสอบแล้ว
- ห้ามเก็บ query string, cookie, token, raw OpenMetadata payload หรือ attachment content ใน log

## 11. Backup

สำรอง PostgreSQL และ attachment volume ใน recovery point เดียวกัน เก็บไฟล์บน encrypted off-host storage และทดสอบ restore ตาม RPO/RTO ขององค์กร

```bash
backup_dir=/var/backups/sidatareq/$(date -u +%Y%m%dT%H%M%SZ)
sudo install -d -m 700 "$backup_dir"

sudo docker compose --env-file .env.production -f docker-compose.production.yml exec -T postgres \
  sh -c 'pg_dump -Fc -U "$POSTGRES_USER" "$POSTGRES_DB"' \
  | sudo tee "$backup_dir/postgres.dump" >/dev/null

sudo docker run --rm \
  -v autogov-production_attachment_data:/data:ro \
  alpine:3.22 tar czf - -C /data . \
  | sudo tee "$backup_dir/attachments.tgz" >/dev/null

sudo sha256sum "$backup_dir/postgres.dump" "$backup_dir/attachments.tgz" \
  | sudo tee "$backup_dir/SHA256SUMS" >/dev/null
```

การมี backup อย่างเดียวไม่ถือว่าพร้อม ต้อง restore เข้า isolated database/volume, เปรียบเทียบจำนวน record/file, ทดสอบ authorized/unauthorized attachment download และบันทึก RPO/RTO จริง ดู drill เพิ่มเติมที่ `ops/runbooks/phase9-drills.md`

## 12. Upgrade

1. ยืนยัน CI, image/SBOM/signature evidence และ approved release SHA
2. สำรอง PostgreSQL และ attachment volume
3. ตรวจ migration และ rollback impact
4. checkout approved release
5. build/pull, validate, migrate และ recreate services

```bash
cd /opt/sidatareq/app
git fetch --tags
git checkout <approved-new-tag-or-commit>

sudo docker compose --env-file .env.production -f docker-compose.production.yml build --pull
sudo docker compose --env-file .env.production -f docker-compose.production.yml run --rm backend alembic upgrade head
sudo docker compose --env-file .env.production -f docker-compose.production.yml up -d
```

รัน health, certification และ browser acceptance ซ้ำหลัง upgrade

## 13. Rollback

- เก็บ previous image digest/commit และ pre-deployment backup ทุกครั้ง
- ให้ rollback application image ก่อน และคง schema แบบ forward-compatible เมื่อทำได้
- ใช้ `alembic downgrade` เฉพาะหลัง migration-specific data-loss review และ change approval
- หยุด traffic ระหว่าง schema rollback
- ตรวจ health, authentication, request/policy reads และ audit continuity หลัง rollback

ตัวอย่าง rollback application:

```bash
cd /opt/sidatareq/app
git checkout <previous-approved-tag-or-commit>
sudo docker compose --env-file .env.production -f docker-compose.production.yml build
sudo docker compose --env-file .env.production -f docker-compose.production.yml up -d
```

## 14. Troubleshooting

### `Unsafe production configuration`

อ่านรายการปัญหาจาก backend log แล้วแก้ environment ให้ครบ ห้ามเปลี่ยน `APP_ENV` เป็น development เพื่อข้าม validation

### HTTP 400 หรือ `Invalid host header`

ตรวจ `ALLOWED_HOSTS` ให้ตรงกับ hostname ที่ browser ใช้ และตรวจว่า reverse proxy ส่ง `Host` เดิม

### Login loop หรือ cookie ไม่ถูกส่ง

ตรวจว่า URL เป็น HTTPS, callback ตรงกับ IdP ทุกตัวอักษร, reverse proxy ส่ง `X-Forwarded-Proto: https`, เวลา VM ถูกต้อง และ browser ไม่ใช้ IP คนละชื่อกับ cookie host

### CORS error

`CORS_ORIGINS` ต้องเป็น origin เต็ม เช่น `https://sidatareq.example.org` ไม่มี path และต้องตรง scheme/host/port จริง

### OpenMetadata unavailable

ตรวจ DNS, route, CA trust, token permission และ `/api/health/openmetadata` จาก backend network ห้ามปิด SSL verification

### Database unavailable

```bash
sudo docker compose --env-file .env.production -f docker-compose.production.yml ps postgres
sudo docker compose --env-file .env.production -f docker-compose.production.yml logs --tail=100 postgres backend
```

ตรวจ disk full, volume mount, password encoding และ connection timeout ก่อน restart

## 15. Production acceptance checklist

- [ ] DNS และ HTTPS certificate ผ่านจาก client network
- [ ] เปิดเฉพาะ port ที่อนุมัติ; PostgreSQL/backend/frontend ไม่ถูก expose
- [ ] `.env.production` permission เป็น `600` หรือ secrets มาจาก secret manager
- [ ] Production runtime validation ผ่าน
- [ ] OpenMetadata HTTPS/read-only และ scanner จริงผ่าน health check
- [ ] OIDC/local authentication, role mapping, logout และ revocation ผ่าน
- [ ] SMTP delivery ผ่านเมื่อเปิด local authentication
- [ ] Metrics scrape และ alert routing ผ่าน
- [ ] Backup/restore และ rollback drill ผ่าน RPO/RTO
- [ ] Desktop/mobile browser acceptance ผ่านด้วย synthetic data
- [ ] CI, vulnerability scan, SBOM, signature และ release digest ถูกเก็บ
- [ ] Security, Data Governance, Operations และ Application Owner ลงนาม

## เอกสารอ้างอิง

- [Docker Engine on Ubuntu](https://docs.docker.com/engine/install/ubuntu/)
- [Docker Compose plugin](https://docs.docker.com/compose/install/linux/)
- [Use Compose in production](https://docs.docker.com/compose/how-tos/production/)
- [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/)
- [Docker Compose secrets](https://docs.docker.com/reference/compose-file/secrets/)
- [Certbot documentation](https://eff-certbot.readthedocs.io/en/stable/)
