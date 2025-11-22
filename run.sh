#!/bin/bash
set -e

QMGR_NAME=${MQ_QMGR_NAME}
CONFIG_FILE="/etc/mqm/config.mqsc"
QMGR_DIR="/var/mqm/qmgrs/${QMGR_NAME}"
MARKER_FILE="${QMGR_DIR}/.mq_config_applied"

# Create the queue manager if it doesn't already exist.
if [ ! -d "${QMGR_DIR}" ]; then
  echo "INFO: Creating queue manager ${QMGR_NAME}..."
  crtmqm -q "${QMGR_NAME}"
fi

# Apply initial configuration only if the marker file doesn't exist.
if [ -f "${CONFIG_FILE}" ] && [ ! -f "${MARKER_FILE}" ]; then
  echo "INFO: Performing one-time setup..."

  # Apply the general MQSC configuration
  echo "INFO: Starting QM temporarily to apply MQSC..."
  sudo cp -rf /tmp/ssl /var/mqm/qmgrs/${QMGR_NAME}/
  sudo chown -R mqm:mqm /var/mqm/qmgrs/${QMGR_NAME}/ssl/
  sudo useradd -g mqm appuser
  sudo chmod 755 /var/mqm/qmgrs/${QMGR_NAME}/ssl/*
  echo  "starting ${QMGR_NAME}"
  strmqm "${QMGR_NAME}"
  runmqsc "${QMGR_NAME}" < "${CONFIG_FILE}"
  echo "INFO: Stopping QM after applying MQSC."
  endmqm "${QMGR_NAME}"

  echo "INFO: One-time setup complete. Creating marker file."
  touch "${MARKER_FILE}"
fi
add_remote_qmgr() {
  local NAME=$1
  local QMGR=$2
  local SERVER_XML="/var/mqm/web/installations/Installation1/servers/mqweb/server.xml"

  if grep -q "<remoteQueueManager.*uniqueName=\"$NAME\"" "$SERVER_XML"; then
    echo "INFO: Remote QMGR $NAME already configured. Skipping."
  else
    echo "INFO: Adding remote QMGR $NAME..."
    setmqweb remote add -uniqueName "$NAME" -qmgrName "$QMGR" -ccdtURL "/var/mqm/web/installations/Installation1/ccdt.json"
  fi
}

# --- Main Runtime Start ---
echo "INFO: Starting all services for normal operation..."

# Start the queue manager
strmqm "${QMGR_NAME}"

# Ensure listener is running
if ! echo "DISPLAY LSSTATUS(LISTENER.TCP)" | runmqsc "${QMGR_NAME}" | grep -q "STATUS(RUNNING)"; then
  echo "INFO: Listener not running. Attempting to start LISTENER.TCP..."
  echo "START LISTENER(LISTENER.TCP)" | runmqsc "${QMGR_NAME}" || true
fi

# Start the web server if enabled
if [ "${MQ_ENABLE_EMBEDDED_WEB_SERVER}" = "1" ]; then
    if ! dspmqweb status | grep -q "MQWB1124I"; then
        echo "INFO: MQ Web Server not running. Starting it now..."
        setmqweb properties -k mqRestGatewayEnabled -v true
        setmqweb properties -k mqRestGatewayQmgr -v MQWEB
        cp /etc/mqm/web/installations/Installation1/servers/mqweb/mqwebuser.xml /var/mqm/web/installations/Installation1/servers/mqweb/mqwebuser.xml
        cp /etc/mqm/web/installations/Installation1/servers/mqweb/server.xml /var/mqm/web/installations/Installation1/servers/mqweb/server.xml
        cp /etc/mqm/ccdt.json /var/mqm/web/installations/Installation1/ccdt.json
        chmod 775 /var/mqm/web/installations/Installation1/ccdt.json
        add_remote_qmgr QM1 QM1
        add_remote_qmgr QM2 QM2
        add_remote_qmgr QM3 QM3
        add_remote_qmgr QM4 QM4
        strmqweb
    fi
fi

# Keep container alive
echo "INFO: All services started. Tailing logs to keep container alive."
tail -f "${QMGR_DIR}/errors/AMQERR01.LOG"