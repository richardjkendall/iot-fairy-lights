// Fairy Lights Controller - Main JavaScript

/**
 * Show a notification message
 */
function showNotification(message, type = 'info') {
    const notification = document.createElement('div');
    notification.className = `notification ${type}`;
    notification.textContent = message;

    document.body.appendChild(notification);

    setTimeout(() => {
        notification.style.animation = 'slideIn 0.3s ease-out reverse';
        setTimeout(() => {
            document.body.removeChild(notification);
        }, 300);
    }, 3000);
}

/**
 * Make an API request with error handling
 */
async function apiRequest(url, options = {}) {
    try {
        const response = await fetch(url, {
            ...options,
            headers: {
                'Content-Type': 'application/json',
                ...options.headers
            }
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || 'Request failed');
        }

        return data;
    } catch (error) {
        console.error('API request error:', error);
        showNotification(error.message || 'Network error', 'error');
        throw error;
    }
}

/**
 * Format uptime in human-readable format
 */
function formatUptime(seconds) {
    const days = Math.floor(seconds / 86400);
    const hours = Math.floor((seconds % 86400) / 3600);
    const minutes = Math.floor((seconds % 3600) / 60);

    const parts = [];
    if (days > 0) parts.push(`${days}d`);
    if (hours > 0) parts.push(`${hours}h`);
    if (minutes > 0) parts.push(`${minutes}m`);

    return parts.join(' ') || '0m';
}

/**
 * Debounce function to limit rate of function calls
 */
function debounce(func, wait) {
    let timeout;
    return function executedFunction(...args) {
        const later = () => {
            clearTimeout(timeout);
            func(...args);
        };
        clearTimeout(timeout);
        timeout = setTimeout(later, wait);
    };
}

/**
 * Refresh the online/offline badges. The server marks a device offline when
 * it hasn't heard from it for 5 minutes; poll so open pages notice. Uses
 * fetch directly (not apiRequest) so a failed poll doesn't pop up an error.
 */
async function refreshOnlineIndicators() {
    const indicators = document.querySelectorAll('.status-indicator[data-topic]');
    if (indicators.length === 0) {
        return;
    }
    try {
        const response = await fetch('/api/devices');
        if (!response.ok) {
            return;
        }
        const devices = await response.json();
        const byTopic = Object.fromEntries(devices.map(d => [d.topic_prefix, d]));
        indicators.forEach(el => {
            const device = byTopic[el.getAttribute('data-topic')];
            const online = Boolean(device && device.available);
            el.classList.toggle('online', online);
            el.classList.toggle('offline', !online);
            el.textContent = online ? '● Online' : '○ Offline';
            if (device && device.last_updated) {
                el.title = `Last heard from: ${new Date(device.last_updated).toLocaleString()}`;
            }
        });
    } catch (error) {
        console.debug('Online status refresh failed:', error);
    }
}

// Initialize on page load
document.addEventListener('DOMContentLoaded', () => {
    console.log('Fairy Lights Controller loaded');
    setInterval(refreshOnlineIndicators, 30000);
});
