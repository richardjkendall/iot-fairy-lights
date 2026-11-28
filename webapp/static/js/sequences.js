// Fairy Lights Controller - Sequence Management

let activeSequencePolling = {};
let editingSequenceId = null;

// ============================================================================
// Sequence Control Functions (for dashboard)
// ============================================================================

/**
 * Start a sequence on a device
 */
async function startSequence(select) {
    const topicPrefix = select.getAttribute('data-topic');
    const sequenceId = select.value;

    if (!sequenceId) {
        return;
    }

    try {
        const data = await apiRequest(`/api/devices/${topicPrefix}/sequence/start`, {
            method: 'POST',
            body: JSON.stringify({ sequence_id: sequenceId })
        });

        if (data.success) {
            showNotification(`Started sequence: ${data.sequence_name}`, 'success');
            startSequencePolling(topicPrefix);
            showSequenceStatus(topicPrefix);
        }
    } catch (error) {
        select.value = '';
    }
}

/**
 * Stop a running sequence
 */
async function stopSequence(topicPrefix) {
    try {
        const data = await apiRequest(`/api/devices/${topicPrefix}/sequence/stop`, {
            method: 'POST'
        });

        if (data.success) {
            showNotification('Sequence stopped', 'info');
            stopSequencePolling(topicPrefix);
            hideSequenceStatus(topicPrefix);
            // Reset the selector
            const select = document.querySelector(`select.sequence-select[data-topic="${topicPrefix}"]`);
            if (select) {
                select.value = '';
            }

            // Sync UI with current device state (pattern, brightness, etc.)
            // Wait a moment for the device to settle
            setTimeout(() => {
                updateDeviceState(topicPrefix);
            }, 500);
        }
    } catch (error) {
        // Error handled by apiRequest
    }
}

/**
 * Start polling for sequence status updates
 */
function startSequencePolling(topicPrefix) {
    // Stop any existing polling
    stopSequencePolling(topicPrefix);

    // Poll sequence status every 2 seconds
    activeSequencePolling[topicPrefix] = setInterval(async () => {
        try {
            const status = await apiRequest(`/api/devices/${topicPrefix}/sequence/status`);
            if (status && status.running) {
                updateSequenceProgress(topicPrefix, status);
            } else {
                // Sequence stopped or completed
                stopSequencePolling(topicPrefix);
                hideSequenceStatus(topicPrefix);

                // Reset the selector
                const select = document.querySelector(`select.sequence-select[data-topic="${topicPrefix}"]`);
                if (select) {
                    select.value = '';
                }

                // Sync UI with current device state
                setTimeout(() => {
                    updateDeviceState(topicPrefix);
                }, 500);
            }
        } catch (error) {
            // Sequence might have stopped
            stopSequencePolling(topicPrefix);
            hideSequenceStatus(topicPrefix);

            // Sync UI with current device state
            setTimeout(() => {
                updateDeviceState(topicPrefix);
            }, 500);
        }
    }, 2000);
}

/**
 * Stop polling for sequence status
 */
function stopSequencePolling(topicPrefix) {
    if (activeSequencePolling[topicPrefix]) {
        clearInterval(activeSequencePolling[topicPrefix]);
        delete activeSequencePolling[topicPrefix];
    }
}

/**
 * Update sequence progress UI
 */
function updateSequenceProgress(topicPrefix, status) {
    const statusDiv = document.querySelector(`.sequence-status[data-topic="${topicPrefix}"]`);
    if (!statusDiv) {
        return;
    }

    // Update progress bar
    const progress = (status.step_elapsed / status.step_duration) * 100;
    const progressFill = statusDiv.querySelector('.progress-fill');
    if (progressFill) {
        progressFill.style.width = `${Math.min(100, progress)}%`;
    }

    // Update text
    const nameSpan = statusDiv.querySelector('.sequence-name');
    const stepSpan = statusDiv.querySelector('.sequence-step');

    if (nameSpan) {
        nameSpan.textContent = status.sequence_name;
    }

    if (stepSpan) {
        stepSpan.textContent = `Step ${status.current_step + 1}/${status.total_steps}: ${status.current_pattern} (${status.step_elapsed}/${status.step_duration}s)`;
    }
}

/**
 * Show sequence status UI
 */
