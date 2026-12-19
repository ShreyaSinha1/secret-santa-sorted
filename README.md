# secret-santa-sorted

# ❄️ Secret Santa, Sorted

**Constraint-aware gift exchange & zero-knowledge dropout recovery built on AWS.**

Secret Santa, Sorted organizes gift exchanges that respect exclusion rules (such as couples, roommates, or previous pairings) while protecting participant anonymity—even when someone drops out mid-event.

---

## ✨ Features

* **Constraint-Aware Matching:** Uses a backtracking derangement algorithm to exclude blocked giver–receiver pairs while guaranteeing a valid closed-loop assignment.
* **Private Token-Based Reveals:** Generates unique secret tokens per participant so only the recipient knows their assigned match.
* **Private Wishlists:** Lets participants save gift ideas tied to their secret token, visible only to their assigned Secret Santa.
* **Zero-Knowledge Dropout Recovery:** Re-routes the directed gift graph (`giver_to_dropout → receiver_from_dropout`) in O(1) time if a participant drops out—without reshuffling or exposing unrelated pairings.

---

## 🏗️ AWS Serverless Architecture

* **AWS SAM (`template.yaml`):** Infrastructure-as-Code defining the API, Lambda function, IAM policies, and DynamoDB table.
* **Amazon API Gateway (`AWS::Serverless::HttpApi`):** Exposes CORS-enabled REST endpoints (`/groups`, `/reveal/{groupId}/{token}`, `/wishlist`, `/dropout`).
* **AWS Lambda (`SecretSantaFunction`):** Python 3.12 serverless backend handling constraint solving, token verification, wishlists, and graph re-routing.
* **Amazon DynamoDB (`SecretSantaGroups`):** Serverless NoSQL store persisting group state, exclusion lists, secret tokens, and wishlists.

---

## 📁 Project Structure

```text
secret-santa-sorted/
├── backend/
│   ├── app.py              # Python 3.12 Lambda handler & constraint solver
│   └── template.yaml       # AWS SAM infrastructure template
├── frontend/
│   └── index.html          # Single-page web client
└── README.md
```

---

## 🛠️ Prerequisites

* [AWS SAM CLI](https://amazon.com)
* [Docker Desktop](https://docker.com) (for local Lambda & DynamoDB emulation)
* [Python 3.12](https://python.org) with `boto3` (`pip install boto3`)
* [AWS CLI](https://amazon.com) (required only if deploying to AWS Cloud)

---

## 💻 Running Locally (100% Free with Docker + AWS SAM)

### 1. Start DynamoDB Local on a Shared Docker Network
Create a Docker network and run Amazon's free DynamoDB Local container:

```bash
docker network create sam-net
docker run -d --name dynamodb-local --network sam-net -p 8000:8000 amazon/dynamodb-local
```

### 2. Create the Local DynamoDB Table
Run this Python one-liner to create the `SecretSantaTable` inside DynamoDB Local:

```bash
python -c "import boto3; db = boto3.resource('dynamodb', endpoint_url='http://localhost:8000', region_name='ap-south-1', aws_access_key_id='local', aws_secret_access_key='local'); db.create_table(TableName='SecretSantaTable', KeySchema=[{'AttributeName':'groupId','KeyType':'HASH'}], AttributeDefinitions=[{'AttributeName':'groupId','AttributeType':'S'}], BillingMode='PAY_PER_REQUEST'); print('Table created!')"
```
*(On Windows, replace `python` with `py`.)*

### 3. Build & Start the SAM Local Backend API
From the `backend` folder, build the function and start the local API Gateway on port `3000`:

```bash
cd backend
sam build
sam local start-api --port 3000 --docker-network sam-net
```

### 4. Start the Frontend
Open a second terminal in the `frontend` folder and serve `index.html` on port `8080`:

```bash
cd frontend
python -m http.server 8080
```
*(On Windows, use `py -m http.server 8080`.)*

### 5. Open & Test
1. Open **`http://localhost:8080`** in your browser.
2. Confirm **Backend API URL** is set to `http://127.0.0.1:3000`.
3. Create a group with off-limits pairs, reveal matches using private tokens, save a wishlist, and test late dropout re-routing.

---

## ☁️ Deploying to AWS Cloud

### 1. Deploy the Backend Stack
From the `backend` directory, run a guided SAM deployment:

```bash
cd backend
sam build
sam deploy --guided
```
Follow the prompts (`Stack Name: secret-santa-sorted`, `Region: ap-south-1`, confirm IAM role creation `Y`). Once complete, copy the **`ApiEndpoint`** output URL (e.g., `https://amazonaws.com`).

### 2. Connect the Frontend
1. Open `frontend/index.html` (or deploy it via **AWS Amplify** / **Amazon S3**).
2. Paste your live **`ApiEndpoint`** URL into the **Backend API URL** input field at the top of the page.

---

## 🔌 API Reference

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/groups` | Creates a gift exchange, solves constraints, and generates private tokens |
| `GET` | `/reveal/{groupId}/{token}` | Returns the participant's assigned match and receiver's wishlist |
| `POST` | `/wishlist` | Saves or updates a participant's private gift wishlist |
| `POST` | `/dropout` | Removes a dropped-out participant and re-routes their giver/receiver edge |
