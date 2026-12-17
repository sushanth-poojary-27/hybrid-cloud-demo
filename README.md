# Hybrid Cloud Live Telemetry Platform

A hybrid cloud CI/CD and observability project connecting an on-premise **Private Cloud** (Oracle VirtualBox Kali Linux VM running Docker and Jenkins) to a **Public Cloud** (AWS EC2 running Kubernetes `k3s` and AWS Lambda serverless health checks in `ap-south-1`, Mumbai).

One Git push triggers a 5-stage Jenkins pipeline that builds a containerized Python FastAPI dashboard, deploys it locally inside the Private VM, pushes versioned images to Docker Hub, and rolls out updates automatically to Kubernetes on AWS EC2.

---

## Architecture Overview

```text
Developer / GitHub (main branch)
        │
        ▼
┌───────────────────────────────────────────┐
│  Private Cloud (On-Premise)               │
│  Host OS: Windows                         │
│  Hypervisor: Oracle VirtualBox (Type-2)   │
│  Guest VM: Kali Linux                     │
│                                           │
│  • Jenkins CI/CD (localhost:8080)         │
│      1. Checkout GitHub repo              │
│      2. Build Docker image                │
│      3. Deploy local container (:8000)    │
│      4. Push image to Docker Hub          │
│      5. SSH deploy manifest to AWS EC2    │
│  • Docker Container: hybrid-private-app   │
└───────────────┬──────────────────┬────────┘
                │ HTTPS Push       │ SSH (Port 22, .pem key)
                ▼                  │ Stream k8s-deployment.yaml
     ┌────────────────────┐        │
     │     Docker Hub     │        │
     │ sushanth127/       │        │
     │ hybrid-cloud-app   │        │
     └──────────┬─────────┘        │
                │ HTTPS Pull       ▼
┌───────────────┴──────────────────────────────────────┐
│  Public Cloud — AWS (ap-south-1, Mumbai)             │
│                                                      │
│  • EC2 Instance (t3.micro, Ubuntu, 1 GB RAM + 2 GB   │
│    swap, Security Group: hybrid-cloud-sg)            │
│  • Kubernetes (k3s v1.37.3+k3s1, lightweight)        │
│  • Deployment: hybrid-cloud-app                      │
│  • NodePort Service: 80:30080/TCP                    │
│  • Endpoint: http://<EC2_PUBLIC_IP>:30080            │
└──────────────────────────┬───────────────────────────┘
                           │
        Outbound HTTPS ping every 5s (from both clouds)
                           ▼
             ┌────────────────────────────┐
             │   AWS Lambda (Serverless)  │
             │   Region: ap-south-1       │
             │   Function URL (JSON API)  │
             └────────────────────────────┘
```

### Why No VPN (e.g., Tailscale)?
All network communication is **outbound** from Private to Public:
* **Image Sync:** Private VM pushes images to Docker Hub over HTTPS; EC2 pulls them over HTTPS.
* **Deployment Control:** Private Jenkins connects to EC2 over SSH (port `22`) using an injected `.pem` key.
* **Serverless Monitoring:** Both dashboards send outbound HTTPS GET requests every 5 seconds to the AWS Lambda Function URL.

Because the Public Cloud never needs to reach back inside the local VirtualBox network, the VM stays isolated behind VirtualBox NAT without requiring a VPN tunnel.

---

## Tech Stack

| Layer | Technology | Role |
| :--- | :--- | :--- |
| **Application Backend** | Python 3.11, FastAPI, Uvicorn, `psutil`, `httpx` | Collects live CPU/RAM, uptime, OS kernel, container/pod ID, and Lambda latency |
| **Frontend UI** | HTML, CSS, JavaScript (embedded in `main.py`) | Dark-themed telemetry dashboard auto-refreshing every 5 seconds |
| **Containerization** | Docker | Packages app runtime and dependencies into `sushanth127/hybrid-cloud-app` |
| **Container Registry** | Docker Hub | Stores `latest` and versioned build tags (`v4`, `v6`, `v7`, etc.) |
| **CI/CD Automation** | Jenkins (`Jenkinsfile`) | Orchestrates the 5-stage hybrid build and deployment pipeline |
| **Private Cloud** | Oracle VirtualBox (Type-2) + Kali Linux VM | Hosts Jenkins and the local `hybrid-private-app` container on port `8000` |
| **Public Cloud (IaaS)** | AWS EC2 (`t3.micro`, Ubuntu, `ap-south-1`) | Hosts the single-node Kubernetes cluster behind `hybrid-cloud-sg` |
| **Orchestration** | Kubernetes (`k3s`) | Manages the app Pod lifecycle and exposes NodePort `30080` |
| **Serverless (FaaS)** | AWS Lambda (Function URL, `ap-south-1`) | Returns live JSON health/timestamp response to monitor cloud latency |