function showSequenceStatus(topicPrefix) {
    const statusDiv = document.querySelector(`.sequence-status[data-topic="${topicPrefix}"]`);
    if (statusDiv) {
        statusDiv.style.display = 'block';
    }

    // Hide the sequence selector
    const selectorGroup = document.querySelector(`.sequence-selector-group[data-topic="${topicPrefix}"]`);
    if (selectorGroup) {
        selectorGroup.style.display = 'none';
    }
}

/**
 * Hide sequence status UI
 */
function hideSequenceStatus(topicPrefix) {
    const statusDiv = document.querySelector(`.sequence-status[data-topic="${topicPrefix}"]`);
    if (statusDiv) {
        statusDiv.style.display = 'none';
    }

    // Show the sequence selector again
    const selectorGroup = document.querySelector(`.sequence-selector-group[data-topic="${topicPrefix}"]`);
    if (selectorGroup) {
        selectorGroup.style.display = 'block';
    }
}

// ============================================================================
// Sequence CRUD Functions
// ============================================================================

/**
 * Show the create sequence modal
 */
function showCreateSequence() {
    editingSequenceId = null;
    document.getElementById('editor-title').textContent = 'Create Sequence';
    document.getElementById('seq-id').value = '';
    document.getElementById('seq-name').value = '';
    document.getElementById('seq-description').value = '';
    document.getElementById('seq-loop').checked = false;
    document.getElementById('seq-auto-off').checked = false;
    document.getElementById('sequence-steps').innerHTML = '';

    // Add one default step
    addStep();

    document.getElementById('sequence-editor-modal').style.display = 'flex';
}

/**
 * Show the edit sequence modal
 */
async function editSequence(sequenceId) {
    try {
        const sequence = await apiRequest(`/api/sequences/${sequenceId}`);

        editingSequenceId = sequenceId;
        document.getElementById('editor-title').textContent = 'Edit Sequence';
        document.getElementById('seq-id').value = sequence.id;
        document.getElementById('seq-name').value = sequence.name;
        document.getElementById('seq-description').value = sequence.description || '';
        document.getElementById('seq-loop').checked = sequence.loop || false;
        document.getElementById('seq-auto-off').checked = sequence.auto_off || false;

        // Clear and populate steps
        document.getElementById('sequence-steps').innerHTML = '';
        sequence.steps.forEach(step => {
            addStep(step);
        });

        document.getElementById('sequence-editor-modal').style.display = 'flex';
    } catch (error) {
        // Error handled by apiRequest
    }
}

/**
 * Close the editor modal
 */
function closeEditor() {
    document.getElementById('sequence-editor-modal').style.display = 'none';
    editingSequenceId = null;
}

/**
 * Add a step to the sequence editor
 */
function addStep(stepData = null) {
    const template = document.getElementById('step-template');
    const stepsContainer = document.getElementById('sequence-steps');

    const stepElement = template.content.cloneNode(true);

    // Set step number
    const stepNumber = stepsContainer.children.length + 1;
    stepElement.querySelector('.step-number').textContent = `Step ${stepNumber}`;

    // Populate values if editing
    if (stepData) {
        stepElement.querySelector('.step-pattern').value = stepData.pattern || '';
        stepElement.querySelector('.step-duration').value = stepData.duration || 30;
        if (stepData.brightness) {
            stepElement.querySelector('.step-brightness').value = stepData.brightness;
        }
    }

    stepsContainer.appendChild(stepElement);
    updateStepNumbers();
}

/**
 * Remove a step from the sequence editor
 */
function removeStep(button) {
    const stepsContainer = document.getElementById('sequence-steps');
    if (stepsContainer.children.length <= 1) {
        showNotification('Sequence must have at least one step', 'error');
        return;
    }

    const stepEditor = button.closest('.sequence-step-editor');
    stepEditor.remove();
    updateStepNumbers();
}

/**
 * Move a step up in the sequence
 */
function moveStepUp(button) {
    const stepEditor = button.closest('.sequence-step-editor');
    const previousSibling = stepEditor.previousElementSibling;

    if (previousSibling) {
        stepEditor.parentNode.insertBefore(stepEditor, previousSibling);
        updateStepNumbers();
    }
}

/**
 * Move a step down in the sequence
 */
function moveStepDown(button) {
    const stepEditor = button.closest('.sequence-step-editor');
    const nextSibling = stepEditor.nextElementSibling;

    if (nextSibling) {
        stepEditor.parentNode.insertBefore(nextSibling, stepEditor);
        updateStepNumbers();
    }
}

