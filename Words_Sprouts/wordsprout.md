# 🌱 WordSprout — Vocabulary Learning App

WordSprout is a full-stack vocabulary learning application designed for 8-year-old children. It uses AWS Bedrock (Claude AI) to generate 5 fresh vocabulary words every day, stores user progress in DynamoDB, and delivers an interactive learning experience with quizzes and progress tracking.

---

## 🏗️ Architecture

![WordSprout Architecture](Wordsprout.png)

### How it works

1. **EventBridge** triggers the Lambda at 12:00 AM SGT daily to generate new words via AWS Bedrock
2. **React frontend** is hosted on S3 and served globally via CloudFront
3. **API Gateway** routes all frontend requests to the Lambda function
4. **Lambda** handles authentication, word generation, and progress management
5. **DynamoDB** stores users, daily words, and per-user learning progress

### AWS Services Used

| Service | Purpose |
|---|---|
| AWS Lambda (Python 3.11) | Backend API + word generation logic |
| API Gateway (HTTP API) | REST API routing |
| DynamoDB | Users, words, and progress storage |
| S3 | Static frontend hosting |
| CloudFront | CDN + HTTPS + custom domain |
| Route 53 | DNS for custom domain |
| AWS Bedrock (Claude AI) | AI-generated daily vocabulary words |
| EventBridge | Scheduled daily word generation at 12 AM SGT |
| ACM | SSL certificate for custom domain |

---

## 📁 Project Structure

```
Words_Sprouts/
├── frontend/frontend/        # React application
│   ├── src/
│   │   ├── App.js            # Main app component
│   │   └── App.css           # Styles
│   ├── public/
│   └── package.json
├── lambda/
│   └── handler.py            # Lambda function (API + Bedrock + DynamoDB)
├── terraform/
│   ├── main.tf               # All AWS infrastructure
│   ├── outputs.tf            # Terraform outputs
│   └── .terraform.lock.hcl
├── user_manager.py           # CLI tool to create/list users
├── wordsprout.md             # This file
└── README.md
```

---

## 📋 Prerequisites

- AWS Account with permissions for Lambda, DynamoDB, S3, CloudFront, API Gateway, Route 53, Bedrock

### Install AWS CLI

**macOS**
```bash
curl "https://awscli.amazonaws.com/AWSCLIV2.pkg" -o "AWSCLIV2.pkg"
sudo installer -pkg AWSCLIV2.pkg -target /
aws --version
```

**Linux**
```bash
curl "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o "awscliv2.zip"
unzip awscliv2.zip
sudo ./aws/install
aws --version
```

**Windows** — Download and run the MSI installer from https://aws.amazon.com/cli/

Then configure with your credentials:
```bash
aws configure
# AWS Access Key ID: <your-access-key>
# AWS Secret Access Key: <your-secret-key>
# Default region name: ap-southeast-1
# Default output format: json
```

### Install Terraform (>= 1.0)

**macOS**
```bash
brew tap hashicorp/tap
brew install hashicorp/tap/terraform
terraform --version
```

**Linux**
```bash
sudo apt-get update && sudo apt-get install -y gnupg software-properties-common
wget -O- https://apt.releases.hashicorp.com/gpg | sudo gpg --dearmor -o /usr/share/keyrings/hashicorp-archive-keyring.gpg
echo "deb [signed-by=/usr/share/keyrings/hashicorp-archive-keyring.gpg] https://apt.releases.hashicorp.com $(lsb_release -cs) main" | sudo tee /etc/apt/sources.list.d/hashicorp.list
sudo apt-get update && sudo apt-get install terraform
terraform --version
```

**Windows** — Download the binary from https://developer.hashicorp.com/terraform/downloads and add it to your PATH.

### Install Node.js >= 16 and npm

**macOS**
```bash
brew install node
node --version
npm --version
```

**Linux**
```bash
curl -fsSL https://deb.nodesource.com/setup_18.x | sudo -E bash -
sudo apt-get install -y nodejs
node --version
npm --version
```

**Windows** — Download the installer from https://nodejs.org/ (LTS version recommended)

### Install Python 3.11

**macOS**
```bash
brew install python@3.11
python3 --version
```

**Linux**
```bash
sudo apt-get update
sudo apt-get install -y python3.11 python3.11-pip
python3 --version
```

**Windows** — Download from https://www.python.org/downloads/ and check "Add Python to PATH" during install.

---

## 🚀 First-Time Setup

### 1. Clone the repository

```bash
git clone https://github.com/Satyajit0709/wordsprout.git
cd Words_Sprouts
```

### 2. Provision AWS infrastructure with Terraform

```bash
cd terraform
terraform init
terraform plan
terraform apply
```

> Note: Before applying, update `main.tf` with your own values:
> - `acm_certificate_arn` — your ACM certificate ARN (must be in us-east-1 for CloudFront)
> - `zone_id` — your Route 53 hosted zone ID
> - `aliases` — your custom domain name

After `terraform apply`, note the outputs:
- `api_url` — paste this into `frontend/frontend/src/App.js` as `API_URL`
- `cloudfront_url` — your CloudFront distribution URL

### 3. Build the frontend

```bash
cd frontend/frontend
npm install
npm run build
```

### 4. Deploy frontend to S3

