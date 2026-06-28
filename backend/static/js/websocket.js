/**
 * websocket.js
 * WebSocket 连接管理 — 连接后端 /ws 端点，接收实时传感器数据
 */

const WSManager = (() => {
    const RECONNECT_DELAY = 3000;  // 断线重连间隔 (ms)
    const PING_INTERVAL  = 15000; // 心跳间隔 (ms)

    let ws = null;
    let pingTimer = null;
    let reconnectTimer = null;
    let listeners = [];            // 数据回调: fn(data)

    function connect() {
        if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
            return;
        }

        const protocol = location.protocol === 'https:' ? 'wss' : 'ws';
        const url = `${protocol}://${location.host}/ws`;

        console.log(`[websocket] Connecting to ${url} ...`);
        ws = new WebSocket(url);

        ws.onopen = () => {
            console.log('[websocket] Connected');
            clearTimeout(reconnectTimer);
            startPing();
        };

        ws.onmessage = (event) => {
            try {
                const data = JSON.parse(event.data);
                if (data.type === 'pong') return;
                listeners.forEach(fn => {
                    try { fn(data); } catch (e) { console.error('[websocket] listener error', e); }
                });
            } catch (err) {
                console.error('[websocket] Parse error:', err);
            }
        };

        ws.onclose = () => {
            console.log('[websocket] Disconnected, reconnecting...');
            stopPing();
            reconnectTimer = setTimeout(connect, RECONNECT_DELAY);
        };

        ws.onerror = (err) => {
            console.error('[websocket] Error:', err);
            ws.close();
        };
    }

    function disconnect() {
        stopPing();
        clearTimeout(reconnectTimer);
        if (ws) { ws.close(); ws = null; }
    }

    function startPing() {
        stopPing();
        pingTimer = setInterval(() => {
            if (ws && ws.readyState === WebSocket.OPEN) {
                ws.send('ping');
            }
        }, PING_INTERVAL);
    }

    function stopPing() {
        if (pingTimer) { clearInterval(pingTimer); pingTimer = null; }
    }

    function onData(fn) { listeners.push(fn); }
    function offData(fn) { listeners = listeners.filter(f => f !== fn); }

    return { connect, disconnect, onData, offData };
})();
