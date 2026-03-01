package com.jia.core.ipc

/**
 * AIDL Interface for IPC between JIA Android Service and Core
 * Defines the contract for cross-process communication
 */
interface IJiaCoreInterface {
    /**
     * Initialize the Core with configuration
     * @param config JSON configuration string
     * @return true if initialization successful
     */
    boolean initializeCore(String config);

    /**
     * Process a command from the Android side
     * @param commandType Type of command (WAKE_WORD, SCREEN_CONTEXT, HW_EVENT, etc.)
     * @param payload JSON payload with command data
     * @return Response from Core as JSON string
     */
    String processCommand(String commandType, String payload);

    /**
     * Send screen context to Core for processing
     * @param context JSON containing app info, UI tree, active elements
     */
    void updateScreenContext(String context);

    /**
     * Register callback for Core events
     */
    void registerCallback(IJiaCoreCallback callback);

    /**
     * Unregister callback
     */
    void unregisterCallback(IJiaCoreCallback callback);

    /**
     * Check Core health status
     */
    boolean isCoreHealthy();

    /**
     * Shutdown Core gracefully
     */
    void shutdownCore();
}
