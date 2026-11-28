// Fairy Lights Controller - Device Controls

/**
 * Toggle power state for a device
 */
async function togglePower(button) {
    const topicPrefix = button.getAttribute('data-topic');
    const newState = button.getAttribute('data-state');

    button.disabled = true;
    button.textContent = 'Sending...';

    try {
        const data = await apiRequest(`/api/devices/${topicPrefix}/power`, {
            method: 'POST',
            body: JSON.stringify({ state: newState })
        });

        if (data.success) {
            showNotification(`Power ${newState.toUpperCase()}`, 'success');

            // Wait a bit for device to update, then refresh UI
            setTimeout(() => {
                updateDeviceState(topicPrefix);
            }, 500);
        }
    } catch (error) {
        // Error already shown by apiRequest
        button.disabled = false;
    }
}

/**
 * Set brightness for a device
 */
const setBrightnessDebounced = debounce(async (slider) => {
    const topicPrefix = slider.getAttribute('data-topic');
    const brightness = parseInt(slider.value);

    try {
        const data = await apiRequest(`/api/devices/${topicPrefix}/brightness`, {
            method: 'POST',
            body: JSON.stringify({ brightness })
        });

        if (data.success) {
            // Update the displayed value
            const valueSpan = slider.nextElementSibling;
            if (valueSpan) {
                valueSpan.textContent = brightness;
            }
        }
    } catch (error) {
        // Error already shown by apiRequest
    }
}, 500);

/**
 * Wrapper for brightness setting (called from HTML)
 */
function setBrightness(slider) {
    // Update display immediately for responsiveness
    const valueSpan = slider.nextElementSibling;
    if (valueSpan) {
        valueSpan.textContent = slider.value;
    }

    // Debounce the actual API call
    setBrightnessDebounced(slider);
}

/**
 * Set pattern for a device
 */
async function setPattern(select) {
    const topicPrefix = select.getAttribute('data-topic');
    const patternId = select.value;

    const originalValue = select.getAttribute('data-current') || select.value;
    select.disabled = true;

    try {
        const data = await apiRequest(`/api/devices/${topicPrefix}/pattern`, {
            method: 'POST',
            body: JSON.stringify({ pattern: patternId })
        });

        if (data.success) {
            showNotification(`Pattern set to ${patternId}`, 'success');
            select.setAttribute('data-current', patternId);

            // Wait a bit for device to update, then refresh UI
            setTimeout(() => {
                updateDeviceState(topicPrefix);
            }, 500);
        }
    } catch (error) {
        // Revert selection on error
        select.value = originalValue;
    } finally {
        select.disabled = false;
    }
}

/**
 * Update device state in UI
 */
async function updateDeviceState(topicPrefix) {
    try {
        const device = await apiRequest(`/api/devices/${topicPrefix}`);

        if (device) {
            // Update brightness slider and value
            const slider = document.querySelector(`input[data-topic="${topicPrefix}"]`);
            if (slider) {
                slider.value = device.brightness;
                const valueSpan = slider.nextElementSibling;
                if (valueSpan) {
                    valueSpan.textContent = device.brightness;
                }
            }

            // Update info labels (dashboard view)
            const powerLabel = document.querySelector(`span[data-topic="${topicPrefix}"][data-field="power"]`);
            if (powerLabel) {
                powerLabel.textContent = device.power.toUpperCase();
            }

            const patternLabel = document.querySelector(`span[data-topic="${topicPrefix}"][data-field="pattern"]`);
            if (patternLabel) {
                patternLabel.textContent = device.pattern;
            }

            const brightnessLabel = document.querySelector(`span[data-topic="${topicPrefix}"][data-field="brightness"]`);
            if (brightnessLabel) {
                brightnessLabel.textContent = `${device.brightness}/255`;
            }

            // Update power button state
            const powerButton = document.querySelector(`button[data-topic="${topicPrefix}"][data-state]`);
            if (powerButton) {
                if (device.power === 'on') {
                    powerButton.classList.remove('btn-success');
                    powerButton.classList.add('btn-danger');
                    powerButton.setAttribute('data-state', 'off');
                    powerButton.textContent = 'Turn OFF';
                } else {
                    powerButton.classList.remove('btn-danger');
                    powerButton.classList.add('btn-success');
                    powerButton.setAttribute('data-state', 'on');
                    powerButton.textContent = 'Turn ON';
                }
                // Re-enable the button after state update
                powerButton.disabled = false;
            }

            // Update pattern selector
            const patternSelect = document.querySelector(`select[data-topic="${topicPrefix}"]`);
            if (patternSelect) {
                patternSelect.value = device.pattern;
                patternSelect.setAttribute('data-current', device.pattern);
            }
        }
    } catch (error) {
        // Silently fail - don't show error notification for background refresh
        console.error('Failed to update device state:', error);
    }
}

/**
 * Refresh device state (legacy function)
 */
async function refreshDevice(topicPrefix) {
    try {
        const data = await apiRequest(`/api/devices/${topicPrefix}`);

        if (data) {
            showNotification('Device state refreshed', 'success');
            updateDeviceState(topicPrefix);
            return data;
        }
    } catch (error) {
        // Error already shown by apiRequest
    }
}

/**
 * Refresh all devices (reload page)
 */
function refreshAll() {
    showNotification('Refreshing...', 'info');
    setTimeout(() => {
        location.reload();
    }, 500);
}
