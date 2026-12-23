# NEXUS monitoring with n8n

![Original n8n canvas showing the healthy path stopping before Gmail](canvas.webp)

The screenshot shows a healthy run. The green line stops at the false output of **If1**, so Gmail receives no item. During a separate manual test, the original workflow delivered an alert. The JSON here is a **reconstruction** of that local workflow from its canvas and settings. The controller logic is a minimal replacement. The webhook is a separate example.

## Scheduled alerts

1. Import [health-alert.json](health-alert.json) into n8n. Keep it unpublished during testing.
2. The HTTP node checks `http://host.docker.internal:8000/health` from Docker Desktop. Change the host if necessary. This checks API availability only.
3. In **Send a message**, choose your own Gmail OAuth credential and replace the reserved invalid address with your test inbox. Keep credentials in n8n. Never put a client secret or token in the workflow JSON.
4. Run manually with NEXUS healthy. Verify that Gmail is skipped. To test an alert, temporarily change the **If** comparison to `simulate-failure` and run once. This sends one real email to the configured address. Restore `healthy` and retest before publishing.
5. Publish only if you want checks every five minutes. Both an HTTP error and a non-healthy response trigger alerts. Every failed check can send an email. Add rate limiting before using this for a shared inbox.

## On-demand check

Import [health-webhook.json](health-webhook.json) separately. Create a **Header Auth** credential in n8n with a private random value and bind it to **Check now**. Keep the endpoint private. For a local test, select **Listen for test event** and POST to the test URL shown in the node with that header. No body is needed. The workflow ignores request fields and calls only the configured NEXUS health URL. It returns a JSON item with `service` and `healthy`. No mail is sent.

## Offline verification

Run `node test.cjs` here. This checks connections, branch destinations and both JavaScript nodes with sample input. It does not run n8n, authenticate to Gmail or send mail.
