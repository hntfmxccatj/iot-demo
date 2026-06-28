/**
 * charts.js — ECharts 图表管理（浅色主题）
 *
 * 图表：
 *   1. 机器温度趋势（machine_temp_01 + machine_temp_02）
 *   2. 环境温度趋势（env_temp_01）
 *   3. 环境湿度趋势（env_humid_01）
 *   4. 产量速率趋势（prod_rate_01 + prod_rate_02）
 */

const Charts = (() => {
    const MAX_POINTS = 300;

    const charts = {};
    const buffers = {
        machine_temp_01: [],
        machine_temp_02: [],
        env_temp_01:     [],
        env_humid_01:    [],
        prod_rate_01:    [],
        prod_rate_02:    [],
    };

    const prodTracker = {
        prod_cnt_01: { lastRaw: -1, absolute: 0, lastTs: 0 },
        prod_cnt_02: { lastRaw: -1, absolute: 0, lastTs: 0 },
    };

    let prodAbs01 = 0;
    let prodAbs02 = 0;

    function _processProdCount(sensorId, rawValue, tsMs) {
        const t = prodTracker[sensorId];
        if (!t) return null;

        let rate = 0;
        let absolute = rawValue;

        if (t.lastRaw < 0) {
            // 初值：直接作为累计起点
        } else if (rawValue >= t.lastRaw) {
            const delta = rawValue - t.lastRaw;
            const dt = (tsMs - t.lastTs) / 1000;
            rate = dt > 0 ? (delta / dt) * 60 : 0;
            t.absolute += delta;
            absolute = t.absolute;
        } else {
            // 换班重置：累计归零
            t.absolute = rawValue;
            absolute = rawValue;
        }

        t.lastRaw = rawValue;
        t.lastTs = tsMs;
        return { rate, absolute };
    }

    const LIGHT_THEME = {
        title:    { show: true, top: 2, left: 'center', textStyle: { color: '#4b5563', fontSize: 13, fontWeight: 500 } },
        animation: false,
        tooltip:  {
            trigger: 'axis',
            backgroundColor: '#fff',
            borderColor: '#e5e7eb',
            borderWidth: 1,
            textStyle: { color: '#1f2937', fontSize: 12 },
            extraCssText: 'box-shadow: 0 2px 8px rgba(0,0,0,0.1);',
        },
        legend: {
            top: 28,
            itemWidth: 18,
            itemHeight: 10,
            textStyle: { color: '#4b5563', fontSize: 12, fontWeight: 600 },
        },
        grid: { top: 58, right: 20, bottom: 24, left: 20, containLabel: true },
        xAxis: {
            type: 'time',
            axisLine:  { lineStyle: { color: '#e5e7eb' } },
            axisLabel: {
                color: '#6b7280',
                fontSize: 11,
                formatter: (val) => {
                    const d = new Date(val);
                    return `${String(d.getHours()).padStart(2,'0')}:${String(d.getMinutes()).padStart(2,'0')}`;
                },
            },
            splitLine: { show: false },
        },
        yAxis: {
            type: 'value',
            axisLine:  { lineStyle: { color: '#e5e7eb' } },
            axisLabel: { color: '#6b7280', fontSize: 11 },
            splitLine: { lineStyle: { color: '#f3f4f6', type: 'dashed' } },
        },
    };

    const CHART_CONFIGS = {
        'chart-machine-temp': {
            title: '机器温度趋势 (°C)',
            series: [
                { name: '机器1', color: '#2563eb' },
                { name: '机器2', color: '#ea580c' },
            ],
            yMin: 25,
            yMax: 60,
        },
        'chart-env-temp': {
            title: 'Env Temp Trend (°C)',
            series: [
                { name: 'Env Temp', color: '#16a34a' },
            ],
            yMin: 15,
            yMax: 35,
        },
        'chart-humid': {
            title: 'Env Humid Trend (%)',
            series: [
                { name: 'Env Humid', color: '#0891b2' },
            ],
            yMin: 30,
            yMax: 80,
        },
        'chart-rate': {
            title: '产量速率 (pcs/min)',
            series: [
                { name: '产线1', color: '#0d9488' },
                { name: '产线2', color: '#f59e0b' },
            ],
        },
    };

    function init() {
        if (typeof echarts === 'undefined') {
            console.error('[charts] ECharts not loaded!');
            return;
        }

        for (const [domId, cfg] of Object.entries(CHART_CONFIGS)) {
            _createChart(domId, cfg);
        }
    }

    function _createChart(domId, cfg) {
        const dom = document.getElementById(domId);
        if (!dom) { console.warn(`[charts] DOM #${domId} not found`); return; }

        const series = cfg.series.map(s => ({
            name:       s.name,
            type:       'line',
            smooth:     false,
            symbol:     'none',
            lineStyle:  { width: 2, color: s.color },
            itemStyle:  { color: s.color },
            areaStyle:  { opacity: 0.08, color: s.color },
            data:       [],
        }));

        const option = {
            ...LIGHT_THEME,
            title: { ...LIGHT_THEME.title, text: cfg.title },
            legend: {
                ...LIGHT_THEME.legend,
                data: cfg.series.map(c => c.name),
            },
            xAxis: { ...LIGHT_THEME.xAxis },
            yAxis: {
                ...LIGHT_THEME.yAxis,
                min: cfg.yMin !== undefined ? cfg.yMin : 'dataMin',
                max: cfg.yMax !== undefined ? cfg.yMax : 'dataMax',
                scale: cfg.yMin === undefined,
            },
            series,
        };

        try {
            const chart = echarts.init(dom);
            chart.setOption(option);
            charts[domId] = chart;
            window.addEventListener('resize', () => chart.resize());
            setTimeout(() => chart.resize(), 100);
        } catch (e) {
            console.error(`[charts] Failed to init echarts on #${domId}:`, e);
        }
    }

    async function loadHistory() {
        console.log('[charts] Loading history data (1h)...');
        const tasks = [
            { sensorId: 'machine_temp_01', metric: 'temperature',      buf: 'machine_temp_01' },
            { sensorId: 'machine_temp_02', metric: 'temperature',      buf: 'machine_temp_02' },
            { sensorId: 'env_temp_01',     metric: 'env_temperature', buf: 'env_temp_01' },
            { sensorId: 'env_humid_01',    metric: 'humidity',         buf: 'env_humid_01' },
            { sensorId: 'prod_cnt_01',     metric: 'prod_count',       bufRaw: 'prod_cnt_01', bufRate: 'prod_rate_01' },
            { sensorId: 'prod_cnt_02',     metric: 'prod_count',       bufRaw: 'prod_cnt_02', bufRate: 'prod_rate_02' },
        ];

        await Promise.all(tasks.map(async (t) => {
            try {
                const res = await fetch(`/api/sensors/${t.sensorId}/history?metric_type=${t.metric}&duration=1h`);
                const json = await res.json();
                if (!json.data || json.data.length === 0) return;

                if (t.buf) {
                    buffers[t.buf] = json.data.map(r => [r.ts * 1000, r.value]);
                } else if (t.bufRaw) {
                    _buildProdHistory(t.bufRaw, json.data, t.bufRate);
                }
            } catch (e) { console.warn(`[charts] History load failed for ${t.sensorId}:`, e.message); }
        }));

        _flushAll();
    }

    function _buildProdHistory(sensorId, records, rateBuf) {
        prodTracker[sensorId] = { lastRaw: -1, absolute: 0, lastTs: 0 };
        for (const r of records) {
            const tsMs = r.ts * 1000;
            const result = _processProdCount(sensorId, r.value, tsMs);
            if (result && result.rate > 0 && result.rate < 500) {
                buffers[rateBuf].push([tsMs, Math.round(result.rate)]);
            }
        }
        if (sensorId === 'prod_cnt_01') prodAbs01 = prodTracker[sensorId].absolute;
        if (sensorId === 'prod_cnt_02') prodAbs02 = prodTracker[sensorId].absolute;
    }

    function push(sensorId, ts, rawValue) {
        const tsMs = ts * 1000;
        const value = parseFloat(rawValue);
        if (isNaN(value)) return;

        if (sensorId === 'machine_temp_01') _appendAndRefresh('machine_temp_01', tsMs, value, 'chart-machine-temp', 0);
        if (sensorId === 'machine_temp_02') _appendAndRefresh('machine_temp_02', tsMs, value, 'chart-machine-temp', 1);
        if (sensorId === 'env_temp_01')     _appendAndRefresh('env_temp_01',     tsMs, value, 'chart-env-temp', 0);
        if (sensorId === 'env_humid_01')    _appendAndRefresh('env_humid_01',   tsMs, value, 'chart-humid', 0);

        if (sensorId === 'prod_cnt_01') {
            const r = _processProdCount('prod_cnt_01', value, tsMs);
            if (!r) return;
            prodAbs01 = r.absolute;
            if (r.rate > 0 && r.rate < 500) {
                _appendBuf('prod_rate_01', tsMs, Math.round(r.rate));
                _refreshChart('chart-rate', 0, buffers.prod_rate_01);
            }
        }
        if (sensorId === 'prod_cnt_02') {
            const r = _processProdCount('prod_cnt_02', value, tsMs);
            if (!r) return;
            prodAbs02 = r.absolute;
            if (r.rate > 0 && r.rate < 500) {
                _appendBuf('prod_rate_02', tsMs, Math.round(r.rate));
                _refreshChart('chart-rate', 1, buffers.prod_rate_02);
            }
        }
    }

    function _appendAndRefresh(bufKey, tsMs, value, chartId, seriesIdx) {
        const buf = buffers[bufKey];
        if (!buf) return;
        buf.push([tsMs, value]);
        if (buf.length > MAX_POINTS) buf.shift();
        _refreshChart(chartId, seriesIdx, buf);
    }

    function _appendBuf(bufKey, tsMs, value) {
        const buf = buffers[bufKey];
        if (!buf) return;
        buf.push([tsMs, value]);
        if (buf.length > MAX_POINTS) buf.shift();
    }

    const SERIES_COUNT = {
        'chart-machine-temp': 2,
        'chart-env-temp': 1,
        'chart-humid': 1,
        'chart-rate': 2,
    };

    function _refreshChart(chartId, seriesIdx, data) {
        const chart = charts[chartId];
        if (!chart) return;
        const count = SERIES_COUNT[chartId] || 1;
        const update = [];
        for (let i = 0; i < count; i++) {
            update.push(i === seriesIdx ? { data } : {});
        }
        chart.setOption({ series: update });
    }

    function _flushAll() {
        const mappings = {
            'chart-machine-temp': ['machine_temp_01', 'machine_temp_02'],
            'chart-env-temp':     ['env_temp_01'],
            'chart-humid':        ['env_humid_01'],
            'chart-rate':         ['prod_rate_01', 'prod_rate_02'],
        };
        for (const [chartId, keys] of Object.entries(mappings)) {
            const chart = charts[chartId];
            if (!chart) continue;
            const newSeries = keys.map(k => ({ data: buffers[k] || [] }));
            chart.setOption({ series: newSeries });
        }
    }

    function setChartTitle(chartId, title) {
        const chart = charts[chartId];
        if (chart) chart.setOption({ title: { text: title } });
    }

    return {
        init,
        push,
        loadHistory,
        setChartTitle,
        getProdAbs01: () => prodAbs01,
        getProdAbs02: () => prodAbs02,
    };
})();
