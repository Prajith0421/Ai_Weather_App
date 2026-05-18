(function () {
    const dataEl = document.getElementById("chart-data");
    if (!dataEl || typeof Chart === "undefined") {
        return;
    }

    let chartData;
    try {
        chartData = JSON.parse(dataEl.textContent);
    } catch (_e) {
        return;
    }

    const hours = chartData.hours || [];
    if (!hours.length) {
        return;
    }

    const labels = hours.map((h) => h.time);
    const temps = hours.map((h) => h.temp);
    const rains = hours.map((h) => h.rain);
    const winds = hours.map((h) => h.wind);
    const peak = chartData.peak || { temp: 0, rain: 0, wind: 0 };

    const font = "'Inter', system-ui, sans-serif";
    const isDesktop = document.body.classList.contains("desktop-app");

    function chartTheme() {
        const light = document.body.classList.contains("theme-light");
        const styles = getComputedStyle(document.body);
        const tick = styles.getPropertyValue("--chart-tick").trim()
            || (light ? "rgba(15, 23, 42, 0.5)" : "rgba(248, 250, 252, 0.45)");
        const grid = styles.getPropertyValue("--chart-grid").trim()
            || (light ? "rgba(15, 23, 42, 0.08)" : "rgba(255, 255, 255, 0.06)");
        const tooltipBg = styles.getPropertyValue("--chart-tooltip-bg").trim()
            || (light ? "rgba(255, 255, 255, 0.96)" : "rgba(15, 23, 42, 0.92)");
        const tooltipFg = styles.getPropertyValue("--chart-tooltip-fg").trim()
            || (light ? "#0f172a" : "#f8fafc");
        return { tick, grid, tooltipBg, tooltipFg, light };
    }

    function buildBaseOptions() {
        const { tick, grid, tooltipBg, tooltipFg } = chartTheme();
        return {
            responsive: true,
            maintainAspectRatio: false,
            resizeDelay: isDesktop ? 250 : 120,
            animation: false,
            events: isDesktop ? [] : ["mousemove", "mouseout", "click", "touchstart", "touchmove"],
            interaction: {
                mode: "nearest",
                intersect: false,
            },
            plugins: {
                legend: { display: false },
                tooltip: {
                    enabled: !isDesktop,
                    backgroundColor: tooltipBg,
                    titleColor: tooltipFg,
                    bodyColor: tooltipFg,
                    borderColor: chartTheme().light ? "rgba(15, 23, 42, 0.12)" : "rgba(255, 255, 255, 0.1)",
                    borderWidth: 1,
                    titleFont: { family: font, size: 12 },
                    bodyFont: { family: font, size: 12 },
                    padding: 10,
                    cornerRadius: 8,
                    animation: { duration: 0 },
                },
            },
            scales: {
                x: {
                    grid: { display: false },
                    border: { display: false },
                    ticks: { color: tick, font: { family: font, size: 11 }, maxTicksLimit: 8, maxRotation: 0 },
                },
            },
            _gridColor: grid,
            _tickColor: tick,
        };
    }

    const charts = [];

    function applyThemeToChart(chart) {
        const { tick, grid, tooltipBg, tooltipFg, light } = chartTheme();
        if (chart.options.scales.x) {
            chart.options.scales.x.ticks.color = tick;
        }
        ["y", "y1"].forEach((axis) => {
            if (chart.options.scales[axis]) {
                chart.options.scales[axis].ticks.color = tick;
                chart.options.scales[axis].grid.color = grid;
            }
        });
        const tooltip = chart.options.plugins.tooltip;
        tooltip.backgroundColor = tooltipBg;
        tooltip.titleColor = tooltipFg;
        tooltip.bodyColor = tooltipFg;
        tooltip.borderColor = light ? "rgba(15, 23, 42, 0.12)" : "rgba(255, 255, 255, 0.1)";
        chart.update("none");
    }

    window.updateWeatherChartTheme = function () {
        charts.forEach(applyThemeToChart);
    };

    const baseOptions = buildBaseOptions();
    const xScale = baseOptions.scales.x;
    const grid = baseOptions._gridColor;
    const tick = baseOptions._tickColor;

    const tempCtx = document.getElementById("chart-temperature");
    if (tempCtx) {
        const g = tempCtx.getContext("2d").createLinearGradient(0, 0, 0, 280);
        g.addColorStop(0, "rgba(251, 191, 36, 0.4)");
        g.addColorStop(1, "rgba(251, 191, 36, 0)");
        charts.push(
            new Chart(tempCtx, {
                type: "line",
                data: {
                    labels,
                    datasets: [{
                        data: temps,
                        borderColor: "#fbbf24",
                        backgroundColor: g,
                        borderWidth: 2.5,
                        fill: true,
                        tension: 0.42,
                        pointRadius: labels.map((_, i) => (i === peak.temp ? 5 : 0)),
                        pointHoverRadius: 0,
                        pointBackgroundColor: chartTheme().light ? "#0f172a" : "#fff",
                        pointBorderColor: "#fbbf24",
                        pointBorderWidth: 2,
                    }],
                },
                options: {
                    ...baseOptions,
                    plugins: {
                        ...baseOptions.plugins,
                        tooltip: {
                            ...baseOptions.plugins.tooltip,
                            callbacks: { label: (c) => `${c.parsed.y}°C` },
                        },
                    },
                    scales: {
                        x: xScale,
                        y: {
                            grid: { color: grid },
                            border: { display: false },
                            ticks: {
                                color: tick,
                                font: { family: font, size: 11 },
                                maxTicksLimit: 5,
                                callback: (v) => `${v}°`,
                            },
                        },
                    },
                },
            })
        );
    }

    const rainCtx = document.getElementById("chart-rain");
    if (rainCtx) {
        charts.push(
            new Chart(rainCtx, {
                type: "bar",
                data: {
                    labels,
                    datasets: [{
                        data: rains,
                        backgroundColor: labels.map((_, i) =>
                            i === peak.rain ? "rgba(96, 165, 250, 0.9)" : "rgba(96, 165, 250, 0.35)"
                        ),
                        borderRadius: 6,
                        borderSkipped: false,
                        hoverBackgroundColor: labels.map((_, i) =>
                            i === peak.rain ? "rgba(96, 165, 250, 0.9)" : "rgba(96, 165, 250, 0.35)"
                        ),
                    }],
                },
                options: {
                    ...baseOptions,
                    plugins: {
                        ...baseOptions.plugins,
                        tooltip: {
                            ...baseOptions.plugins.tooltip,
                            callbacks: { label: (c) => `${c.parsed.y}%` },
                        },
                    },
                    scales: {
                        x: xScale,
                        y: {
                            max: 100,
                            grid: { color: grid },
                            border: { display: false },
                            ticks: { color: tick, maxTicksLimit: 3, callback: (v) => `${v}%` },
                        },
                    },
                },
            })
        );
    }

    const windCtx = document.getElementById("chart-wind");
    if (windCtx) {
        charts.push(
            new Chart(windCtx, {
                type: "line",
                data: {
                    labels,
                    datasets: [{
                        data: winds,
                        borderColor: "rgba(148, 163, 184, 0.75)",
                        backgroundColor: "rgba(148, 163, 184, 0.08)",
                        borderWidth: 1.5,
                        fill: true,
                        tension: 0.35,
                        pointRadius: 0,
                        pointHoverRadius: 0,
                    }],
                },
                options: {
                    ...baseOptions,
                    plugins: {
                        ...baseOptions.plugins,
                        tooltip: {
                            ...baseOptions.plugins.tooltip,
                            callbacks: { label: (c) => `${c.parsed.y} km/h` },
                        },
                    },
                    scales: {
                        x: xScale,
                        y: {
                            grid: { color: grid },
                            border: { display: false },
                            ticks: { color: tick, maxTicksLimit: 3 },
                        },
                    },
                },
            })
        );
    }

    window.weatherCharts = charts;

    if (!isDesktop) {
        window.dispatchEvent(new Event("weather-charts-ready"));
    }
})();
