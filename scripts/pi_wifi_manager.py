import time
import subprocess
import threading
import logging
import json
import os
import serial
from flask import Flask, request, jsonify

# --- CONFIGURATION ---
HOTSPOT_IFACE = "wlan0"
CLIENT_IFACE = "wlan1"
HOTSPOT_SSID = "IPESTCONTROL"
PORTAL_PORT = 8080
SERIAL_PORT = '/dev/ttyUSB0'
BAUD_RATE = 115200

# Global State Variables
CURRENT_STATE = "idle"
LAST_ERROR = None
TARGET_SSID = None

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(message)s')
logger = logging. getLogger(__name__)

# Suppress Flask and Werkzeug logging except errors
log = logging.getLogger('werkzeug')
log.setLevel(logging.ERROR)

app = Flask(__name__)

# --- ENHANCED MODERN UI WITH SEPARATED CURRENT CONNECTION ---
HTML_PAGE = """
<!DOCTYPE html><html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>IPESTCONTROL Setup</title>
<style>
 :root {
  --primary: #00B4A6;
  --primary-dark: #008F84;
  --secondary: #6366F1;
  --secondary-dark: #4F46E5;
  --success: #10B981;
  --warning: #F59E0B;
  --danger: #EF4444;
  --bg-gradient-start: #E0F2FE;
  --bg-gradient-mid: #F8FAFC;
  --bg-gradient-end: #EDE9FE;
  --surface: #FFFFFF;
  --surface-hover: #F8FAFC;
  --text-primary: #0F172A;
  --text-secondary: #334155;
  --text-muted: #64748B;
  --border: #E2E8F0;
  --shadow-sm: 0 1px 3px rgba(0,0,0,0.06);
  --shadow-md: 0 4px 12px rgba(99,102,241,0.08);
  --shadow-lg: 0 10px 30px rgba(99,102,241,0.12);
  --focus-ring: 0 0 0 3px rgba(99,102,241,0.25);
 }

 * { box-sizing: border-box; margin: 0; padding: 0; }

 body {
   font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
   background: radial-gradient(1200px 600px at 10% 10%, var(--bg-gradient-start), transparent 40%),
               radial-gradient(1200px 600px at 90% 10%, var(--bg-gradient-end), transparent 40%),
               linear-gradient(135deg, var(--bg-gradient-mid), var(--bg-gradient-mid));
   background-attachment: fixed;
   color: var(--text-primary);
   padding: 20px;
   min-height: 100vh;
   line-height: 1.6;
 }

 .container { 
   max-width: 560px; 
   margin: 0 auto;
   animation: fadeIn 0.3s ease-out;
 }

 @keyframes fadeIn {
   from { opacity: 0; transform: translateY(6px); }
   to { opacity: 1; transform: translateY(0); }
 }

 .header {
   text-align: center;
   margin-bottom: 28px;
 }

 .logo {
   width: 80px;
   height: 80px;
   margin: 0 auto 16px;
   background: linear-gradient(135deg, var(--primary) 0%, var(--secondary) 100%);
   border-radius: 22px;
   display: flex;
   align-items: center;
   justify-content: center;
   font-size: 38px;
   box-shadow: var(--shadow-lg);
   animation: pulse 2.2s ease-in-out infinite;
 }

 @keyframes pulse {
   0%, 100% { transform: scale(1); }
   50% { transform: scale(1.04); }
 }

 .header h1 {
   font-size: 28px;
   font-weight: 800;
   letter-spacing: -0.4px;
   margin-bottom: 4px;
   background: linear-gradient(90deg, var(--primary) 0%, var(--secondary) 100%);
   -webkit-background-clip: text;
   -webkit-text-fill-color: transparent;
   background-clip: text;
 }

 .header p {
   color: var(--text-secondary);
   font-size: 14px;
   font-weight: 600;
 }

 .card {
   background: var(--surface);
   border-radius: 18px;
   box-shadow: var(--shadow-md);
   padding: 20px;
   margin-bottom: 16px;
   border: 1px solid rgba(255,255,255,0.7);
   transition: transform 0.18s, box-shadow 0.18s, border-color 0.18s;
 }

 .card:hover {
   transform: translateY(-1px);
   box-shadow: var(--shadow-lg);
   border-color: var(--border);
 }

 .card-title {
   font-size: 15px;
   font-weight: 800;
   color: var(--text-primary);
   margin-bottom: 16px;
   display: flex;
   align-items: center;
   gap: 10px;
   text-transform: uppercase;
   letter-spacing: 0.6px;
 }

 .card-title::before {
   content: '';
   width: 4px;
   height: 18px;
   background: linear-gradient(180deg, var(--primary) 0%, var(--secondary) 100%);
   border-radius: 2px;
 }

 /* Status Box */
 .status-box {
   padding: 16px;
   border-radius: 14px;
   margin-bottom: 12px;
   text-align: left;
   font-weight: 600;
   display: none;
   font-size: 14px;
   border: 2px solid;
   box-shadow: var(--shadow-sm);
 }

 .status-box.info {
   background: linear-gradient(135deg, rgba(99,102,241,0.08) 0%, rgba(0,180,166,0.08) 100%);
   color: var(--secondary);
   border-color: var(--secondary);
 }

 .status-box.success {
   background: linear-gradient(135deg, rgba(16,185,129,0.08) 0%, rgba(0,180,166,0.08) 100%);
   color: var(--success);
   border-color: var(--success);
 }

 .status-box.error {
   background: linear-gradient(135deg, rgba(239,68,68,0.08) 0%, rgba(245,158,11,0.08) 100%);
   color: var(--danger);
   border-color: var(--danger);
 }

 /* Badges */
 .badge {
   padding: 6px 12px;
   border-radius: 999px;
   font-size: 12px;
   font-weight: 800;
   display: inline-flex;
   align-items: center;
   gap: 6px;
   text-transform: uppercase;
   letter-spacing: 0.4px;
   border: 1px solid transparent;
 }

 .badge::before {
   content: '';
   width: 6px;
   height: 6px;
   border-radius: 50%;
   animation: pulse-dot 2s ease-in-out infinite;
 }

 @keyframes pulse-dot {
   0%, 100% { opacity: 1; }
   50% { opacity: 0.6; }
 }

 .badge-ok {
   background: rgba(16,185,129,0.12);
   color: var(--success);
   border-color: rgba(16,185,129,0.25);
 }

 .badge-ok::before { background: var(--success); }

 .badge-warn {
   background: rgba(245,158,11,0.12);
   color: var(--warning);
   border-color: rgba(245,158,11,0.25);
 }

 .badge-warn::before { background: var(--warning); }

 .badge-err {
   background: rgba(239,68,68,0.12);
   color: var(--danger);
   border-color: rgba(239,68,68,0.25);
 }

 .badge-err::before { background: var(--danger); }

 /* Status Grid */
 .status-grid {
   display: grid;
   gap: 10px;
 }

 .status-item {
   display: flex;
   justify-content: space-between;
   align-items: center;
   padding: 12px;
   background: var(--surface-hover);
   border-radius: 12px;
   border: 1px solid var(--border);
   transition: all 0.18s;
 }

 .status-item:hover {
   background: white;
   border-color: var(--primary);
   box-shadow: var(--shadow-sm);
 }

 .status-label {
   display: flex;
   align-items: center;
   gap: 10px;
   font-weight: 700;
   color: var(--text-primary);
   font-size: 14px;
 }

 .status-icon {
   font-size: 20px;
 }

 /* Connection Body */
 .connection-body {
   display: flex;
   flex-direction: column;
   gap: 10px;
 }

 .connection-row {
   display: flex;
   align-items: center;
   gap: 12px;
   padding: 12px;
   background: var(--surface-hover);
   border-radius: 12px;
   border: 1px solid var(--border);
 }

 .connection-row-icon {
   font-size: 18px;
   min-width: 22px;
   text-align: center;
 }

 .connection-row-content { flex: 1; }

 .connection-row-label {
   font-size: 11px;
   text-transform: uppercase;
   letter-spacing: 0.5px;
   color: var(--text-muted);
   font-weight: 800;
   margin-bottom: 4px;
 }

 .connection-row-value {
   font-size: 15px;
   font-weight: 700;
   color: var(--text-primary);
   font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace;
 }

 /* Offline State */
 .offline-state {
   text-align: center;
   padding: 24px 16px;
   color: var(--text-muted);
 }

 .offline-icon {
   font-size: 42px;
   margin-bottom: 8px;
   opacity: 0.6;
 }

 .offline-text {
   font-size: 14px;
   font-weight: 700;
   color: var(--text-secondary);
 }

 /* Buttons */
 .btn {
   width: 100%;
   padding: 14px;
   border: none;
   border-radius: 14px;
   font-weight: 800;
   font-size: 14px;
   cursor: pointer;
   transition: all 0.18s;
   text-transform: uppercase;
   letter-spacing: 0.5px;
   display: inline-flex;
   align-items: center;
   justify-content: center;
   gap: 8px;
   position: relative;
 }

 .btn:focus-visible { outline: none; box-shadow: var(--focus-ring); }

 .btn:active { transform: translateY(1px) scale(0.99); }

 .btn-primary {
   background: linear-gradient(135deg, var(--primary) 0%, var(--secondary) 100%);
   color: white;
   box-shadow: 0 4px 14px rgba(99,102,241,0.28);
   margin-top: 8px;
 }

 .btn-primary:hover {
   box-shadow: 0 6px 20px rgba(99,102,241,0.35);
   transform: translateY(-1px);
 }

 .btn-secondary {
   background: var(--surface);
   color: var(--text-primary);
   border: 2px solid var(--border);
 }

 .btn-secondary:hover {
   background: var(--surface-hover);
   border-color: var(--primary);
 }

 .btn-danger {
   background: rgba(239,68,68,0.08);
   color: var(--danger);
   width: auto;
   padding: 8px 12px;
   font-size: 12px;
   border-radius: 10px;
   border: 1px solid rgba(239,68,68,0.25);
   text-transform: none;
   letter-spacing: 0;
 }

 .btn-danger:hover {
   background: var(--danger);
   color: white;
 }

 .btn:disabled {
   background: var(--border);
   color: var(--text-muted);
   cursor: not-allowed;
   box-shadow: none;
   opacity: 0.7;
 }

 /* Form Elements */
 .form-group { margin-bottom: 16px; }

 label {
   display: block;
   font-size: 12px;
   font-weight: 800;
   color: var(--text-secondary);
   margin-bottom: 6px;
   text-transform: uppercase;
   letter-spacing: 0.5px;
 }

 input {
   width: 100%;
   padding: 14px;
   border: 2px solid var(--border);
   border-radius: 12px;
   font-size: 15px;
   background: var(--surface-hover);
   color: var(--text-primary);
   transition: all 0.18s;
   font-weight: 600;
 }

 input:focus {
   outline: none;
   border-color: var(--primary);
   background: white;
   box-shadow: var(--focus-ring);
 }

 .password-wrapper { position: relative; }

 .password-toggle {
   position: absolute;
   right: 10px;
   top: 50%;
   transform: translateY(-50%);
   cursor: pointer;
   font-size: 18px;
   background: none;
   border: none;
   color: var(--text-muted);
   transition: color 0.18s;
   padding: 4px;
   border-radius: 8px;
 }

 .password-toggle:hover { color: var(--primary); }
 .password-toggle:focus-visible { outline: none; box-shadow: var(--focus-ring); }

 /* Lists */
 .list-container { min-height: 40px; }

 .list-empty {
   text-align: center;
   padding: 18px;
   color: var(--text-muted);
   font-size: 13px;
 }

 .list-item {
   padding: 12px;
   border-bottom: 1px solid var(--border);
   display: flex;
   justify-content: space-between;
   align-items: center;
   transition: background 0.18s;
   border-radius: 10px;
   margin-bottom: 4px;
 }

 .list-item:hover { background: var(--surface-hover); }
 .list-item:last-child { border-bottom: none; }

 .list-item-text {
   font-weight: 700;
   color: var(--text-primary);
   display: flex;
   align-items: center;
   gap: 8px;
   font-size: 14px;
 }

 /* Scan List */
 .scan-container {
   max-height: 240px;
   overflow-y: auto;
   margin-top: 12px;
   border: 2px solid var(--border);
   border-radius: 12px;
   display: none;
   background: white;
 }

 .scan-container::-webkit-scrollbar { width: 10px; }
 .scan-container::-webkit-scrollbar-track {
   background: var(--surface-hover);
   border-radius: 6px;
 }
 .scan-container::-webkit-scrollbar-thumb {
   background: var(--secondary);
   border-radius: 6px;
   border: 2px solid var(--surface-hover);
 }

 .scan-item {
   padding: 12px 14px;
   border-bottom: 1px solid var(--border);
   cursor: pointer;
   transition: all 0.18s;
   display: flex;
   align-items: center;
   gap: 10px;
 }

 .scan-item:hover {
   background: linear-gradient(90deg, rgba(0,180,166,0.08) 0%, rgba(99,102,241,0.08) 100%);
   padding-left: 18px;
 }

 .scan-item:last-child { border-bottom: none; }

 .signal-icon { font-size: 16px; }

 /* Spinner */
 .spinner {
   border: 3px solid rgba(99,102,241,0.15);
   border-top: 3px solid var(--primary);
   border-radius: 50%;
   width: 28px;
   height: 28px;
   animation: spin 0.8s linear infinite;
   margin: 12px auto;
 }

 @keyframes spin {
   0% { transform: rotate(0deg); }
   100% { transform: rotate(360deg); }
 }

 /* Loading state */
 .loading {
   display: flex;
   flex-direction: column;
   align-items: center;
   padding: 20px;
   gap: 10px;
 }

 .loading-text {
   color: var(--text-secondary);
   font-weight: 700;
   font-size: 13px;
 }

 /* Reduced motion */
 @media (prefers-reduced-motion: reduce) {
   * { animation: none !important; transition: none !important; }
 }

 /* Responsive */
 @media (max-width: 520px) {
   body { padding: 12px; }
   .card { padding: 18px; border-radius: 16px; }
   .header { margin-bottom: 20px; }
   .logo { width: 68px; height: 68px; font-size: 32px; }
   .header h1 { font-size: 24px; }
 }
</style>
</head>
<body>
<div class="container" aria-live="polite">
  <div class="header">
    <div class="logo" aria-hidden="true">🐀</div>
    <h1>IPESTCONTROL</h1>
    <p>Wi‑Fi Configuration Portal</p>
  </div>

  <div id="statusBox" class="status-box" role="status" aria-live="polite"></div>

  <div class="card" aria-labelledby="system-status-title">
    <div id="system-status-title" class="card-title">System Status</div>
    <div class="status-grid">
      <div class="status-item">
        <div class="status-label">
          <span class="status-icon" aria-hidden="true">📱</span>
          <span>Hotspot (wlan0)</span>
        </div>
        <span id="hsStatus" class="badge badge-ok" aria-label="Hotspot status">Active</span>
      </div>
      <div class="status-item">
        <div class="status-label">
          <span class="status-icon" aria-hidden="true">🌐</span>
          <span>Internet (wlan1)</span>
        </div>
        <span id="clientBadge" class="badge badge-warn" aria-label="Client internet status">Checking</span>
      </div>
    </div>
  </div>

  <div class="card" aria-labelledby="active-conn-title">
    <div id="active-conn-title" class="card-title">Active Internet Connection</div>
    <div id="currentConnection">
      <div class="offline-state">
        <div class="offline-icon" aria-hidden="true">📡</div>
        <div class="offline-text">Not connected to internet</div>
      </div>
    </div>
  </div>

  <div class="card" aria-labelledby="saved-networks-title">
    <div id="saved-networks-title" class="card-title">Saved Networks</div>
    <div id="savedList" class="list-container">
      <div class="loading">
        <div class="spinner" aria-hidden="true"></div>
        <div class="loading-text">Loading networks...</div>
      </div>
    </div>
  </div>

  <div class="card" aria-labelledby="connect-title">
    <div id="connect-title" class="card-title">Connect to Wi‑Fi</div>
    <div style="display:flex; gap:10px; align-items:center; justify-content:space-between; margin-bottom:8px;">
      <button class="btn btn-secondary" onclick="scanNetworks()" id="scanBtn" aria-label="Scan available networks">
        <span aria-hidden="true">🔄</span>
        <span>Scan Networks</span>
      </button>
      <small id="adapterHint" style="color:var(--text-muted); font-weight:700;">Using USB Wi‑Fi (wlan1)</small>
    </div>

    <div id="scanList" class="scan-container" role="listbox" aria-label="Available networks"></div>

    <form id="connectForm" aria-label="Connect form">
      <div class="form-group">
        <label for="ssid">Network Name (SSID)</label>
        <input type="text" id="ssid" placeholder="Select from list or type manually" required autocomplete="off" inputmode="text">
      </div>
      <div class="form-group">
        <label for="password">Password</label>
        <div class="password-wrapper">
          <input type="password" id="password" placeholder="Enter Wi‑Fi password" autocomplete="off" aria-describedby="passHelp">
          <button type="button" class="password-toggle" onclick="togglePass()" aria-label="Toggle password visibility" title="Toggle password">
            <span id="eyeIcon" aria-hidden="true">👁️</span>
          </button>
        </div>
        <small id="passHelp" style="color:var(--text-muted); display:block; margin-top:6px;">Leave empty for open networks</small>
      </div>
      <button type="submit" class="btn btn-primary" id="btnConnect" aria-label="Connect to selected network">
        <span aria-hidden="true">🚀</span>
        <span>Connect</span>
      </button>
    </form>
  </div>
</div>

<script>
 function showStatus(msg, type) {
   const box = document.getElementById('statusBox');
   box.style.display = 'block';
   box.className = 'status-box ' + type;
   box.innerHTML = msg;
 }

 function hideStatus() {
   const box = document.getElementById('statusBox');
   box.style.display = 'none';
   box.className = 'status-box';
   box.innerHTML = '';
 }

 function togglePass() {
   const input = document.getElementById('password');
   const icon = document.getElementById('eyeIcon');
   if (input.type === 'password') {
     input.type = 'text';
     icon.textContent = '🙈';
   } else {
     input.type = 'password';
     icon.textContent = '👁️';
   }
   input.focus();
 }

 async function fetchStatus() {
   try {
     const res = await fetch('/status');
     const data = await res.json();

     const badge = document.getElementById('clientBadge');
     const currentConn = document.getElementById('currentConnection');

     if (data.client_ip && data.client_connection) {
       badge.textContent = 'Online';
       badge.className = 'badge badge-ok';

       currentConn.innerHTML = `
         <div class="connection-body">
           <div class="connection-row">
             <div class="connection-row-icon" aria-hidden="true">📡</div>
             <div class="connection-row-content">
               <div class="connection-row-label">Network Name</div>
               <div class="connection-row-value">${data.client_connection}</div>
             </div>
           </div>
           <div class="connection-row">
             <div class="connection-row-icon" aria-hidden="true">🌐</div>
             <div class="connection-row-content">
               <div class="connection-row-label">IP Address</div>
               <div class="connection-row-value">${data.client_ip}</div>
             </div>
           </div>
         </div>
       `;
     } else {
       badge.textContent = 'Offline';
       badge.className = 'badge badge-warn';
       currentConn.innerHTML = `
         <div class="offline-state">
           <div class="offline-icon" aria-hidden="true">📡</div>
           <div class="offline-text">Not connected to internet</div>
         </div>
       `;
     }

     const btn = document.getElementById('btnConnect');

     if (data.state === 'connecting') {
       showStatus('<div class="spinner"></div><div style="margin-top:10px">Connecting to <strong>' + (data.target || '') + '</strong>...</div>', 'info');
       btn.disabled = true;
       btn.innerHTML = '<span aria-hidden="true">⏳</span><span>Connecting...</span>';
     } else if (data.state === 'success') {
       showStatus('<div style="font-size:22px;margin-bottom:6px">✅</div>Successfully connected to <strong>' + (data.target || '') + '</strong>!', 'success');
       btn.disabled = false;
       btn.innerHTML = '<span aria-hidden="true">🚀</span><span>Connect</span>';
       setTimeout(hideStatus, 4000);
     } else if (data.state === 'failed') {
       const errMsg = data.error || 'Unknown error occurred';
       showStatus('<div style="font-size:22px;margin-bottom:6px">❌</div><strong>Connection Failed</strong><br>' + errMsg, 'error');
       btn.disabled = false;
       btn.innerHTML = '<span aria-hidden="true">🚀</span><span>Connect</span>';
     } else {
       btn.disabled = false;
       btn.innerHTML = '<span aria-hidden="true">🚀</span><span>Connect</span>';
     }

     const list = document.getElementById('savedList');
     list.innerHTML = '';

     const savedNetworks = (data.saved || []).filter(ssid => 
       ssid !== data.client_connection && ssid !== 'IPESTCONTROL' && ssid !== 'Hotspot'
     );

     if (savedNetworks.length === 0) {
       list.innerHTML = '<div class="list-empty">No other saved networks<br><small>Connect to more networks to see them here</small></div>';
     } else {
       savedNetworks.forEach(ssid => {
         const div = document.createElement('div');
         div.className = 'list-item';
         div.innerHTML = `
           <div class="list-item-text">
             <span aria-hidden="true">📶</span>
             <span>${ssid}</span>
           </div>
           <button class="btn-danger" onclick="forgetNetwork('${ssid}')" aria-label="Forget ${ssid}">Forget</button>
         `;
         list.appendChild(div);
       });
     }
   } catch (e) {
     console.error('Status poll error:', e);
   }
 }

 async function scanNetworks() {
   const list = document.getElementById('scanList');
   const scanBtn = document.getElementById('scanBtn');
   list.style.display = 'block';
   scanBtn.disabled = true;
   list.innerHTML = '<div class="loading"><div class="spinner" aria-hidden="true"></div><div class="loading-text">Scanning for networks...</div></div>';

   try {
     const res = await fetch('/scan');
     const data = await res.json();
     list.innerHTML = '';

     const networks = Array.isArray(data.networks) ? data.networks : [];

     if (networks.length === 0) {
        list.innerHTML = '<div class="list-empty">No networks found<br><small>Check if USB Wi‑Fi adapter is connected</small></div>';
        return;
     }

     networks.forEach(ssid => {
       const item = document.createElement('div');
       item.className = 'scan-item';
       item.setAttribute('role', 'option');
       item.setAttribute('aria-label', 'Select ' + ssid);
       item.innerHTML = `
         <span class="signal-icon" aria-hidden="true">📡</span>
         <strong>${ssid}</strong>
       `;
       item.onclick = () => {
         document.getElementById('ssid').value = ssid;
         document.getElementById('password').focus();
         list.style.display = 'none';
       };
       list.appendChild(item);
     });
   } catch (e) {
     list.innerHTML = '<div class="list-empty" style="color:var(--danger)">⚠️ Scan failed<br><small>Please try again</small></div>';
   } finally {
     scanBtn.disabled = false;
   }
 }

 async function forgetNetwork(ssid) {
   if (!confirm('Are you sure you want to forget "' + ssid + '"?')) return;

   try {
     await fetch('/forget', {
       method: 'POST',
       headers: {'Content-Type': 'application/json'},
       body: JSON.stringify({ssid})
     });
     showStatus('Network "' + ssid + '" forgotten', 'success');
     setTimeout(() => {
       hideStatus();
       fetchStatus();
     }, 1800);
   } catch (e) {
     showStatus('Failed to forget network', 'error');
   }
 }

 document.getElementById('connectForm').onsubmit = async (e) => {
   e.preventDefault();
   const ssid = document.getElementById('ssid').value.trim();
   const password = document.getElementById('password').value;

   if (!ssid) {
     showStatus('Please enter a network name', 'error');
     document.getElementById('ssid').focus();
     return;
   }

   try {
     await fetch('/connect', {
         method: 'POST',
         headers: {'Content-Type': 'application/json'},
         body: JSON.stringify({ssid, password})
     });
     showStatus('🚀 Sending credentials...', 'info');
     document.getElementById('scanList').style.display = 'none';
   } catch (e) {
     showStatus('Failed to send credentials', 'error');
   }
 };

 // Auto-refresh status
 setInterval(fetchStatus, 2000);

 // Initial load
 fetchStatus();
</script>
</body>
</html>


"""

