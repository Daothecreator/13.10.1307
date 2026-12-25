const BRIDGE_URL = "https://your-tunnel-endpoint.example"; // e.g., cloudflared tunnel -> 127.0.0.1:5055
const EDAM_WS_SECRET = PropertiesService.getScriptProperties().getProperty("EDAM_WS_SECRET");

function computeHmacHex_(payloadStr) {
  const rawSig = Utilities.computeHmacSha256Signature(payloadStr, EDAM_WS_SECRET);
  return rawSig.map(b => ("0" + (b & 0xFF).toString(16)).slice(-2)).join("");
}

function triggerEdamSynthesisFromDoc(docId, modelName, profile = "fast") {
  const specText = DocumentApp.openById(docId).getBody().getText();
  const payload = JSON.stringify({ name: modelName, spec: specText, profile: profile });
  const hexSig = computeHmacHex_(payload);

  const response = UrlFetchApp.fetch(`${BRIDGE_URL}/edam/synth`, {
    method: "post",
    contentType: "application/json",
    headers: {
      "X-Edam-Signature": hexSig,
      "X-IGWEL-Domain-Scope": "EDAM_Synthesis"
    },
    payload: payload,
    muteHttpExceptions: true
  });

  const headers = response.getAllHeaders();
  const result = JSON.parse(response.getContentText());
  const logBody = [
    `WORM Chain Hash: ${headers["X-Worm-Chain-Hash"] || "N/A"}`,
    `Ed25519 Receipt: ${headers["X-FLA-Ed25519-Signature"] || "N/A"}`,
    "--- STDOUT ---",
    result.stdout || "",
    "--- STDERR ---",
    result.stderr || ""
  ].join("\n");

  DriveApp.createFile(`${modelName}_edam_build.log`, logBody);
  return result;
}

function invokeSovereignMcpTool(toolName, argsObj, domainScope = "EDAM_Synthesis,RealWorldAPIs,Connectivity") {
  const payload = JSON.stringify({
    jsonrpc: "2.0",
    id: Date.now(),
    method: "tools/call",
    params: { name: toolName, arguments: argsObj || {} }
  });
  const hexSig = computeHmacHex_(payload);

  const response = UrlFetchApp.fetch(`${BRIDGE_URL}/mcp`, {
    method: "post",
    contentType: "application/json",
    headers: {
      "X-Edam-Signature": hexSig,
      "X-IGWEL-Domain-Scope": domainScope
    },
    payload: payload,
    muteHttpExceptions: true
  });

  return JSON.parse(response.getContentText());
}
