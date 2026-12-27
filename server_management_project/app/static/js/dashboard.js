// PulseGuard ITSM - Interactive Dashboard & Real-Time Polling Engine

let healthChart = null;
let alertChart = null;
let incidentChart = null;
let trendChart = null;

document.addEventListener('DOMContentLoaded', function () {
    initCharts();
    // Start real-time polling every 10 seconds
    setInterval(pollDashboardUpdates, 10000);
});

function initCharts() {
    fetch('/api/v1/dashboard/charts')
        .then(response => response.json())
        .then(res => {
            if (res.status !== 'success') return;
            const charts = res.charts;

            // 1. Server Health Distribution Chart (Doughnut)
            const healthCtx = document.getElementById('healthDistChart');
            if (healthCtx) {
                healthChart = new Chart(healthCtx, {
                    type: 'doughnut',
                    data: {
                        labels: charts.health_distribution.labels,
                        datasets: [{
                            data: charts.health_distribution.data,
                            backgroundColor: charts.health_distribution.colors,
                            borderWidth: 2,
                            borderColor: '#ffffff'
                        }]
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        plugins: {
                            legend: { position: 'bottom' }
                        },
                        cutout: '70%'
                    }
                });
            }

            // 2. Alert Severity Distribution Chart (Doughnut)
            const alertCtx = document.getElementById('alertDistChart');
            if (alertCtx) {
                alertChart = new Chart(alertCtx, {
                    type: 'doughnut',
                    data: {
                        labels: charts.alert_severity.labels,
                        datasets: [{
                            data: charts.alert_severity.data,
                            backgroundColor: charts.alert_severity.colors,
                            borderWidth: 2,
                            borderColor: '#ffffff'
                        }]
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        plugins: {
                            legend: { position: 'bottom' }
                        },
                        cutout: '70%'
                    }
                });
            }

            // 3. Incidents by Status Chart (Bar)
            const incCtx = document.getElementById('incidentStatusChart');
            if (incCtx) {
                incidentChart = new Chart(incCtx, {
                    type: 'bar',
                    data: {
                        labels: charts.incident_status.labels,
                        datasets: [{
                            label: 'Incidents',
                            data: charts.incident_status.data,
                            backgroundColor: charts.incident_status.colors,
                            borderRadius: 6
                        }]
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        plugins: {
                            legend: { display: false }
                        },
                        scales: {
                            y: {
                                beginAtZero: true,
                                ticks: { stepSize: 1 }
                            }
                        }
                    }
                });
            }

            // 4. Metrics Trend Line Chart (CPU & RAM over time)
            const trendCtx = document.getElementById('metricsTrendChart');
            if (trendCtx) {
                trendChart = new Chart(trendCtx, {
                    type: 'line',
                    data: {
                        labels: charts.metrics_trend.labels,
                        datasets: [
                            {
                                label: 'Avg CPU %',
                                data: charts.metrics_trend.cpu,
                                borderColor: '#3b82f6',
                                backgroundColor: 'rgba(59, 130, 246, 0.1)',
                                fill: true,
                                tension: 0.3
                            },
                            {
                                label: 'Avg RAM %',
                                data: charts.metrics_trend.ram,
                                borderColor: '#06b6d4',
                                backgroundColor: 'rgba(6, 182, 212, 0.05)',
                                fill: true,
                                tension: 0.3
                            },
                            {
                                label: 'Avg Disk %',
                                data: charts.metrics_trend.disk,
                                borderColor: '#10b981',
                                borderDash: [4, 4],
                                fill: false,
                                tension: 0.2
                            }
                        ]
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        plugins: {
                            legend: { position: 'top' }
                        },
                        scales: {
                            y: {
                                min: 0,
                                max: 100,
                                ticks: { callback: v => v + '%' }
                            }
                        }
                    }
                });
            }
        })
        .catch(err => console.warn('Could not load chart data:', err));
}

function pollDashboardUpdates() {
    // 1. Fetch updated summary counters
    fetch('/api/v1/dashboard/stats')
        .then(response => response.json())
        .then(res => {
            if (res.status !== 'success') return;
            const d = res.data;

            updateElementValue('stat-total-servers', d.total_servers);
            updateElementValue('stat-online-servers', d.online_servers);
            updateElementValue('stat-offline-servers', d.offline_servers);
            updateElementValue('stat-warning-alerts', d.warning_alerts);
            updateElementValue('stat-critical-alerts', d.critical_alerts);
            updateElementValue('stat-open-incidents', d.open_incidents);
            updateElementValue('stat-resolved-incidents', d.resolved_incidents);
        })
        .catch(err => console.warn('Polling stats failed:', err));

    // 2. Fetch updated charts
    fetch('/api/v1/dashboard/charts')
        .then(response => response.json())
        .then(res => {
            if (res.status !== 'success') return;
            const charts = res.charts;

            if (healthChart) {
                healthChart.data.datasets[0].data = charts.health_distribution.data;
                healthChart.update();
            }
            if (alertChart) {
                alertChart.data.datasets[0].data = charts.alert_severity.data;
                alertChart.update();
            }
            if (incidentChart) {
                incidentChart.data.datasets[0].data = charts.incident_status.data;
                incidentChart.update();
            }
            if (trendChart && charts.metrics_trend.labels.length > 0) {
                trendChart.data.labels = charts.metrics_trend.labels;
                trendChart.data.datasets[0].data = charts.metrics_trend.cpu;
                trendChart.data.datasets[1].data = charts.metrics_trend.ram;
                trendChart.data.datasets[2].data = charts.metrics_trend.disk;
                trendChart.update();
            }
        })
        .catch(err => console.warn('Polling charts failed:', err));
}

function updateElementValue(id, newVal) {
    const el = document.getElementById(id);
    if (el && el.innerText != newVal) {
        el.innerText = newVal;
        el.classList.add('text-primary');
        setTimeout(() => el.classList.remove('text-primary'), 1000);
    }
}