# --- BACKEND LOGIC ---

def run(cmd):
    """Execute shell command and return output"""
    try:
        return subprocess.check_output(cmd, shell=True, stderr=subprocess.DEVNULL). decode(). strip()
    except:
        return ""

def ensure_hotspot():
    """Ensure the hotspot is active on wlan0"""
    try:
        active = run(f"nmcli -t -f DEVICE,NAME con show --active | grep '^{HOTSPOT_IFACE}:{HOTSPOT_SSID}'")
        if not active:
            logger.info(f"Hotspot not active, bringing up {HOTSPOT_SSID}")
            run(f"nmcli con up {HOTSPOT_SSID}")
    except Exception as e:
        logger.error(f"Error ensuring hotspot: {e}")

def connect_thread(ssid, password):
    """Background thread for WiFi connection on wlan1 (USB adapter)"""
    global CURRENT_STATE, LAST_ERROR, TARGET_SSID
    CURRENT_STATE = "connecting"
    TARGET_SSID = ssid
    LAST_ERROR = None
    
    logger.info(f"Attempting connection to {ssid} on {CLIENT_IFACE} (USB WiFi)...")
    
    # Remove existing connection if present
    run(f"nmcli con delete id '{ssid}' 2>/dev/null")
    
    # Attempt connection
    cmd = f"nmcli dev wifi connect '{ssid}' password '{password}' ifname {CLIENT_IFACE}"
    res = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    
    if res.returncode == 0:
        logger.info(f"✅ Successfully connected to {ssid} on USB WiFi adapter")
        CURRENT_STATE = "success"
    else:
        err = res.stderr
        logger.error(f"❌ Connection failed: {err}")
        CURRENT_STATE = "failed"
        
        # Parse error message
        if "Secrets were required" in err or "no-secrets" in err:
            LAST_ERROR = "Incorrect password"
        elif "No network with SSID" in err:
            LAST_ERROR = "Network not found"
        elif "Connection activation failed" in err:
            LAST_ERROR = "Connection timeout"
        else:
            LAST_ERROR = "Connection failed - check credentials"
    
    # Reset state after delay
    time.sleep(10)
    if CURRENT_STATE != "connecting":
        CURRENT_STATE = "idle"

