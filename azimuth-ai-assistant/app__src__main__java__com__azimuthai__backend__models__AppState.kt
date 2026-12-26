package com.azimuthai.backend.models

/**
 * Represents the global application state
 */
data class AppState(
    val isInitialized: Boolean = false,
    val isAuthenticated: Boolean = false,
    val isLoading: Boolean = false,
    val theme: String = "system", // system, light, dark
    val language: String = "en",
    val settings: UserSettings = UserSettings(),
    val availableModels: List<AIModel> = emptyList(),
    val activeModel: AIModel? = null,
    val currentChat: ChatSession? = null,
    val chatHistory: List<ChatSession> = emptyList(),
    val memoryPath: String? = null,
    val voiceSettings: VoiceSettings = VoiceSettings(),
    val privacySettings: PrivacySettings = PrivacySettings()
)

/**
 * User settings and preferences
 */
data class UserSettings(
    val userId: String = "",
    val username: String = "",
    val email: String = "",
    val theme: String = "system",
    val language: String = "en",
    val notificationsEnabled: Boolean = true,
    val autoSaveChat: Boolean = true,
    val sendUsageData: Boolean = false, // Privacy: disabled by default
    val analyticsEnabled: Boolean = false, // Privacy: disabled by default
    val modelSettings: ModelSettings = ModelSettings(),
    val privacyLevel: PrivacyLevel = PrivacyLevel.MAXIMUM
)

/**
 * AI Model configuration
 */
data class AIModel(
    val id: String,
    val name: String,
    val description: String,
    val version: String,
    val type: ModelType,
    val size: Long,
    val path: String,
    val isDownloaded: Boolean = false,
    val isActive: Boolean = false,
    val capabilities: List<ModelCapability> = emptyList(),
    val parameters: Map<String, Any> = emptyMap(),
    val downloadUrl: String? = null,
    val checksum: String? = null
)

/**
 * Model types
 */
enum class ModelType {
    LLAMA,
    GPT,
    CUSTOM,
    FINE_TUNED
}

/**
 * Model capabilities
 */
enum class ModelCapability {
    TEXT_GENERATION,
    CODE_GENERATION,
    IMAGE_GENERATION,
    VOICE_PROCESSING,
    WEB_SEARCH,
    MEMORY_MANAGEMENT,
    FUNCTION_CALLING,
    MULTILINGUAL
}

/**
 * Chat session data
 */
data class ChatSession(
    val id: String,
    val title: String,
    val modelId: String,
    val messages: List<ChatMessage> = emptyList(),
    val createdAt: Long = System.currentTimeMillis(),
    val updatedAt: Long = System.currentTimeMillis(),
    val isActive: Boolean = true,
    val metadata: Map<String, Any> = emptyMap()
)

/**
 * Chat message data
 */
data class ChatMessage(
    val id: String,
    val sessionId: String,
    val role: MessageRole,
    val content: String,
    val timestamp: Long = System.currentTimeMillis(),
    val attachments: List<MessageAttachment> = emptyList(),
    val metadata: Map<String, Any> = emptyMap()
)

/**
 * Message role
 */
enum class MessageRole {
    USER,
    ASSISTANT,
    SYSTEM,
    TOOL
}

/**
 * Message attachment
 */
data class MessageAttachment(
    val id: String,
    val type: AttachmentType,
    val uri: String,
    val name: String,
    val size: Long,
    val metadata: Map<String, Any> = emptyMap()
)

/**
 * Attachment types
 */
enum class AttachmentType {
    IMAGE,
    VIDEO,
    AUDIO,
    DOCUMENT,
    CODE,
    URL
}

/**
 * Model settings
 */
data class ModelSettings(
    val maxTokens: Int = 4096,
    val temperature: Float = 0.7f,
    val topP: Float = 0.9f,
    val topK: Int = 40,
    val frequencyPenalty: Float = 0.0f,
    val presencePenalty: Float = 0.0f,
    val stopSequences: List<String> = emptyList(),
    val contextLength: Int = 8192,
    val batchSize: Int = 512,
    val useGPU: Boolean = true,
    val useMlock: Boolean = false,
    val useMemoryMap: Boolean = true,
    val ropeFreqBase: Float = 10000.0f,
    val ropeFreqScale: Float = 1.0f
)

/**
 * Voice settings
 */
data class VoiceSettings(
    val enabled: Boolean = true,
    val inputDevice: String = "default",
    val outputDevice: String = "default",
    val sampleRate: Int = 16000,
    val channels: Int = 1,
    val bitDepth: Int = 16,
    val voiceId: String = "default",
    val voiceName: String = "Default Voice",
    val language: String = "en-US",
    val speed: Float = 1.0f,
    val pitch: Float = 1.0f,
    val volume: Float = 1.0f,
    val noiseSuppression: Boolean = true,
    val echoCancellation: Boolean = true,
    val autoGainControl: Boolean = true,
    val voiceActivation: Boolean = true,
    val voiceActivationThreshold: Float = 0.5f,
    val pushToTalk: Boolean = false,
    val pushToTalkKey: String = "space"
)

