# AWS Temporary Deployment Guide (SIH Demo)

This guide documents the temporary infrastructure setup to host the Okeanos backend on AWS EC2, with the frontend remaining on Vercel.

## 1. Architecture

*   **Frontend**: Hosted on Vercel (React + CRACO).
*   **Backend Hosting**: AWS EC2 instance (`t3.medium`) in `ap-south-1` (Mumbai).
*   **Web Server**: Nginx handling HTTPS (port 443) and HTTP (port 80).
*   **Application Server**: FastAPI running inside a Docker container (port 8000, exposed only internally).
*   **Data & Models**: Heavy ML artifacts (~3GB) are transferred via SCP to the EC2 Elastic Block Store (EBS) and mounted directly into the Docker container.
*   **HTTPS/SSL**: Uses Let's Encrypt (Certbot) with a dynamic DNS service (`nip.io`) to instantly secure the API without needing a custom domain name.

## 2. Prerequisites

*   AWS Account with Free Tier or active credits.
*   AWS CLI installed locally (optional, but recommended).
*   Local copy of the `okeanos` repository containing `checkpoints_frozen/` and `data/processed_b/`.

## 3. AWS Account / Budget Setup

Since you have $100 in credits, cost control is paramount.

1.  Navigate to **Billing and Cost Management** -> **Budgets**.
2.  Click **Create a budget** -> **Use a template** -> **Zero spend budget**.
3.  Set the threshold alerts at **$5**, **$10**, and **$25**.
4.  Provide your email to receive alerts if your instance exceeds expected costs.

**Cost Estimate (`ap-south-1` Mumbai)**:
*   `t3.medium` EC2: ~$30.36/month (~$1.01/day)
*   30GB gp3 EBS Volume: ~$2.40/month
*   Public IPv4 Address: ~$3.60/month
*   **Total Expected Cost**: ~$36.50/month (~$1.20/day).
*   *Note*: Your $100 credit is more than sufficient for a 1-14 day SIH demo.

## 4. EC2 Creation

We recommend a **`t3.medium`** (2 vCPU, 4 GiB RAM).
*   *Why?* The backend loads the ~2.5GB dataset using memory mapping (`mmap_mode="r"`), meaning the RAM footprint is very small. The model itself is ~196MB. A `t3.medium` provides enough memory for Python, PyTorch, Docker, and Nginx to run simultaneously without OOM crashes. A `t3.small` (2GB) is risky under load.

**Launch Configuration**:
*   **AMI**: Ubuntu Server 24.04 LTS (HVM), SSD Volume Type (`amd64` architecture).
*   **Instance Type**: `t3.medium`.
*   **Key Pair**: Create a new RSA key pair (e.g., `okeanos-key.pem`) and download it.
*   **Network Settings**: Allow SSH traffic from *My IP*. Do **not** allow HTTP/HTTPS yet.

## 5. Security Group

Create/Edit the security group attached to your EC2 instance:
*   **Inbound Rule 1**: Type: `SSH`, Port: `22`, Source: `My IP` (or `0.0.0.0/0` temporarily if your IP changes).
*   **Inbound Rule 2**: Type: `HTTP`, Port: `80`, Source: `0.0.0.0/0`.
*   **Inbound Rule 3**: Type: `HTTPS`, Port: `443`, Source: `0.0.0.0/0`.
*   **DO NOT** expose Port `8000`.

## 6. EBS Sizing

Set the root volume to **30 GB (gp3)**.
*   *Why?* Ubuntu OS takes ~4GB, Docker takes ~3GB, the dataset is ~2.5GB, and the model is ~200MB. 30GB provides ample headroom for Docker builds, pip cache, and volume caching.

## 7. Artifact Transfer Strategy

**Option B (Host Mounts)** is the chosen strategy.
Instead of baking the massive 3GB dataset and model into a Docker image (which makes the image slow to build and transfer), we will securely copy (SCP) the raw files to the EC2 host's persistent EBS volume once using PowerShell.

## 8. Docker & FastAPI Configuration

We will use the existing `Dockerfile`.
When running the container, we will mount the host directories into the container:
```bash
docker run -d --name okeanos-api -p 127.0.0.1:8000:8000 \
  -v /opt/okeanos/checkpoints_frozen:/app/checkpoints_frozen:ro \
  -v /opt/okeanos/data:/app/data \
  -e OKEANOS_CHECKPOINT=/app/checkpoints_frozen/seed42/best.pt \
  -e OKEANOS_DATA_DIR=/app/data/processed_b \
  okeanos-api:latest
```
*Note*: `data` is mounted read-write so the `PredictionCache` can save `.npy` volumes to `/app/data/cache`.

## 9. Nginx & HTTPS Configuration

Nginx will reverse proxy requests to the internal Docker container.
We will use `nip.io` combined with Certbot to get an instant HTTPS certificate for your EC2's public IP address.

## 10. Frontend / Vercel Configuration

Update the environment variable in your Vercel project settings:
*   **Variable Name**: `REACT_APP_BACKEND_URL`
*   **Value**: `https://<YOUR-EC2-IP>.nip.io`

Ensure CORS in FastAPI (`main.py`) allows requests from your Vercel domain. If it uses a wildcard `allow_origins=["*"]`, leave it for the temporary demo.

---

# FINAL "DO THIS NOW" QUICKSTART

