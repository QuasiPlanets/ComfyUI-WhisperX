// ComfyUI Live Transcription Widget Extension
// This extension handles real-time updates to the transcription widget

import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

app.registerExtension({
    name: "live.transcription.widget",
    async setup() {
        // Wait for the interface to be ready
        setTimeout(() => {
            this.setupTranscriptionWidget();
        }, 2000);
    },
    
    setupTranscriptionWidget() {
        console.log("[LiveTranscriptionWidget] Setting up transcription widget...");
        
        // Listen for WebSocket messages from the SimpleLiveTranscription node
        this.setupWebSocketListener();
        
        // Create custom widget renderer
        this.createWidgetRenderer();
        
        // Add CSS for better scrolling behavior
        this.addScrollCSS();
    },
    
    addScrollCSS() {
        const style = document.createElement('style');
        style.textContent = `
            .comfy-widget textarea {
                scroll-behavior: smooth !important;
                overflow-y: auto !important;
            }
        `;
        document.head.appendChild(style);
        console.log("[LiveTranscriptionWidget] Added scroll CSS");
    },
    
    setupWebSocketListener() {
        console.log("[LiveTranscriptionWidget] Attempting to connect to WebSocket...");
        
        // Get current hostname and port
        const currentHostname = window.location.hostname;
        const currentPort = window.location.port;
        
        console.log("[LiveTranscriptionWidget] Current hostname:", currentHostname);
        
        // Define possible WebSocket URLs (same as realtime_ui.js)
                    const possibleUrls = [
                `ws://${currentHostname}:8189`,  // Try exact hostname first
                `ws://localhost:8189`,
                `ws://127.0.0.1:8189`,
                `ws://0.0.0.0:8189`,
                `wss://${currentHostname}:8189`,
                `wss://localhost:8189`,
                `wss://127.0.0.1:8189`
            ];
        
        console.log("[LiveTranscriptionWidget] Available URLs:", possibleUrls);
        
        this.tryNextUrl(possibleUrls, 0);
    },
    
    tryNextUrl(urls, index) {
        if (index >= urls.length) {
            console.error("[LiveTranscriptionWidget] All WebSocket URLs failed");
            return;
        }
        
        const url = urls[index];
        console.log(`[LiveTranscriptionWidget] Trying URL ${index + 1}/${urls.length}: ${url}`);
        
        try {
            this.websocket = new WebSocket(url);
            
            this.websocket.onopen = () => {
                console.log(`[LiveTranscriptionWidget] WebSocket connected successfully to: ${url}`);
            };
            
            this.websocket.onmessage = (event) => {
                try {
                    const data = JSON.parse(event.data);
                    console.log("[LiveTranscriptionWidget] Received message:", data);
                    
                    if (data.type === 'transcription') {
                        console.log("[LiveTranscriptionWidget] Transcription received:", data.text);
                        this.updateTranscriptionWidget(data.text);
                    }
                } catch (error) {
                    console.error("[LiveTranscriptionWidget] Error parsing WebSocket message:", error);
                }
            };
            
            this.websocket.onclose = () => {
                console.log("[LiveTranscriptionWidget] WebSocket connection closed");
            };
            
            this.websocket.onerror = (error) => {
                console.error(`[LiveTranscriptionWidget] WebSocket error for ${url}:`, error);
                // Try next URL
                setTimeout(() => {
                    this.tryNextUrl(urls, index + 1);
                }, 500);
            };
            
        } catch (error) {
            console.error(`[LiveTranscriptionWidget] Error creating WebSocket for ${url}:`, error);
            // Try next URL
            setTimeout(() => {
                this.tryNextUrl(urls, index + 1);
            }, 500);
        }
    },
    
    createWidgetRenderer() {
        console.log("[LiveTranscriptionWidget] Setting up widget renderer...");
        // No floating display - only update node widgets
    },
    
    updateTranscriptionWidget(text) {
        console.log("[LiveTranscriptionWidget] Updating transcription display:", text);
        
        // Check for duplicate text to prevent multiple updates
        if (this.lastProcessedText === text) {
            console.log("[LiveTranscriptionWidget] Duplicate text detected, skipping:", text);
            return;
        }
        
        // Store the last processed text to prevent duplicates
        this.lastProcessedText = text;
        
        // Update any SimpleLiveTranscription nodes
        try {
            const nodes = app.graph._nodes_by_id;
            console.log("[LiveTranscriptionWidget] Available nodes:", Object.keys(nodes));
            
            for (const nodeId in nodes) {
                const node = nodes[nodeId];
                console.log("[LiveTranscriptionWidget] Checking node:", node.type, nodeId);
                
                if (node.type === 'SimpleLiveTranscription') {
                    console.log("[LiveTranscriptionWidget] Found SimpleLiveTranscription node:", nodeId);
                    console.log("[LiveTranscriptionWidget] Node widgets:", node.widgets);
                    
                    // Update the node's transcription display
                    if (node.widgets && node.widgets.length > 0) {
                        // Find the transcription display widget
                        const transcriptionWidget = node.widgets.find(widget => 
                            widget.name === 'transcription_display'
                        );
                        
                        if (transcriptionWidget) {
                            console.log("[LiveTranscriptionWidget] Found transcription widget:", transcriptionWidget);
                            
                            // Append new text with timestamp
                            const timestamp = new Date().toLocaleTimeString();
                            const newLine = `[${timestamp}] ${text}`;
                            
                            // Update the widget value
                            const existingText = transcriptionWidget.value || '';
                            if (!existingText || existingText === 'Click microphone button to start recording...') {
                                transcriptionWidget.value = newLine;
                            } else {
                                transcriptionWidget.value += '\n' + newLine;
                            }
                            
                            // Trigger ComfyUI's widget update
                            if (transcriptionWidget.callback) {
                                transcriptionWidget.callback(transcriptionWidget.value);
                            }
                            
                            // Force ComfyUI to redraw
                            if (app.graph) {
                                app.graph.setDirtyCanvas(true);
                            }
                            
                            // Multiple auto-scroll attempts with different timing
                            this.forceScrollToBottom();
                            
                            console.log("[LiveTranscriptionWidget] Updated node widget:", text);
                        } else {
                            console.log("[LiveTranscriptionWidget] No transcription widget found in node");
                            console.log("[LiveTranscriptionWidget] Available widgets:", node.widgets.map(w => w.name));
                        }
                    } else {
                        console.log("[LiveTranscriptionWidget] No widgets found in node");
                    }
                }
            }
        } catch (error) {
            console.error("[LiveTranscriptionWidget] Error updating node widgets:", error);
        }
    },
    
    forceScrollToBottom() {
        // Multiple attempts with different timing
        setTimeout(() => {
            this.autoScrollToBottom();
        }, 100);
        
        setTimeout(() => {
            this.autoScrollToBottom();
        }, 500);
        
        setTimeout(() => {
            this.autoScrollToBottom();
        }, 1000);
        
        setTimeout(() => {
            this.autoScrollToBottom();
        }, 2000);
    },
    
    autoScrollToBottom() {
        try {
            console.log("[LiveTranscriptionWidget] Attempting to auto-scroll...");
            
            // Direct approach: Find all textareas and scroll the one with our content
            const allTextareas = document.querySelectorAll('textarea');
            console.log("[LiveTranscriptionWidget] Found textareas:", allTextareas.length);
            
            let targetTextarea = null;
            
            // Look for textarea with our transcription content
            for (const textarea of allTextareas) {
                if (textarea.value && textarea.value.includes('Click microphone button to start recording...')) {
                    targetTextarea = textarea;
                    console.log("[LiveTranscriptionWidget] Found transcription textarea");
                    break;
                }
            }
            
            // If not found, use the last textarea (most likely our widget)
            if (!targetTextarea && allTextareas.length > 0) {
                targetTextarea = allTextareas[allTextareas.length - 1];
                console.log("[LiveTranscriptionWidget] Using last textarea");
            }
            
            if (targetTextarea) {
                // Force scroll to bottom
                targetTextarea.scrollTop = targetTextarea.scrollHeight;
                console.log("[LiveTranscriptionWidget] Successfully auto-scrolled to bottom");
                
                // Also try to trigger a redraw
                targetTextarea.style.height = targetTextarea.style.height; // Force reflow
                
                // Try to focus the textarea to ensure it's visible
                targetTextarea.focus();
            } else {
                console.log("[LiveTranscriptionWidget] No textarea found");
            }
        } catch (error) {
            console.error("[LiveTranscriptionWidget] Error auto-scrolling:", error);
        }
    }
}); 