/**
 * Privacy settings
 */
data class PrivacySettings(
    val encryptionEnabled: Boolean = true,
    val localProcessingOnly: Boolean = true,
    val noDataCollection: Boolean = true,
    val noAnalytics: Boolean = true,
    val noCrashReporting: Boolean = true,
    val secureMemory: Boolean = true,
    val wipeOnExit: Boolean = false,
    val passwordProtected: Boolean = false,
    val biometricAuth: Boolean = false,
    val torEnabled: Boolean = false,
    val proxyEnabled: Boolean = false,
    val proxyHost: String = "",
    val proxyPort: Int = 0,
    val dnsOverHttps: Boolean = false,
    val customDnsServers: List<String> = emptyList()
)

/**
 * Privacy levels
 */
enum class PrivacyLevel {
    MINIMAL,
    STANDARD,
    ENHANCED,
    MAXIMUM
}

/**
 * Web search result
 */
data class WebSearchResult(
    val title: String,
    val url: String,
    val snippet: String,
    val timestamp: Long = System.currentTimeMillis()
)

/**
 * Image generation request
 */
data class ImageGenerationRequest(
    val prompt: String,
    val negativePrompt: String = "",
    val width: Int = 512,
    val height: Int = 512,
    val steps: Int = 20,
    val cfgScale: Float = 7.0f,
    val sampler: String = "DPM++ 2M Karras",
    val seed: Long = -1,
    val model: String = "v1-5-pruned-emaonly",
    val loras: List<LoraConfig> = emptyList(),
    val embeddings: List<String> = emptyList()
)

/**
 * LoRA configuration
 */
data class LoraConfig(
    val name: String,
    val weight: Float = 1.0f
)

/**
 * Video generation request
 */
data class VideoGenerationRequest(
    val prompt: String,
    val negativePrompt: String = "",
    val width: Int = 512,
    val height: Int = 512,
    val fps: Int = 24,
    val duration: Float = 2.0f,
    var steps: Int = 20,
    val cfgScale: Float = 7.0f,
    val sampler: String = "DPM++ 2M Karras",
    val seed: Long = -1,
    val model: String = "animatediff"
)

/**
 * Agent configuration
 */
data class AgentConfig(
    val id: String,
    val name: String,
    val description: String,
    val modelId: String,
    val systemPrompt: String,
    val tools: List<String> = emptyList(),
    val capabilities: List<String> = emptyList(),
    val personality: PersonalityTraits = PersonalityTraits(),
    val memory: AgentMemory = AgentMemory(),
    val customInstructions: List<String> = emptyList()
)

/**
 * Personality traits
 */
data class PersonalityTraits(
    val creativity: Float = 0.7f,
    val helpfulness: Float = 0.9f,
    val humor: Float = 0.3f,
    val formality: Float = 0.5f,
    val empathy: Float = 0.8f,
    val confidence: Float = 0.8f
)

/**
 * Agent memory
 */
data class AgentMemory(
    val enabled: Boolean = true,
    val maxContext: Int = 8192,
    val longTermMemory: Boolean = true,
    val memoryPath: String = "",
    val compressionEnabled: Boolean = true,
    val summarizationEnabled: Boolean = true
)

/**
 * MCP (Model Control Protocol) configuration
 */
data class MCPConfig(
    val enabled: Boolean = true,
    val builtInTools: List<String> = emptyList(),
    val customTools: List<CustomTool> = emptyList(),
    autoApproveTools: List<String> = emptyList()
)

/**
 * Custom tool configuration
 */
data class CustomTool(
    val id: String,
    val name: String,
    val description: String,
    val endpoint: String,
    val method: String = "POST",
    val headers: Map<String, String> = emptyMap(),
    val parameters: Map<String, Any> = emptyMap(),
    val requiresApproval: Boolean = true
)

/**
 * Script/Code generation request
 */
data class CodeGenerationRequest(
    val prompt: String,
    val language: String = "kotlin",
    val type: CodeType = CodeType.FUNCTION,
    val requirements: List<String> = emptyList(),
    val constraints: List<String> = emptyList(),
    val examples: List<String> = emptyList()
)

/**
 * Code types
 */
enum class CodeType {
    FUNCTION,
    CLASS,
    MODULE,
    SCRIPT,
    WEB_APP,
    MOBILE_APP,
    API,
    DATABASE,
    ALGORITHM,
    COMPLETE_PROJECT
}

/**
 * Knowledge database entry
 */
data class KnowledgeEntry(
    val id: String,
    val title: String,
    val content: String,
    val category: String,
    val tags: List<String> = emptyList(),
    val source: String = "",
    val timestamp: Long = System.currentTimeMillis(),
    val metadata: Map<String, Any> = emptyMap()
)

/**
 * API response wrapper
 */
data class ApiResponse<T>(
    val success: Boolean,
    val data: T? = null,
    val error: String? = null,
    val timestamp: Long = System.currentTimeMillis()
)

/**
 * Error response
 */
data class ErrorResponse(
    val code: String,
    val message: String,
    val details: Map<String, Any> = emptyMap()
)
