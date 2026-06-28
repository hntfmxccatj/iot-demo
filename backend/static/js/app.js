/**
 * app.js — IoT 仪表盘主逻辑（浅色主题版）
 */

(function () {
    'use strict';

    const $ = (sel) => document.querySelector(sel);

    const dom = {
        time:        $('#header-time'),
        assetTree:   $('#asset-tree'),
        sensorList:  $('#sensor-list'),
        alarmList:   $('#alarm-list'),
        valAlarmCount: $('#val-alarm-count'),
        cardAlarm:   $('#card-alarm'),
        connStatus:  $('#conn-status'),
        valTemp01:   document.querySelector('#card-temp01 .card-value'),
        valTemp02:   document.querySelector('#card-temp02 .card-value'),
        valEnvTemp:  document.querySelector('#card-env-temp .card-value'),
        valHumid:    document.querySelector('#card-humid .card-value'),
        valProd01:   document.querySelector('#card-prod01 .card-value'),
        valProd02:   document.querySelector('#card-prod02 .card-value'),
    };

    const latest = {};
    let loadedSensors = [];

    // ──────────────────────────────────────────────
    // 初始化
    // ──────────────────────────────────────────────
    async function init() {
        _updateClock();
        setInterval(_updateClock, 1000);

        await Promise.all([
            _loadAssetTree(),
            _loadSensors(),
            _loadAlarms(),
        ]);

        Charts.init();

        // Charts.init() 之后更新环境温度/湿度的图表标题（使用 ECharts API）
        _updateEnvLabels();

        await Charts.loadHistory();

        // 历史数据加载完成后，刷新产量卡片（此时累计值已计算完成）
        if (latest['prod_cnt_01']) _updateCards('prod_cnt_01', latest['prod_cnt_01'].value, latest['prod_cnt_01'].unit);
        if (latest['prod_cnt_02']) _updateCards('prod_cnt_02', latest['prod_cnt_02'].value, latest['prod_cnt_02'].unit);

        WSManager.onData(_onSensorData);
        WSManager.connect();
    }

    function _updateClock() {
        const now = new Date();
        dom.time.textContent = now.toLocaleString('zh-CN', {
            year: 'numeric', month: '2-digit', day: '2-digit',
            hour: '2-digit', minute: '2-digit', second: '2-digit',
        });
    }

    // ──────────────────────────────────────────────
    // 资产树
    // ──────────────────────────────────────────────
    async function _loadAssetTree() {
        try {
            const res = await fetch('/api/assets/tree');
            const data = await res.json();
            dom.assetTree.innerHTML = '';
            _renderTree(data.assets || [], dom.assetTree, 0);
        } catch (e) { console.error('[app] Asset tree:', e); }
    }

    function _renderTree(nodes, el, depth) {
        if (!nodes || nodes.length === 0) return;
        nodes.forEach(node => {
            const div = document.createElement('div');
            div.className = `tree-node ${(node.element_type || '').toLowerCase()}`;
            div.style.paddingLeft = `${12 + depth * 16}px`;
            div.textContent = node.element_name;
            div.title = `${node.element_type} — ${node.element_id}`;
            el.appendChild(div);
            if (node.children && node.children.length > 0) {
                _renderTree(node.children, el, depth + 1);
            }
        });
    }

    // ──────────────────────────────────────────────
    // 传感器列表
    // ──────────────────────────────────────────────
    async function _loadSensors() {
        try {
            const res = await fetch('/api/sensors/latest');
            const json = await res.json();
            const sensors = json.sensors || [];
            loadedSensors = sensors;
            dom.sensorList.innerHTML = '';
            sensors.forEach(s => {
                const el = document.createElement('div');
                el.className = `sensor-item ${s.status || 'online'}`;
                el.id = `sensor-${s.sensor_id}`;

                const latestVal = s.latest;
                const valStr = latestVal ? `${Number(latestVal.value).toFixed(1)} ${s.unit || ''}` : '--';

                el.innerHTML = `
                    <span>
                        <span class="status-dot ${s.status || 'online'}"></span>
                        ${s.sensor_name}
                    </span>
                    <span class="sensor-value" id="sensor-val-${s.sensor_id}">${valStr}</span>`;
                dom.sensorList.appendChild(el);

                if (latestVal) {
                    latest[s.sensor_id] = { value: latestVal.value, unit: s.unit, ts: latestVal.ts };
                    _updateCards(s.sensor_id, latestVal.value, s.unit);
                }
            });
        } catch (e) { console.error('[app] Sensors:', e); }
    }

    function _updateEnvLabels() {
        const envTempSensor = loadedSensors.find(s => s.sensor_id === 'env_temp_01');
        const envHumidSensor = loadedSensors.find(s => s.sensor_id === 'env_humid_01');

        if (envTempSensor) {
            const elName = envTempSensor.element_name || 'Env Temp';
            const cardLabel = document.querySelector('#card-env-temp .card-label');
            if (cardLabel) cardLabel.textContent = `${elName} Temp`;
            Charts.setChartTitle('chart-env-temp', `${elName} Temp Trend (°C)`);
        }
        if (envHumidSensor) {
            const elName = envHumidSensor.element_name || 'Env Humid';
            const cardLabel = document.querySelector('#card-humid .card-label');
            if (cardLabel) cardLabel.textContent = `${elName} Humid`;
            Charts.setChartTitle('chart-humid', `${elName} Humid Trend (%)`);
        }
    }

    // ──────────────────────────────────────────────
    // 告警
    // ──────────────────────────────────────────────
    async function _loadAlarms() {
        try {
            const res = await fetch('/api/alarms?limit=50');
            const json = await res.json();
            const alarms = json.alarms || [];
            _renderAlarms(alarms);
        } catch (e) { console.error('[app] Alarms:', e); }
    }

    function _renderAlarms(alarms) {
        dom.alarmList.innerHTML = '';
        if (!alarms || alarms.length === 0) {
            dom.alarmList.innerHTML = '<div class="no-data">暂无告警</div>';
            dom.valAlarmCount.textContent = '0';
            dom.cardAlarm.classList.remove('alarm-active');
            return;
        }

        const unresolved = alarms.filter(a => !a.is_resolved);
        dom.valAlarmCount.textContent = unresolved.length;
        dom.cardAlarm.classList.toggle('alarm-active', unresolved.length > 0);

        alarms.slice(0, 30).forEach(a => {
            const t = new Date(a.created_at).toLocaleTimeString('zh-CN');
            const el = document.createElement('div');
            el.className = `alarm-item${a.is_resolved ? ' resolved' : ''}`;
            el.dataset.alarmId = a.id;
            el.innerHTML = `
                <div class="alarm-msg">${a.message || '未知告警'}</div>
                <div class="alarm-time">${t} · 值 <span class="alarm-value">${Number(a.alarm_value).toFixed(1)}</span></div>
                ${a.is_resolved ? '' : `<button class="alarm-resolve-btn" data-id="${a.id}">标记解决</button>`}
            `;
            dom.alarmList.appendChild(el);
        });

        dom.alarmList.querySelectorAll('.alarm-resolve-btn').forEach(btn => {
            btn.addEventListener('click', async (e) => {
                const id = e.target.dataset.id;
                try {
                    const res = await fetch(`/api/alarms/${id}/resolve`, { method: 'PATCH' });
                    if (res.ok) _loadAlarms();
                } catch (err) { console.error('[app] Resolve alarm:', err); }
            });
        });
    }

    // ──────────────────────────────────────────────
    // WebSocket 数据回调
    // ──────────────────────────────────────────────
    function _onSensorData(data) {
        if (data.type === 'alarm') {
            _loadAlarms();
            return;
        }

        const sid = data.sensor_id;
        if (!sid) return;

        const value = parseFloat(data.value);
        const unit = data.unit || '';
        const ts = data.ts || (Date.now() / 1000);

        if (isNaN(value)) return;

        latest[sid] = { value, unit, ts };

        // 更新传感器列表值
        const valEl = document.getElementById(`sensor-val-${sid}`);
        if (valEl) valEl.textContent = `${value.toFixed(1)} ${unit}`;

        // 推入图表
        Charts.push(sid, ts, value);

        // 更新概览卡片
        _updateCards(sid, value, unit);

        // 更新连接状态
        if (dom.connStatus) {
            dom.connStatus.textContent = '● 在线';
            dom.connStatus.className = 'status-online';
        }
    }

    function _updateCards(sid, value, unit) {
        const v = value;
        switch (sid) {
            case 'machine_temp_01':
                if (dom.valTemp01) dom.valTemp01.textContent = `${v.toFixed(1)} ℃`;
                break;
            case 'machine_temp_02':
                if (dom.valTemp02) dom.valTemp02.textContent = `${v.toFixed(1)} ℃`;
                break;
            case 'env_temp_01':
                if (dom.valEnvTemp) dom.valEnvTemp.textContent = `${v.toFixed(1)} ℃`;
                break;
            case 'env_humid_01':
                if (dom.valHumid) dom.valHumid.textContent = `${v.toFixed(1)} %`;
                break;
            case 'prod_cnt_01':
                if (dom.valProd01) dom.valProd01.textContent = `${Math.round(v)} pcs`;
                break;
            case 'prod_cnt_02':
                if (dom.valProd02) dom.valProd02.textContent = `${Math.round(v)} pcs`;
                break;
        }
    }

    // ──────────────────────────────────────────────
    // 启动
    // ──────────────────────────────────────────────
    document.addEventListener('DOMContentLoaded', init);

})();