```bash
# Backup current S3 contents to archive/YYYY-MM-DD/ before deploying
aws s3 sync s3://wordsprout-ui s3://wordsprout-ui/archive/$(date +%Y-%m-%d) \
  --exclude "archive/*"

# Deploy new build (archive folder is preserved)
aws s3 sync build/ s3://wordsprout-ui --delete \
  --exclude "archive/*"
```

### 5. Package and deploy the Lambda function

```bash
cd lambda
zip lambda.zip handler.py
aws lambda create-function \
  --function-name wordsprout_lambda \
  --runtime python3.11 \
  --handler handler.lambda_handler \
  --zip-file fileb://lambda.zip \
  --role <LAMBDA_ROLE_ARN> \
  --timeout 30 \
  --memory-size 256
```

> If the function already exists, use update instead (see Redeployment section below).

### 6. Invalidate CloudFront cache

```bash
aws cloudfront create-invalidation \
  --distribution-id <DISTRIBUTION_ID> \
  --paths '/*'
```

### 7. Create the first user

```bash
python3 user_manager.py add <username> <password> "<Full Name>"
```

---

## 🔄 Redeployment (Day-to-Day)

### Update Lambda function

```bash
cd lambda
zip lambda.zip handler.py
aws lambda update-function-code \
  --function-name wordsprout_lambda \
  --zip-file fileb://lambda.zip
```

### Update frontend

```bash
cd frontend/frontend
npm run build

# Backup current S3 contents to archive/YYYY-MM-DD/ before deploying
aws s3 sync s3://wordsprout-ui s3://wordsprout-ui/archive/$(date +%Y-%m-%d) \
  --exclude "archive/*"

# Deploy new build (archive folder is preserved)
aws s3 sync build/ s3://wordsprout-ui --delete \
  --exclude "archive/*"

aws cloudfront create-invalidation \
  --distribution-id <DISTRIBUTION_ID> \
  --paths '/*'
```

### Update infrastructure

```bash
cd terraform
terraform plan
terraform apply
```

---

## 👥 User Management

Users are managed via the `user_manager.py` CLI script. Passwords are stored as SHA-256 hashes in DynamoDB.

### Add a user

```bash
python3 user_manager.py add <username> <password> "<Full Name>"
```

### List all users

```bash
python3 user_manager.py list
```

---

## 📡 API Reference

Base URL: `https://<api-gateway-id>.execute-api.ap-southeast-1.amazonaws.com`

### POST /login

```json
{ "username": "alice", "password": "secret123" }
```

Response:
```json
{
  "success": true,
  "user_id": "<uuid>",
  "username": "alice",
  "name": "Alice Smith",
  "total_words_learned": 10
}
```

### GET /

Returns today's 5 vocabulary words (SGT date).

```json
[
  { "word": "BRAVE", "meaning": "Having courage", "example": "She was brave." }
]
```

### GET /progress?user_id=`<uuid>`

Returns all learned words grouped by date and total count.

### POST /progress

```json
{
  "user_id": "<uuid>",
  "learned_words": [...],
  "total_count": 15
}
```

---

## 🗄️ DynamoDB Tables

| Table | Partition Key | Sort Key | Description |
|---|---|---|---|
| `wordsprout_users` | `username` | — | User accounts + hashed passwords |
| `wordsprout_words` | `date` (SGT) | — | Daily AI-generated words |
| `wordsprout_progress` | `user_id` | `date` | Per-user learned words per day |

---

## ⏰ Daily Word Generation

EventBridge triggers Lambda at **12:00 AM SGT** (`cron(1 16 * * ? *)` in UTC).

The Lambda:
1. Checks if words already exist for today's SGT date in `wordsprout_words`
2. If not, fetches the last 30 days of words from DynamoDB to build an exclude list
3. Calls AWS Bedrock (Claude AI) with the exclude list to generate 5 unique new words
4. If Bedrock returns any duplicates, retries once with an expanded exclude list
5. Saves the new words to DynamoDB under today's SGT date

---

## 🔧 Troubleshooting

### Check Lambda logs

```bash
aws logs tail /aws/lambda/wordsprout_lambda --follow
```

### Test the API

```bash
# Get today's words
curl https://<api-url>/

# Test login
curl -X POST https://<api-url>/login \
  -H "Content-Type: application/json" \
  -d '{"username": "alice", "password": "secret123"}'
```

### Check S3 contents

```bash
aws s3 ls s3://wordsprout-ui/ --recursive
```

### Check DynamoDB tables

```bash
aws dynamodb list-tables --region ap-southeast-1
aws dynamodb scan --table-name wordsprout_words --region ap-southeast-1
```

### Check infrastructure state

```bash
cd terraform && terraform show
aws lambda get-function --function-name wordsprout_lambda
aws cloudfront list-distributions
```

---

## 🔒 Security Notes

- Passwords are hashed with SHA-256 (suitable for POC — upgrade to bcrypt for production)
- IAM roles follow least-privilege (DynamoDB, Bedrock, CloudWatch Logs only)
- All traffic is HTTPS via CloudFront + ACM
- DynamoDB data is encrypted at rest
- `terraform.tfstate` is **never committed** — contains sensitive resource IDs

---

## 🌐 Access Points

| | URL |
|---|---|
| Website | https://wordsprout.satyajitlembhe.com |
| API | https://mxwn0n9gqf.execute-api.ap-southeast-1.amazonaws.com |
| CloudFront | https://dlqcbg2d51etj.cloudfront.net |

---

**Built with ❤️ for young learners to grow their vocabulary! 🌱**
