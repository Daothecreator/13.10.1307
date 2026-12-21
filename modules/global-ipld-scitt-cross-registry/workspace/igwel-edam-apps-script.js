/**
 * Google Workspace Apps Script Connector: IGWEL DV/STRAP1 x EDAM Studio Bridge
 * Required Script Properties:
 *   - EDAM_BRIDGE_URL           (HTTPS tunnel -> 127.0.0.1:5055)
 *   - EDAM_WS_SECRET            (32-byte hex HMAC-SHA256 secret)
 *   - IGWEL_STRAPSO_GRANT_JSON  (Pre-signed STRAPSO / TPI Ed25519 grant envelope)
 */
function triggerIgwelEdamSynthesisFromDoc(docId, modelName, profile, strapsoGrantJson) {
  const props = PropertiesService.getScriptProperties();
  const bridgeUrl = props.getProperty("EDAM_BRIDGE_URL");
  const wsSecret = props.getProperty("EDAM_WS_SECRET");
  if (!bridgeUrl || !wsSecret) {
    throw new Error("Missing EDAM_BRIDGE_URL or EDAM_WS_SECRET in Script Properties");
  }

  const specText = DocumentApp.openById(docId).getBody().getText();
  const payload = JSON.stringify({
    name: modelName,
    spec: specText,
    profile: profile || "fast"
  });

  const rawSig = Utilities.computeHmacSha256Signature(payload, wsSecret);
  const hexSig = rawSig.map(function (b) {
    return ("0" + (b & 0xFF).toString(16)).slice(-2);
  }).join("");

  const grantHeader = strapsoGrantJson || props.getProperty("IGWEL_STRAPSO_GRANT_JSON");
  if (!grantHeader) {
    throw new Error("Missing X-IGWEL-STRAPSO-Grant payload");
  }

  const response = UrlFetchApp.fetch(bridgeUrl, {
    method: "post",
    contentType: "application/json",
    headers: {
      "X-Edam-Signature": hexSig,
      "X-IGWEL-STRAPSO-Grant": grantHeader
    },
    payload: payload,
    muteHttpExceptions: true
  });

  const respHeaders = response.getAllHeaders();
  const wormChainHash = respHeaders["X-IGWEL-WORM-Chain-Hash"] || respHeaders["x-igwel-worm-chain-hash"] || "MISSING";
  const wormReceipt = respHeaders["X-IGWEL-Ed25519-Receipt"] || respHeaders["x-igwel-ed25519-receipt"] || "MISSING";
  const result = JSON.parse(response.getContentText());

  const logContent = [
    "HTTP Status: " + response.getResponseCode(),
    "X-IGWEL-WORM-Chain-Hash: " + wormChainHash,
    "X-IGWEL-Ed25519-Receipt: " + wormReceipt,
    "--- STDOUT ---",
    result.stdout || "",
    "--- STDERR ---",
    result.stderr || result.error || ""
  ].join("\n");

  DriveApp.createFile(modelName + "_igwel_edam_build.log", logContent);
  return {
    http_status: response.getResponseCode(),
    worm_chain_hash: wormChainHash,
    worm_receipt: wormReceipt,
    body: result
  };
}