/**
 * Update step numbers after reordering
 */
function updateStepNumbers() {
    const stepsContainer = document.getElementById('sequence-steps');
    const steps = stepsContainer.querySelectorAll('.sequence-step-editor');

    steps.forEach((step, index) => {
        step.querySelector('.step-number').textContent = `Step ${index + 1}`;
    });
}

/**
 * Gather step data from the editor
 */
function gatherSteps() {
    const stepsContainer = document.getElementById('sequence-steps');
    const stepElements = stepsContainer.querySelectorAll('.sequence-step-editor');

    const steps = [];
    stepElements.forEach(stepElement => {
        const pattern = stepElement.querySelector('.step-pattern').value;
        const duration = parseInt(stepElement.querySelector('.step-duration').value);
        const brightness = stepElement.querySelector('.step-brightness').value;

        const step = {
            pattern: pattern,
            duration: duration
        };

        if (brightness) {
            step.brightness = parseInt(brightness);
        }

        steps.push(step);
    });

    return steps;
}

/**
 * Validate sequence data
 */
function validateSequence(sequenceData) {
    if (!sequenceData.name || sequenceData.name.trim() === '') {
        throw new Error('Sequence name is required');
    }

    if (!sequenceData.steps || sequenceData.steps.length === 0) {
        throw new Error('Sequence must have at least one step');
    }

    for (let i = 0; i < sequenceData.steps.length; i++) {
        const step = sequenceData.steps[i];

        if (!step.pattern || step.pattern.trim() === '') {
            throw new Error(`Step ${i + 1}: Pattern is required`);
        }

        if (!step.duration || step.duration < 1) {
            throw new Error(`Step ${i + 1}: Duration must be at least 1 second`);
        }

        if (step.brightness !== undefined && (step.brightness < 0 || step.brightness > 255)) {
            throw new Error(`Step ${i + 1}: Brightness must be between 0 and 255`);
        }
    }

    return true;
}

/**
 * Save the sequence (create or update)
 */
async function saveSequence() {
    try {
        const name = document.getElementById('seq-name').value.trim();
        const description = document.getElementById('seq-description').value.trim();
        const loop = document.getElementById('seq-loop').checked;
        const autoOff = document.getElementById('seq-auto-off').checked;
        const steps = gatherSteps();

        // Generate ID from name if creating new sequence
        let id;
        if (editingSequenceId) {
            id = editingSequenceId;
        } else {
            id = name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
            if (!id) {
                id = 'sequence-' + Date.now();
            }
        }

        const sequenceData = {
            id: id,
            name: name,
            description: description,
            loop: loop,
            auto_off: autoOff,
            steps: steps
        };

        // Validate
        validateSequence(sequenceData);

        // Save
        if (editingSequenceId) {
            // Update existing
            await apiRequest(`/api/sequences/${id}`, {
                method: 'PUT',
                body: JSON.stringify(sequenceData)
            });
            showNotification('Sequence updated successfully!', 'success');
        } else {
            // Create new
            await apiRequest('/api/sequences', {
                method: 'POST',
                body: JSON.stringify(sequenceData)
            });
            showNotification('Sequence created successfully!', 'success');
        }

        closeEditor();

        // Reload page to show updated sequences
        setTimeout(() => {
            location.reload();
        }, 500);

    } catch (error) {
        if (error.message) {
            showNotification(error.message, 'error');
        }
        // Don't close the editor on error
    }
}

/**
 * Delete a sequence
 */
async function deleteSequence(sequenceId) {
    if (!confirm('Are you sure you want to delete this sequence? This cannot be undone.')) {
        return;
    }

    try {
        await apiRequest(`/api/sequences/${sequenceId}`, {
            method: 'DELETE'
        });

        showNotification('Sequence deleted successfully', 'success');

        // Reload page to show updated sequences
        setTimeout(() => {
            location.reload();
        }, 500);

    } catch (error) {
        // Error handled by apiRequest
    }
}

// Close modal when clicking outside
document.addEventListener('click', (e) => {
    const modal = document.getElementById('sequence-editor-modal');
    if (e.target === modal) {
        closeEditor();
    }
});

// Close modal on Escape key
document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
        const modal = document.getElementById('sequence-editor-modal');
        if (modal && modal.style.display !== 'none') {
            closeEditor();
        }
    }
});