---

## Repository Structure

```text
hybrid-cloud-demo/
├── main.py               # FastAPI telemetry backend + embedded HTML/CSS/JS dashboard
├── Dockerfile            # Container build specification (Python 3.11 + dependencies)
├── Jenkinsfile           # 5-stage declarative CI/CD pipeline
├── k8s-deployment.yaml   # Kubernetes Deployment & NodePort Service (80:30080)
├── .gitignore            # Excludes local artifacts (e.g., .venv, secrets)
└── README.md             # Project documentation
```

### Environment Variables (`main.py`)
The exact same codebase runs in both environments, controlled by environment variables:

| Variable | Description | Example Value |
| :--- | :--- | :--- |
| `DEPLOY_ENV` | Dashboard environment label | `Private Cloud (VirtualBox Kali VM)` / `Public Cloud (AWS EC2 + k3s)` |
| `BUILD_NUMBER` | Jenkins build or deployment tag | `7` / `Private-Local` |
| `LAMBDA_URL` | AWS Lambda Function URL *(optional)* | `https://<lambda-id>.lambda-url.ap-south-1.on.aws` |

> Leaving `LAMBDA_URL` unset runs the dashboard in standalone **Private-Only Mode** (`Not configured` shown in the Lambda response panel).

---

## CI/CD Pipeline Stages (`Jenkinsfile`)

The pipeline runs inside the Jenkins job `hybrid-cloud-pipeline` on the Kali Linux VM:

1. **Stage 1 — Checkout:** Pulls the latest source code from `https://github.com/sushanth-poojary-27/hybrid-cloud-demo` (`main` branch).
2. **Stage 2 — Build Docker Image (Private VM):** Builds `sushanth127/hybrid-cloud-app` on the Kali VM using `Dockerfile`.
3. **Stage 3 — Deploy to Private Cloud (VirtualBox):** Replaces `hybrid-private-app` and launches it locally on port `8000` (`http://localhost:8000`).
4. **Stage 4 — Push to Docker Hub:** Authenticates with a scoped Read & Write Personal Access Token (`dockerhub-creds`) and pushes `latest` and versioned build tags.
5. **Stage 5 — Deploy to AWS EC2 (`k3s`):** Uses Jenkins `sshagent` (`aws-ec2-key`) to connect over SSH (port `22`) with `ServerAliveInterval=15`, streams `k8s-deployment.yaml` directly over SSH, and runs `kubectl apply`.

### Jenkins Credentials Configured
No passwords or private keys are committed to GitHub.
* `dockerhub-creds` — Docker Hub username and scoped Read & Write Personal Access Token.
* `aws-ec2-key` — AWS EC2 `.pem` private key injected at runtime via `sshagent`.

---

## Verified Live Run (Jenkins Build `#7`)

Snapshot captured on **December 14, 2026** showing both environments running simultaneously from the same build:

| Metric | Private Cloud (`http://localhost:8000`) | Public Cloud (`http://13.203.79.226:30080`) |
| :--- | :--- | :--- |
| **Environment** | `Private Cloud (VirtualBox Kali VM)` | `Public Cloud (AWS EC2 + k3s)` |
| **Jenkins Build** | `#7` (`Finished: SUCCESS`) | `#7` (`Finished: SUCCESS`) |
| **Pod / Container ID** | `cfd80db7bf14` | `hybrid-cloud-app-8578744dcb-tv4w4` |
| **OS Kernel** | `Linux 6.19.1+kali-amd64` | `Linux 7.0.0-1021-aws` |
| **CPU / RAM** | `5% CPU \| 57.5% RAM` | `5.3% CPU \| 79.7% RAM` |
| **Client Source IP in Logs** | `10.0.2.2` (VirtualBox NAT) | `10.42.0.1` (`k3s` cluster network) |
| **AWS Lambda Ping** | Outbound check (`ConnectTimeout` on transient NAT lag) | `HTTP 200 (29.3ms)` |

Sample live JSON response from AWS Lambda (`ap-south-1`):
```json
{
  "service": "AWS Lambda Serverless",
  "region": "ap-south-1",
  "checked_at": "2026-12-14T17:50:31.402996+00:00"
}
```

---

## Setup & Usage Commands

### 1. AWS EC2 Security Group (`hybrid-cloud-sg`)
Inbound rules configured on the EC2 instance:

| Type | Port | Purpose |
| :--- | :--- | :--- |
| SSH | `22` | Jenkins Stage 5 remote deployment and admin access |
| HTTP | `80` | Standard HTTP traffic |
| Custom TCP | `30080` | Kubernetes `NodePort` exposing the Public Cloud dashboard |

*(Note: Stopping and starting an EC2 instance without an Elastic IP changes its public IPv4 address, so update `EC2_HOST` in `Jenkinsfile` if the instance is restarted.)*