Follow these commands in exact order. Replace `<YOUR-EC2-IP>` with your EC2 instance's public IP address, and `<PATH-TO-KEY>` with the absolute path to your `.pem` key (e.g., `C:\Users\F(x)ash\Downloads\okeanos-key.pem`).

### Step 1: Transfer Heavy Artifacts via SCP
Open **PowerShell** and navigate to your `okeanos` repository root (`C:\Users\F(x)ash\Documents\SIH`). Run:

```powershell
# Create remote directories
ssh -i "<PATH-TO-KEY>" ubuntu@<YOUR-EC2-IP> "sudo mkdir -p /opt/okeanos/checkpoints_frozen /opt/okeanos/data && sudo chown -R ubuntu:ubuntu /opt/okeanos"

# Copy checkpoints (this will take a minute)
scp -i "<PATH-TO-KEY>" -r checkpoints_frozen\* ubuntu@<YOUR-EC2-IP>:/opt/okeanos/checkpoints_frozen/

# Copy processed_b data (this will take a few minutes)
scp -i "<PATH-TO-KEY>" -r data\processed_b ubuntu@<YOUR-EC2-IP>:/opt/okeanos/data/

# Copy source code (exclude local heavy files)
scp -i "<PATH-TO-KEY>" -r src Dockerfile pyproject.toml requirements.txt ubuntu@<YOUR-EC2-IP>:/home/ubuntu/
```

### Step 2: Install Docker & Nginx on EC2
SSH into the EC2 instance using PowerShell:
```powershell
ssh -i "<PATH-TO-KEY>" ubuntu@<YOUR-EC2-IP>
```

Run these commands on the EC2 instance:
```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y docker.io nginx certbot python3-certbot-nginx
sudo systemctl enable --now docker
sudo usermod -aG docker ubuntu
```
*(You must log out and log back in by typing `exit` and running the ssh command again to apply docker permissions)*

### Step 3: Build and Run the Docker Container
```bash
# Build the lightweight Docker image natively
docker build -t okeanos-api:latest /home/ubuntu/

# Create the cache directory explicitly
mkdir -p /opt/okeanos/data/cache

# Run the container with host mounts (Internal port 8000 only)
docker run -d --name okeanos-api \
  --restart unless-stopped \
  -p 127.0.0.1:8000:8000 \
  -v /opt/okeanos/checkpoints_frozen:/app/checkpoints_frozen:ro \
  -v /opt/okeanos/data:/app/data \
  -e OKEANOS_CHECKPOINT=/app/checkpoints_frozen/seed42/best.pt \
  -e OKEANOS_DATA_DIR=/app/data/processed_b \
  okeanos-api:latest

# Verify it is running
docker ps
docker logs okeanos-api
```
*Wait ~10 seconds, then verify the local healthcheck:*
```bash
curl http://127.0.0.1:8000/health
```
*(Should return healthy)*

### Step 4: Configure Nginx & Let's Encrypt (HTTPS)
Create the Nginx configuration file:
```bash
sudo nano /etc/nginx/sites-available/okeanos
```
Paste this exact content (Replace `<YOUR-EC2-IP>`):
```nginx
server {
    listen 80;
    server_name <YOUR-EC2-IP>.nip.io;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        
        # Disable buffering for large float16 binary responses
        proxy_buffering off;
        proxy_read_timeout 120s;
    }
}
```
Save and enable the site:
```bash
sudo ln -s /etc/nginx/sites-available/okeanos /etc/nginx/sites-enabled/
sudo rm /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl restart nginx
```

Obtain the free SSL Certificate via Certbot:
```bash
sudo certbot --nginx -d <YOUR-EC2-IP>.nip.io --non-interactive --agree-tos -m dummy@example.com
```

### Step 5: Verify Public API
Open a browser or use curl on your local PC:
```bash
curl https://<YOUR-EC2-IP>.nip.io/metadata
```

### Step 6: Update Vercel Frontend
1. Go to your Vercel Dashboard -> Okeanos Project -> Settings -> Environment Variables.
2. Update `REACT_APP_BACKEND_URL` to `https://<YOUR-EC2-IP>.nip.io`.
3. Redeploy your frontend on Vercel.

---

# Troubleshooting

**SYMPTOM**: OOM (Out of Memory) / Container Exits Suddenly
**CAUSE**: EC2 instance ran out of RAM while loading the model or responding to multiple requests.
**FIX**: Ensure you are using `t3.medium`. Check RAM with `free -h`. If memory is exhausted, restart the container `docker restart okeanos-api`. 

**SYMPTOM**: 404 on API Endpoint / Nginx 502 Bad Gateway
**CAUSE**: The FastAPI container crashed, or Nginx cannot reach port 8000.
**FIX**: Check logs via `docker logs okeanos-api`. Ensure it is bound to `127.0.0.1:8000`.

**SYMPTOM**: Float16 Decoding Failure on Frontend
**CAUSE**: Nginx is buffering the binary response and corrupting it, or compressing it unexpectedly.
**FIX**: Ensure `proxy_buffering off;` is set in the Nginx config, and check if `gzip` is causing issues.

# Teardown Commands (After SIH)
1. Go to EC2 Console -> Instances. Select the instance -> **Instance State** -> **Terminate**.
2. Terminating the instance will automatically delete the 30GB EBS volume if you left "Delete on termination" enabled.
3. Check **Elastic IPs** in the left menu. If you allocated one, **Release** it so you aren't charged for an unused IP.
