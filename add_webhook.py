import json

# Read the original workflow
with open('seed/workflows/01-job-discovery.json', 'r') as f:
    workflow = json.load(f)

# Add webhook trigger node
webhook_node = {
    "parameters": {
        "httpMethod": "POST",
        "path": "trigger-discovery",
        "responseMode": "onReceived",
        "options": {}
    },
    "id": "webhook-trigger",
    "name": "Webhook Trigger",
    "type": "n8n-nodes-base.webhook",
    "typeVersion": 2,
    "position": [0, -160],
    "webhookId": "trigger-discovery"
}

# Insert webhook node after Schedule node (index 1)
workflow['nodes'].insert(1, webhook_node)

# Add webhook trigger to connections
workflow['connections']['Webhook Trigger'] = {
    "main": [[{"node": "Get profile", "type": "main", "index": 0}]]
}

with open('seed/workflows/01-job-discovery.json', 'w') as f:
    json.dump(workflow, f, indent=2)
print('Written successfully')