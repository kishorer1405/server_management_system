// Main Client Script for Server Health Monitoring System

document.addEventListener('DOMContentLoaded', function () {
    // Enable Bootstrap tooltips if any
    const tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'));
    tooltipTriggerList.map(function (tooltipTriggerEl) {
        return new bootstrap.Tooltip(tooltipTriggerEl);
    });

    // Auto-dismiss standard alerts after 5 seconds
    const alerts = document.querySelectorAll('.alert-dismissible');
    alerts.forEach(function (alert) {
        setTimeout(function () {
            const bsAlert = new bootstrap.Alert(alert);
            bsAlert.close();
        }, 5000);
    });
});

// Helper function to format percentages with badge color
function getPercentBadge(percent, warnThresh = 70, critThresh = 90) {
    if (percent === null || percent === undefined) return '<span class="text-muted">N/A</span>';
    let colorClass = 'bg-success';
    if (percent >= critThresh) {
        colorClass = 'bg-danger';
    } else if (percent >= warnThresh) {
        colorClass = 'bg-warning text-dark';
    }
    return `<span class="badge ${colorClass}">${percent.toFixed(1)}%</span>`;
}