# --- FLASK ENDPOINTS ---

@app.route('/')
def home():
    return HTML_PAGE

@app.route('/status')
def status():
    ensure_hotspot()
    
    # Get the ACTIVE connection NAME on wlan1 (this is the correct way!)
    active_connection = run(f"nmcli -t -f DEVICE,CONNECTION dev status | grep '^{CLIENT_IFACE}:' | cut -d: -f2")
    
    # Get IP address for wlan1
    client_ip = run(f"nmcli -t -f IP4.ADDRESS dev show {CLIENT_IFACE} | cut -d: -f2 | cut -d/ -f1")
    
    # Get ALL saved WiFi connections
    raw_saved = run("nmcli -t -f NAME,TYPE con show | grep ':802-11-wireless'")
    saved = []
    if raw_saved:
        for line in raw_saved.split('\n'):
            if ':' in line:
                name = line.split(':')[0].strip()
                # Exclude hotspot from saved list
                if name and name != HOTSPOT_SSID:
                    saved.append(name)

    logger.info(f"✅ Active connection on {CLIENT_IFACE}: {active_connection if active_connection else 'None'}")
    logger.info(f"IP Address: {client_ip if client_ip else 'None'}")
    logger.info(f"All saved networks: {saved}")

    return jsonify({
        "state": CURRENT_STATE,
        "target": TARGET_SSID,
        "error": LAST_ERROR,
        "client_ip": client_ip if client_ip else None,
        "client_connection": active_connection if active_connection else None,
        "saved": saved
    })