### 2. Lightweight `k3s` Installation on EC2 (1 GB RAM)
Disable heavy default add-ons so `k3s` fits comfortably alongside a 2 GB Linux swap file:
```bash
curl -sfL [https://get.k3s.io](https://get.k3s.io) | INSTALL_K3S_EXEC="--disable traefik --disable metrics-server --disable local-path" sh -
```

Apply and verify the deployment:
```bash
sudo kubectl delete deployment hybrid-cloud-app --ignore-not-found && \
sudo kubectl apply -f /home/ubuntu/k8s-deployment.yaml && \
sleep 25 && sudo kubectl get nodes,pods,svc
```

Check local HTTP response on EC2:
```bash
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:30080
```

### 3. Private Cloud (VirtualBox Kali VM)
Verify Jenkins and Docker services:
```bash
sudo systemctl is-active jenkins docker && docker ps
```

View the active Jenkins workspace copy of `Jenkinsfile`:
```bash
cat /var/lib/jenkins/workspace/hybrid-cloud-pipeline/Jenkinsfile
```

### 4. Run Standalone Private-Only Mode (Isolated from AWS)
Start the container strictly locally inside the Kali VM without `LAMBDA_URL` or Public Cloud calls:
```bash
docker rm -f hybrid-private-app && docker run -d \
  --name hybrid-private-app \
  -p 8000:8000 \
  -e DEPLOY_ENV="Private Cloud Only (VirtualBox Kali VM)" \
  -e BUILD_NUMBER="Private-Local" \
  sushanth127/hybrid-cloud-app:latest
```

Alternatively, run directly with Python/Uvicorn (without Docker):
```bash
uvicorn main:app --host 0.0.0.0 --port 8000
```

---

## Key Issues Solved & Engineering Fixes

* **Memory exhaustion on 1 GB RAM EC2 (`NodeNotReady` & `FailedMount`):** Default `k3s` add-ons (`traefik`, `metrics-server`, `local-path`) and a stalled `helm-install-gateway-api-crd` workload starved the API server, triggering `failed to sync configmap cache: timed out` and `NodeNotReady`. Added a **2 GB Linux swap file** and disabled those add-ons, freeing roughly ~400 MB of RAM.
* **Competing Kubernetes pods (`ContainerCreating` / `Pending`):** Running `kubectl apply` and `kubectl rollout restart` back-to-back spawned overlapping pods that stalled the small node. Fixed by deleting the stuck deployment and applying a single clean manifest.
* **VirtualBox NAT disconnects on `scp`:** Standard `scp` (SFTP) dropped connections across VirtualBox NAT during Stage 5. Updated Stage 5 to stream `k8s-deployment.yaml` directly over standard `ssh` with `ServerAliveInterval=15`.
* **Docker Hub CLI authentication failure:** Replaced account password login with a scoped Read & Write Personal Access Token stored in Jenkins Credentials (`dockerhub-creds`).
* **Browser `ERR_SSL_PROTOCOL_ERROR` on port `30080`:** Chrome attempted HTTPS auto-upgrade against a plain HTTP NodePort service. Access explicitly using **`http://<EC2_PUBLIC_IP>:30080`** (or disable HTTPS-only upgrades for that host).

---

## Troubleshooting & Cleanup

* **Inspect Kubernetes events if a pod stalls:**
  ```bash
  sudo kubectl get events --sort-by='.lastTimestamp' | tail -n 12
  ```
* **Check Ubuntu firewall (`ufw`) status on EC2:**
  ```bash
  sudo ufw status
  ```
* **Shutting down the Kali VM safely between sessions:** Choose **Save the machine state** in VirtualBox so Jenkins and Docker resume quickly without full service restarts.
* **Cleaning up AWS resources after demo:** Terminate the EC2 instance (`hybrid-cloud-k8s-server`), remove the Lambda function/Function URL if no longer needed, and delete unused Security Groups to avoid ongoing AWS usage.

---

## Demo & Workflow Notes

For live demonstrations inside a VirtualBox VM:
* Keep a clean cloned copy of this repository on the **Kali Desktop** (`~/hybrid-cloud-demo`) instead of relying solely on `/var/lib/jenkins/workspace/`.
* Bookmark `http://localhost:8000`, `http://localhost:8080`, and `http://<EC2_PUBLIC_IP>:30080` directly inside **Kali's own browser** rather than forwarding through Windows tabs.
* Consider configuring a separate **one-click `private-only-pipeline`** Jenkins job (Stages 1–3 only) and/or **Portainer** for visual container control during live evaluations.

---

## Links

* **GitHub Repository:** `https://github.com/sushanth-poojary-27/hybrid-cloud-demo`
* **Docker Hub Image:** `https://hub.docker.com/r/sushanth127/hybrid-cloud-app`
* **Author:** Sushanth Poojary (`sushanth-poojary-27`)