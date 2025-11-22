/* jshint esversion: 8 */
document.addEventListener("DOMContentLoaded", () => {
    // DOM elements
    const fileUpload = document.getElementById("file-upload");
    const yamlInput = document.getElementById("yaml-input");
    const validateBtn = document.getElementById("validate-btn");
    const implementBtn = document.getElementById("implement-btn");
    const clearBtn = document.getElementById("clear-btn");
    const logOutput = document.getElementById("log-output");
    const clearLogBtn = document.getElementById("clear-log-btn");
    const copyLogBtn = document.getElementById("copy-log-btn");
    const generateYmlBtn = document.getElementById("generate-yml-btn");
    const loadYmlBtn = document.getElementById("load-yml-btn");
    const downloadYmlBtn = document.getElementById("download-yml-btn");
    const progressBar = document.getElementById("progress-bar");
    const progressFill = document.getElementById("progress-fill");
    const statusDot = document.getElementById("status-dot");
    const statusText = document.getElementById("status-text");

    // Modal elements
    const generateModal = document.getElementById("generateModal");
    const loadModal = document.getElementById("loadModal");
    const modalClose = document.getElementById("modal-close");
    const modalCancelBtn = document.getElementById("modal-cancel-btn");
    const modalGenerateBtn = document.getElementById("modal-generate-btn");
    const loadModalClose = document.getElementById("load-modal-close");
    const loadModalCancelBtn = document.getElementById("load-modal-cancel-btn");
    const loadModalLoadBtn = document.getElementById("load-modal-load-btn");

    // Form elements
    const popQM = document.getElementById("pop-qm");
    const popType = document.getElementById("pop-type");
    const popName = document.getElementById("pop-name");
    const popPrefix = document.getElementById("pop-prefix");
    const popIncludeAuthrec = document.getElementById("pop-include-authrec");
    const loadQM = document.getElementById("load-qm");
    const loadType = document.getElementById("load-type");
    const loadPrefix = document.getElementById("load-prefix");

    let mqCommands = null;
    let currentYaml = "";

    // Utility functions
    function updateStatus(status, type = "info") {
        statusText.textContent = status;
        statusDot.className = `status-dot status-${type}`;
    }

    function updateProgress(percent) {
        progressFill.style.width = `${percent}%`;
    }

    function showLoading(button) {
        button.classList.add("loading");
        button.disabled = true;
    }

    function hideLoading(button) {
        button.classList.remove("loading");
        button.disabled = false;
    }

    function showModal(modal) {
        modal.style.display = "block";
        document.body.style.overflow = "hidden";
    }

    function hideModal(modal) {
        modal.style.display = "none";
        document.body.style.overflow = "auto";
    }

    function showMessage(modal, message, type = "error") {
        const messageEl = modal.querySelector(".modal-message");
        messageEl.textContent = message;
        messageEl.className = `modal-message ${type}`;
        messageEl.style.display = "block";
    }

    function hideMessage(modal) {
        const messageEl = modal.querySelector(".modal-message");
        messageEl.style.display = "none";
    }

    // Enhanced logging utility
    function log(message, type = "info") {
        const logEntry = document.createElement("div");
        logEntry.className = `log-entry log-${type}`;
        
        const timeSpan = document.createElement("span");
        timeSpan.className = "log-time";
        timeSpan.textContent = `[${new Date().toLocaleTimeString()}]`;
        
        const messageSpan = document.createElement("span");
        messageSpan.className = "log-message";
        messageSpan.textContent = message;
        
        logEntry.appendChild(timeSpan);
        logEntry.appendChild(messageSpan);
        
        logOutput.appendChild(logEntry);
        logOutput.scrollTop = logOutput.scrollHeight;
        
        console.log(`[LOG - ${type.toUpperCase()}]`, message);
    }

    // File upload handling
    fileUpload.addEventListener("change", (event) => {
        const file = event.target.files[0];
        if (!file) {
            log("No file selected.", "error");
            return;
        }
        
        log(`Selected file: ${file.name}`);
        const reader = new FileReader();
        reader.onload = (e) => {
            yamlInput.value = e.target.result;
            currentYaml = e.target.result;
            downloadYmlBtn.disabled = false;
            log(`File loaded successfully. Length: ${e.target.result.length}`, "success");
            updateStatus("File loaded", "success");
        };
        reader.readAsText(file);
    });

    // Drag and drop functionality
    const uploadArea = document.querySelector(".upload-btn");
    
    uploadArea.addEventListener("dragover", (e) => {
        e.preventDefault();
        uploadArea.style.borderColor = "#3498db";
        uploadArea.style.background = "rgba(52, 152, 219, 0.1)";
    });

    uploadArea.addEventListener("dragleave", (e) => {
        e.preventDefault();
        uploadArea.style.borderColor = "rgba(255, 255, 255, 0.3)";
        uploadArea.style.background = "transparent";
    });

    uploadArea.addEventListener("drop", (e) => {
        e.preventDefault();
        uploadArea.style.borderColor = "rgba(255, 255, 255, 0.3)";
        uploadArea.style.background = "transparent";
        
        const files = e.dataTransfer.files;
        if (files.length > 0) {
            const file = files[0];
            if (file.name.endsWith('.yml') || file.name.endsWith('.yaml')) {
                fileUpload.files = files;
                fileUpload.dispatchEvent(new Event('change'));
            } else {
                log("Please select a valid YAML file (.yml or .yaml)", "error");
            }
        }
    });

    // YAML input change handler
    yamlInput.addEventListener("input", () => {
        currentYaml = yamlInput.value;
        downloadYmlBtn.disabled = !currentYaml.trim();
    });

    // Validate button
    validateBtn.addEventListener("click", async () => {
        const yamlText = yamlInput.value.trim();
        if (!yamlText) {
            log("YAML input is empty.", "error");
            updateStatus("Validation failed - Empty input", "error");
            return;
        }

        log("YAML validation started...");
        updateStatus("Validating...", "warning");
        updateProgress(25);
        showLoading(validateBtn);
        implementBtn.disabled = true;

        try {
            const response = await fetch("/api/validate", {
                method: "POST",
                headers: { "Content-Type": "application/x-yaml" },
                body: yamlText,
            });

            updateProgress(75);
            const resText = await response.text();
            
            let result = {};
            try {
                result = JSON.parse(resText);
            } catch (e) {
                log("Validation API returned invalid JSON.", "error");
                updateStatus("Validation failed", "error");
                return;
            }

            if (response.ok && result.status === "success") {
                log(result.message, "success");
                mqCommands = result.mqsc_commands || "";
                
                if (mqCommands.trim().length > 0) {
                    implementBtn.disabled = false;
                    log(`Validation succeeded. MQSC commands generated.`, "success");
                    updateStatus("Validation successful", "success");
                } else {
                    implementBtn.disabled = true;
                    log("Validation succeeded but no MQSC commands generated.", "warning");
                    updateStatus("No changes needed", "info");
                }
            } else {
                mqCommands = null;
                implementBtn.disabled = true;
                log("Validation failed.", "error");
                updateStatus("Validation failed", "error");
                
                if (result.message) {
                    result.message.split(/\r?\n/).forEach(line => {
                        if (line.trim()) log(line, "error");
                    });
                }
            }
        } catch (e) {
            mqCommands = null;
            implementBtn.disabled = true;
            log("Failed to connect to validation API.", "error");
            log(`Validation error: ${e}`, "error");
            updateStatus("Connection failed", "error");
        } finally {
            hideLoading(validateBtn);
            updateProgress(100);
            setTimeout(() => updateProgress(0), 1000);
        }
    });

    // Implement button
    implementBtn.addEventListener("click", async () => {
        if (!mqCommands || mqCommands.trim().length === 0) {
            log("No validated MQSC commands found. Please validate first.", "error");
            return;
        }

        log("Implementation started...");
        updateStatus("Implementing...", "warning");
        updateProgress(25);
        showLoading(implementBtn);

        try {
            const response = await fetch("/api/implement", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ mqsc_commands: mqCommands }),
            });

            updateProgress(75);
            const resText = await response.text();
            
            let result;
            try {
                result = JSON.parse(resText);
            } catch (e) {
                log("Implementation API returned invalid JSON.", "error");
                updateStatus("Implementation failed", "error");
                return;
            }

            if (response.ok && result.status === "success") {
                log("Implementation succeeded!", "success");
                updateStatus("Implementation successful", "success");
                
                if (result.log) {
                    result.log.split(/\r?\n/).forEach(line => {
                        if (line.trim()) {
                            const logType = line.includes("❌") || line.includes("FAILED") ? "error" : line.includes("on Queue Manager") ? "success": "info";
                            log(line, logType);
                        }
                    });
                }
            } else {
                log("Implementation failed.", "error");
                updateStatus("Implementation failed", "error");
                
                if (result.log) {
                    result.log.split(/\r?\n/).forEach(line => {
                        if (line.trim()) {
                        let logType = "info";                
                        if (line.includes("error") || line.includes("FAILED")) {
                            logType = "error";
                        } else if (line.includes("on Queue Manager")) {
                            logType = "success";
                        }
                        log(line, logType);
                        }                   
                    });
                }
                if (result.message) log(result.message, "error");
            }
        } catch (e) {
            log("Failed to connect to implementation API.", "error");
            log(`Implementation error: ${e}`, "error");
            updateStatus("Connection failed", "error");
        } finally {
            hideLoading(implementBtn);
            updateProgress(100);
            setTimeout(() => updateProgress(0), 1000);
        }
    });

    // Clear button
    clearBtn.addEventListener("click", () => {
        yamlInput.value = "";
        currentYaml = "";
        mqCommands = null;
        implementBtn.disabled = true;
        downloadYmlBtn.disabled = true;
        log("YAML input cleared.", "info");
        updateStatus("Ready", "info");
    });

    // Clear log button
    clearLogBtn.addEventListener("click", () => {
        logOutput.innerHTML = "";
        log("Log cleared.", "info");
    });

    // Copy log button
    copyLogBtn.addEventListener("click", async () => {
        const logText = logOutput.innerText;
        try {
            await navigator.clipboard.writeText(logText);
            log("Log copied to clipboard.", "success");
        } catch (e) {
            log("Failed to copy log to clipboard.", "error");
        }
    });

    // Download YAML button
    downloadYmlBtn.addEventListener("click", () => {
        if (!currentYaml.trim()) {
            log("No YAML content to download.", "error");
            return;
        }

        const blob = new Blob([currentYaml], { type: "application/x-yaml" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `mq_config_${new Date().toISOString().slice(0, 10)}.yaml`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
        log("YAML file downloaded.", "success");
    });

    // Generate YAML functionality
    generateYmlBtn.addEventListener("click", () => {
        showModal(generateModal);
        hideMessage(generateModal);
        log("Generate YAML modal opened.");
    });

    modalClose.addEventListener("click", () => hideModal(generateModal));
    modalCancelBtn.addEventListener("click", () => hideModal(generateModal));

    modalGenerateBtn.addEventListener("click", async () => {
        hideMessage(generateModal);
        const qm = popQM.value;
        const type = popType.value;
        const name = popName.value.trim();
        const prefix = popPrefix.value.trim();
        const includeAuthrec = popIncludeAuthrec.checked;

        if (!qm || !type) {
            showMessage(generateModal, "Please select Queue Manager and Object Type.");
            return;
        }

        showLoading(modalGenerateBtn);
        log(`Generating YAML for QM=${qm}, Type=${type}, Name=${name || 'template'}`);

        try {
            const response = await fetch("/api/generate-yaml", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    qm, type, name, prefix, include_authrec: includeAuthrec
                }),
            });

            const result = await response.json();

            if (response.ok && result.status === "success") {
                const generatedYaml = result.yaml;
                yamlInput.value = generatedYaml;
                currentYaml = generatedYaml;
                downloadYmlBtn.disabled = false;
                
                hideModal(generateModal);
                log("YAML generated and loaded successfully.", "success");
                updateStatus("YAML generated", "success");
            } else {
                showMessage(generateModal, result.message || "Failed to generate YAML.");
                log(`YAML generation failed: ${result.message}`, "error");
            }
        } catch (e) {
            showMessage(generateModal, "Error generating YAML.");
            log(`Error during YAML generation: ${e}`, "error");
        } finally {
            hideLoading(modalGenerateBtn);
        }
    });

    // Load YAML functionality
    loadYmlBtn.addEventListener("click", () => {
        showModal(loadModal);
        hideMessage(loadModal);
        log("Load YAML modal opened.");
    });

    loadModalClose.addEventListener("click", () => hideModal(loadModal));
    loadModalCancelBtn.addEventListener("click", () => hideModal(loadModal));

    loadModalLoadBtn.addEventListener("click", async () => {
        hideMessage(loadModal);
        const qm = loadQM.value;
        const type = loadType.value;
        const prefix = loadPrefix.value;

        if (!qm) {
            showMessage(loadModal, "Please select a Queue Manager.");
            return;
        }

        showLoading(loadModalLoadBtn);
        log(`Loading YAML for QM=${qm}, Type=${type}, Prefix=${prefix || 'all'}`);

        try {
            const response = await fetch("/api/load-yaml", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ qm, type, prefix }),
            });

            const result = await response.json();

            if (response.ok && result.status === "success") {
                const loadedYaml = result.yaml;
                yamlInput.value = loadedYaml;
                currentYaml = loadedYaml;
                downloadYmlBtn.disabled = false;
                
                hideModal(loadModal);
                log("YAML loaded successfully.", "success");
                updateStatus("YAML loaded", "success");
            } else {
                showMessage(loadModal, result.message || "Failed to load YAML.");
                log(`YAML loading failed: ${result.message}`, "error");
            }
        } catch (e) {
            showMessage(loadModal, "Error loading YAML.");
            log(`Error during YAML loading: ${e}`, "error");
        } finally {
            hideLoading(loadModalLoadBtn);
        }
    });

    // Close modals when clicking outside
    window.addEventListener("click", (e) => {
        if (e.target === generateModal) hideModal(generateModal);
        if (e.target === loadModal) hideModal(loadModal);
    });

    // Initialize
    implementBtn.disabled = true;
    downloadYmlBtn.disabled = true;
    updateStatus("Ready", "info");
    
    // Set initial time
    const currentTimeElement = document.getElementById("current-time");
    if (currentTimeElement) {
        currentTimeElement.textContent = new Date().toLocaleTimeString();
    }
    
    log("IBM MQ Management Console initialized successfully.", "success");
});