@app.route('/scan')
def scan():
    logger.info(f"Scanning for networks on {CLIENT_IFACE} (USB WiFi)")
    raw = run(f"nmcli -t -f SSID dev wifi list ifname {CLIENT_IFACE}")
    nets = []
    if raw:
        # Filter and deduplicate
        nets = list(set([x.strip() for x in raw.split('\n') if x.strip() and x.strip() != HOTSPOT_SSID]))
        nets. sort()
    
    logger. info(f"Found {len(nets)} networks")
    return jsonify({"networks": nets})

@app.route('/connect', methods=['POST'])
def connect():
    data = request.json
    ssid = data.get('ssid', '').strip()
    password = data.get('password', '')
    
    if not ssid:
        return jsonify({"status": "error", "message": "SSID required"}), 400
    
    logger.info(f"Received connection request for {ssid} on USB WiFi adapter")
    threading.Thread(target=connect_thread, args=(ssid, password), daemon=True).start()
    
    return jsonify({"status": "received"})

@app.route('/forget', methods=['POST'])
def forget():
    ssid = request.json.get('ssid', '').strip()
    if ssid:
        logger.info(f"Forgetting network: {ssid}")
        run(f"nmcli con delete id '{ssid}' 2>/dev/null")
    return jsonify({"status": "ok"})

if __name__ == '__main__':
    logger.info("Starting IPESTCONTROL WiFi Manager")
    logger.info(f"Hotspot Interface: {HOTSPOT_IFACE} (Internal WiFi)")
    logger.info(f"Client Interface: {CLIENT_IFACE} (USB WiFi Adapter - Realtek RTL8188EUS)")
    ensure_hotspot()
    
    # Use threaded mode and explicitly bind to all interfaces
    from werkzeug.serving import run_simple
    
    try:
        logger.info(f"Starting server on port {PORTAL_PORT}...")
        run_simple('0.0.0.0', PORTAL_PORT, app, threaded=True, use_reloader=False, use_debugger=False)
    except Exception as e:
        logger.error(f"Failed to start server: {e}")
        # Fallback to standard Flask run
        app.run(host='0.0.0.0', port=PORTAL_PORT, threaded=True, debug=False)
