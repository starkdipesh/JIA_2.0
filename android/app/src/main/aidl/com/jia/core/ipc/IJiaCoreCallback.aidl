package com.jia.core.ipc

/**
 * Callback interface for Core-to-Android communication
 */
interface IJiaCoreCallback {
    /**
     * Called when Core has a response or action to execute
     * @param actionType Type of action (SHOW_UI, EXECUTE_CMD, HARDWARE_CTRL, etc.)
     * @param payload JSON payload with action data
     */
    void onCoreResponse(String actionType, String payload);

    /**
     * Called when Core detects a wake word
     * @param confidence Confidence score 0.0-1.0
     */
    void onWakeWordDetected(float confidence);

    /**
     * Called when Core requires user input
     */
    void onRequestUserInput(String prompt);

    /**
     * Called for error handling
     */
    void onError(int errorCode, String errorMessage);
}
