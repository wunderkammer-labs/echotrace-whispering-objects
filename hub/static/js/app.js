(function () {
    'use strict';

    const FLASH_STORAGE_KEY = 'echotrace.flash';
    const FLASH_AUTO_DISMISS = 4000;

    function ready(fn) {
        if (document.readyState !== 'loading') {
            fn();
            return;
        }
        document.addEventListener('DOMContentLoaded', fn);
    }

    ready(function () {
        const flash = document.querySelector('[data-flash]');
        const body = document.body;
        const sidebar = document.getElementById('app-sidebar');
        const navToggles = Array.from(document.querySelectorAll('[data-nav-toggle]'));
        const navClosers = Array.from(document.querySelectorAll('[data-nav-close]'));

        restoreFlash();
        bindResponsiveNav();
        bindDetailAnimations();
        bindApiForms();

        function bindDetailAnimations() {
            document.querySelectorAll('details.advanced-panel, details.action-disclosure').forEach((detail) => {
                detail.addEventListener('toggle', () => {
                    if (detail.open) {
                        const content = Array.from(detail.children).filter(
                            (child) => child !== detail.querySelector('summary')
                        );
                        content.forEach((el) => {
                            el.style.opacity = '0';
                            el.style.transform = 'translateY(-4px)';
                            requestAnimationFrame(() => {
                                el.style.transition = 'opacity 200ms ease, transform 200ms ease';
                                el.style.opacity = '1';
                                el.style.transform = 'translateY(0)';
                            });
                        });
                    }
                });
            });
        }

        function bindResponsiveNav() {
            if (!sidebar || navToggles.length === 0) {
                return;
            }

            navToggles.forEach((toggle) => {
                toggle.addEventListener('click', () => {
                    setNavState(!body.classList.contains('nav-open'));
                });
            });

            navClosers.forEach((closer) => {
                closer.addEventListener('click', () => {
                    setNavState(false);
                });
            });

            sidebar.querySelectorAll('a').forEach((link) => {
                link.addEventListener('click', () => {
                    if (window.matchMedia('(max-width: 980px)').matches) {
                        setNavState(false);
                    }
                });
            });

            document.addEventListener('keydown', (event) => {
                if (event.key === 'Escape') {
                    setNavState(false);
                }
            });
        }

        function setNavState(isOpen) {
            body.classList.toggle('nav-open', isOpen);
            navToggles.forEach((toggle) => {
                toggle.setAttribute('aria-expanded', String(isOpen));
            });
        }

        function restoreFlash() {
            const stored = sessionStorage.getItem(FLASH_STORAGE_KEY);
            if (!stored) {
                return;
            }
            sessionStorage.removeItem(FLASH_STORAGE_KEY);
            try {
                const parsed = JSON.parse(stored);
                if (parsed && parsed.message) {
                    setFlash(parsed.message, parsed.level || 'info');
                }
            } catch (_error) {
                sessionStorage.removeItem(FLASH_STORAGE_KEY);
            }
        }

        function persistFlash(message, level) {
            sessionStorage.setItem(
                FLASH_STORAGE_KEY,
                JSON.stringify({ message, level })
            );
        }

        /**
         * Display a flash message to the user with optional auto-dismiss.
         * @param {string} message - The message text to display.
         * @param {'info'|'success'|'error'} [level='info'] - Visual style level.
         */
        function setFlash(message, level = 'info') {
            if (!flash) {
                return;
            }
            flash.textContent = message;
            flash.classList.remove('error', 'success');
            if (level === 'error') {
                flash.classList.add('error');
            } else if (level === 'success') {
                flash.classList.add('success');
            }
            flash.style.display = message ? 'block' : 'none';

            if (level !== 'error') {
                setTimeout(() => {
                    if (flash.textContent === message) {
                        flash.style.opacity = '0';
                        setTimeout(() => {
                            flash.style.display = 'none';
                            flash.style.opacity = '';
                        }, 300);
                    }
                }, FLASH_AUTO_DISMISS);
            }
        }

        function setLocalFeedback(form, message, level = 'info') {
            let feedback = form.nextElementSibling;
            if (!feedback || !feedback.classList.contains('form-feedback')) {
                feedback = document.createElement('p');
                feedback.className = 'form-feedback';
                feedback.setAttribute('role', 'status');
                feedback.setAttribute('aria-live', 'polite');
                form.insertAdjacentElement('afterend', feedback);
            }
            feedback.textContent = message;
            feedback.classList.remove('error', 'success');
            if (level === 'error') {
                feedback.classList.add('error');
            } else if (level === 'success') {
                feedback.classList.add('success');
            }

            if (level !== 'error') {
                setTimeout(() => {
                    feedback.textContent = '';
                    feedback.classList.remove('success', 'error');
                }, FLASH_AUTO_DISMISS);
            }
        }

        function clearLocalFeedback(form) {
            const feedback = form.nextElementSibling;
            if (feedback && feedback.classList.contains('form-feedback')) {
                feedback.textContent = '';
                feedback.classList.remove('error', 'success');
            }
        }

        function setBusyState(form, isBusy) {
            form.classList.toggle('is-busy', isBusy);
            const buttons = form.querySelectorAll('button[type="submit"], button:not([type])');
            buttons.forEach((button, index) => {
                const currentLabel = button.textContent ? button.textContent.trim() : 'Working';
                if (!button.dataset.originalLabel) {
                    button.dataset.originalLabel = currentLabel;
                }
                button.disabled = isBusy;
                if (index === 0) {
                    button.textContent = isBusy ? 'Working\u2026' : (button.dataset.originalLabel || currentLabel);
                }
            });
        }

        /**
         * Handle form submission by sending an AJAX request to the configured API endpoint.
         * Reads form data, applies type coercion based on dataset attributes, and displays results.
         * @param {Event} event - The submit event from the form element.
         */
        async function submitApiForm(event) {
            event.preventDefault();
            const form = event.currentTarget;
            clearLocalFeedback(form);

            const endpoint = form.dataset.api;
            if (!endpoint) {
                setFlash('Missing API endpoint.', 'error');
                setLocalFeedback(form, 'Missing API endpoint.', 'error');
                return;
            }

            const method = (form.dataset.method || form.getAttribute('method') || 'post').toUpperCase();
            const body = buildRequestBody(form);
            if (body === null) {
                return;
            }

            setBusyState(form, true);

            try {
                const response = await fetch(new URL(endpoint, window.location.origin).href, {
                    method,
                    headers: {
                        'Accept': 'application/json',
                        'Content-Type': 'application/json'
                    },
                    body: method === 'GET' ? undefined : JSON.stringify(body)
                });

                if (!response.ok) {
                    const errorMessage = await extractErrorMessage(response);
                    setFlash(errorMessage, 'error');
                    setLocalFeedback(form, errorMessage, 'error');
                    return;
                }

                let successMessage = form.dataset.successMessage || `${deriveActionLabel(form)} completed.`;
                const contentType = response.headers.get('content-type') || '';
                if (contentType.includes('application/json')) {
                    const data = await response.json();
                    successMessage = form.dataset.successMessage || data.message || successMessage;
                }

                if (form.dataset.refresh === 'true') {
                    persistFlash(successMessage, 'success');
                    window.location.reload();
                    return;
                }

                setFlash(successMessage, 'success');
                setLocalFeedback(form, successMessage, 'success');
                if (form.dataset.clear === 'true') {
                    form.reset();
                }
            } catch (error) {
                setFlash('Network error while contacting the hub.', 'error');
                setLocalFeedback(form, 'Network error while contacting the hub.', 'error');
                console.error(error);
            } finally {
                setBusyState(form, false);
            }
        }

        /**
         * Build a JSON payload from form field values with type coercion.
         * Supports boolean, integer, float, JSON, and list field types via dataset attributes.
         * @param {HTMLFormElement} form - The form element to serialize.
         * @returns {object|null} The constructed payload object, or null on validation error.
         */
        function buildRequestBody(form) {
            const booleanFields = extractCsv(form.dataset.booleans);
            const jsonFields = extractCsv(form.dataset.jsonFields);
            const listFields = extractCsv(form.dataset.listFields);
            const intFields = extractCsv(form.dataset.ints);
            const floatFields = extractCsv(form.dataset.floats);
            const wrapKey = form.dataset.wrap || null;
            const payload = {};
            const formData = new FormData(form);

            try {
                formData.forEach((value, key) => {
                    if (value === null || value === undefined || value === '') {
                        return;
                    }

                    if (jsonFields.includes(key)) {
                        const parsed = value ? JSON.parse(value) : {};
                        setNestedValue(payload, key, parsed);
                        return;
                    }

                    if (listFields.includes(key)) {
                        const parsedList = String(value)
                            .split(/\n|,/)
                            .map((item) => item.trim())
                            .filter(Boolean);
                        setNestedValue(payload, key, parsedList);
                        return;
                    }

                    if (booleanFields.includes(key)) {
                        const booleanValue = value === 'true' || value === 'on' || value === '1';
                        setNestedValue(payload, key, booleanValue);
                        return;
                    }

                    if (intFields.includes(key)) {
                        const parsedInt = parseInt(String(value), 10);
                        if (Number.isNaN(parsedInt)) {
                            throw new Error(`Field ${key} requires an integer.`);
                        }
                        setNestedValue(payload, key, parsedInt);
                        return;
                    }

                    if (floatFields.includes(key)) {
                        const parsedFloat = parseFloat(String(value));
                        if (Number.isNaN(parsedFloat)) {
                            throw new Error(`Field ${key} requires a number.`);
                        }
                        setNestedValue(payload, key, parsedFloat);
                        return;
                    }

                    setNestedValue(payload, key, value);
                });
            } catch (error) {
                const message = error instanceof Error ? error.message : 'Invalid form value.';
                setFlash(message, 'error');
                setLocalFeedback(form, message, 'error');
                return null;
            }

            booleanFields.forEach((field) => {
                if (!hasNestedValue(payload, field)) {
                    setNestedValue(payload, field, false);
                }
            });

            if (!wrapKey) {
                return payload;
            }
            return { [wrapKey]: payload };
        }

        function setNestedValue(target, path, value) {
            const parts = path.split('.');
            let current = target;
            for (let index = 0; index < parts.length - 1; index += 1) {
                const part = parts[index];
                if (!(part in current) || typeof current[part] !== 'object' || current[part] === null) {
                    current[part] = {};
                }
                current = current[part];
            }
            current[parts[parts.length - 1]] = value;
        }

        function hasNestedValue(target, path) {
            const parts = path.split('.');
            let current = target;
            for (let index = 0; index < parts.length; index += 1) {
                const part = parts[index];
                if (!(part in current)) {
                    return false;
                }
                current = current[part];
            }
            return true;
        }

        function extractCsv(value) {
            if (!value) {
                return [];
            }
            return value
                .split(',')
                .map((item) => item.trim())
                .filter(Boolean);
        }

        async function extractErrorMessage(response) {
            const contentType = response.headers.get('content-type') || '';
            if (contentType.includes('application/json')) {
                try {
                    const data = await response.json();
                    return data.message || data.description || 'Request failed.';
                } catch (_error) {
                    return 'Request failed.';
                }
            }

            const text = (await response.text()).trim();
            const bodyMatch = text.match(/<p>(.*?)<\/p>/i);
            if (bodyMatch) {
                return bodyMatch[1];
            }
            return text || 'Request failed.';
        }

        function deriveActionLabel(form) {
            const submitButton = form.querySelector('button[type="submit"], button:not([type])');
            if (submitButton && submitButton.textContent) {
                return submitButton.textContent.trim();
            }
            return 'Request';
        }

        function bindApiForms() {
            document.querySelectorAll('form[data-api]').forEach((form) => {
                form.addEventListener('submit', submitApiForm);
            });
        }

        // --- Node config form ---------------------------------------------------

        const configFieldMap = [
            { inputId: 'cfg-node-id', name: 'node_id' },
            { inputId: 'cfg-role', name: 'role' },
            { inputId: 'cfg-led-pin', name: 'gpio.led_pin' },
            { inputId: 'cfg-haptic-pin', name: 'gpio.haptic_pin' },
            { inputId: 'cfg-prox-min', name: 'proximity.min_mm' },
            { inputId: 'cfg-prox-max', name: 'proximity.max_mm' },
            { inputId: 'cfg-story-threshold', name: 'proximity.story_threshold_mm' },
            { inputId: 'cfg-hysteresis', name: 'proximity.hysteresis_mm' },
            { inputId: 'cfg-volume', name: 'audio.volume' },
            { inputId: 'cfg-pace', name: 'accessibility.pace' },
            { inputId: 'cfg-repeat', name: 'accessibility.repeat' },
        ];

        function getFieldValue(input) {
            if (!input || !input.name) {return undefined;}
            const val = input.value.trim();
            if (val === '') {return undefined;}
            // Try numeric conversion for number-type inputs
            if (input.type === 'number') {
                const num = Number(val);
                return Number.isNaN(num) ? val : num;
            }
            return val;
        }

        function buildConfigObject() {
            const obj = {};
            configFieldMap.forEach(({ inputId, name }) => {
                const input = document.getElementById(inputId);
                if (!input) {return;}
                const value = getFieldValue(input);
                if (value !== undefined) {
                    setNestedValue(obj, name, value);
                }
            });
            // Also grab the hidden node_id field
            const nodeIdInput = document.getElementById('config-node-id');
            if (nodeIdInput && nodeIdInput.value) {
                obj.node_id = nodeIdInput.value;
            }
            return obj;
        }

        function populateFormFromConfig(config, nodeId) {
            if (!config || typeof config !== 'object') {return;}
            configFieldMap.forEach(({ inputId, name }) => {
                const input = document.getElementById(inputId);
                if (!input) {return;}
                const val = getNestedValue(config, name);
                if (val !== undefined && val !== null) {
                    input.value = String(val);
                } else {
                    input.value = '';
                }
            });
            const nodeIdInput = document.getElementById('config-node-id');
            if (nodeIdInput) {
                nodeIdInput.value = nodeId || '';
            }
        }

        function getNestedValue(target, path) {
            if (!target || typeof target !== 'object') {return undefined;}
            const parts = path.split('.');
            let current = target;
            for (const part of parts) {
                if (!(part in current)) {return undefined;}
                current = current[part];
            }
            return current;
        }

        async function loadNodeConfig(nodeId) {
            const feedbackEl = document.getElementById('config-feedback');
            const pushBtn = document.getElementById('push-config-btn');
            if (!nodeId || !feedbackEl || !pushBtn) {return;}

            try {
                const url = `/api/node-config/${encodeURIComponent(nodeId)}/current`;
                const response = await fetch(url, {
                    headers: { 'Accept': 'application/json' }
                });

                if (!response.ok) {
                    feedbackEl.textContent = 'No configuration found for this object yet.';
                    feedbackEl.className = 'form-feedback error';
                    pushBtn.disabled = true;
                    return;
                }

                const data = await response.json();
                populateFormFromConfig(data.config, data.node_id);
                clearFieldFeedback();
            } catch (_error) {
                feedbackEl.textContent = 'Could not load configuration. Try again.';
                feedbackEl.className = 'form-feedback error';
                pushBtn.disabled = true;
            }
        }

        function clearFieldFeedback() {
            configFieldMap.forEach(({ inputId }) => {
                const input = document.getElementById(inputId);
                if (input) {
                    input.classList.remove('field-valid', 'field-invalid');
                    input.removeAttribute('aria-describedby');
                }
            });
        }

        async function validateNodeConfigForm() {
            const feedbackEl = document.getElementById('config-feedback');
            const pushBtn = document.getElementById('push-config-btn');
            if (!feedbackEl || !pushBtn) {return;}

            const configObj = buildConfigObject();
            const nodeIdInput = document.getElementById('config-select');
            const nodeId = nodeIdInput ? nodeIdInput.value : '';

            try {
                const response = await fetch('/api/node-config/validate', {
                    method: 'POST',
                    headers: {
                        'Accept': 'application/json',
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({ node_id: nodeId, config: configObj })
                });

                if (!response.ok) {
                    feedbackEl.textContent = 'Validation request failed. Please try again.';
                    feedbackEl.className = 'form-feedback error';
                    pushBtn.disabled = true;
                    return;
                }

                const data = await response.json();
                if (data.valid && data.errors.length === 0) {
                    clearFieldFeedback();
                    feedbackEl.textContent = data.message || 'Configuration is valid and ready to push.';
                    feedbackEl.className = 'form-feedback success';
                    pushBtn.disabled = false;
                } else {
                    feedbackEl.textContent = data.errors[0] || 'Please fix the errors below.';
                    feedbackEl.className = 'form-feedback error';
                    pushBtn.disabled = true;

                    // Show individual field errors if available
                    configFieldMap.forEach(({ inputId }) => {
                        const input = document.getElementById(inputId);
                        if (input) {
                            input.classList.remove('field-valid', 'field-invalid');
                        }
                    });
                }
            } catch (_error) {
                feedbackEl.textContent = 'Could not validate configuration. Try again.';
                feedbackEl.className = 'form-feedback error';
                pushBtn.disabled = true;
            }
        }

        function bindNodeConfigForm() {
            const selectEl = document.getElementById('config-select');
            if (!selectEl) {return;}

            // Load config when node is selected
            selectEl.addEventListener('change', () => {
                loadNodeConfig(selectEl.value);
            });

            // Validate on blur for each field
            configFieldMap.forEach(({ inputId }) => {
                const input = document.getElementById(inputId);
                if (input) {
                    input.addEventListener('blur', validateNodeConfigForm);
                }
            });
        }

        bindNodeConfigForm();
    });
})();
