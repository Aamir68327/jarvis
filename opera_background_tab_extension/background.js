const queueUrl = "http://127.0.0.1:8000/api/v1/computer/background-tabs/next";
const wsUrl = "ws://127.0.0.1:8000/ws";
const pollAlarm = "jarvis-background-tab-poll";

let socket = null;
let reconnectTimer = null;

async function processQueue() {
  try {
    const response = await fetch(queueUrl, { cache: "no-store" });
    if (!response.ok) {
      throw new Error(`JARVIS returned ${response.status}`);
    }

    const { urls } = await response.json();
    for (const url of urls) {
      await chrome.tabs.create({ url, active: false });
    }
  } catch (error) {
    console.debug("JARVIS background-tab queue unavailable", error);
  }
}

function connectWebSocket() {
  if (socket && (socket.readyState === WebSocket.CONNECTING || socket.readyState === WebSocket.OPEN)) {
    return;
  }

  try {
    socket = new WebSocket(wsUrl);

    socket.onopen = () => {
      console.log("JARVIS background-tab extension WebSocket connected.");
      if (reconnectTimer) {
        clearTimeout(reconnectTimer);
        reconnectTimer = null;
      }
      try {
        socket.send(JSON.stringify({ type: "background_tab.heartbeat" }));
      } catch (e) {
        // ignore
      }
      void processQueue();
    };

    socket.onmessage = async (event) => {
      try {
        const data = JSON.parse(event.data);
        if (data.type === "computer.open_background_tab" && data.url) {
          console.log("Opening background tab via WS:", data.url);
          await chrome.tabs.create({ url: data.url, active: false });
          void processQueue();
        }
      } catch (err) {
        console.error("Error processing WS message", err);
      }
    };

    socket.onclose = () => {
      socket = null;
      if (!reconnectTimer) {
        reconnectTimer = setTimeout(connectWebSocket, 3000);
      }
    };

    socket.onerror = (err) => {
      console.debug("WS error", err);
      if (socket) {
        socket.close();
      }
    };
  } catch (e) {
    if (!reconnectTimer) {
      reconnectTimer = setTimeout(connectWebSocket, 3000);
    }
  }
}

async function startExtension() {
  // Alarms wake up suspended service workers in Chromium browsers
  chrome.alarms.create(pollAlarm, { periodInMinutes: 0.5 });
  connectWebSocket();
  await processQueue();
}

chrome.runtime.onInstalled.addListener(startExtension);
chrome.runtime.onStartup.addListener(startExtension);
chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === pollAlarm) {
    connectWebSocket();
    void processQueue();
  }
});

void startExtension();

