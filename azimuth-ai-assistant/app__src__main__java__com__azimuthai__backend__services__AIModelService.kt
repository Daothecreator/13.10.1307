package com.azimuthai.backend.services

import android.content.Context
import com.azimuthai.AzimuthApplication
import com.azimuthai.backend.models.AIModel
import com.azimuthai.backend.models.ModelCapability
import com.azimuthai.backend.models.ModelSettings
import com.azimuthai.backend.models.ModelType
import com.azimuthai.utils.Logger
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File
import javax.inject.Inject
import javax.inject.Singleton

/**
 * AI Model Service for managing and running GGUF models
 * Handles model loading, inference, and management
 */
@Singleton
class AIModelService @Inject constructor() {

    private var currentModel: AIModel? = null
    private var modelContext: Long = 0L // Native model context
    private var isModelLoaded: Boolean = false
    private val modelSettings = ModelSettings()

    companion object {
        init {//            System.loadLibrary("llama") // Load native library
        }
    }

    /**
     * Initialize the AI model service
     */
    suspend fun initialize() = withContext(Dispatchers.IO) {
        Logger.d("AIModelService", "Initializing AI model service")
        
        try {
            // Create models directory if it doesn't exist
            val modelsDir = File(getModelsDirectory())
            if (!modelsDir.exists()) {
                modelsDir.mkdirs()
            }
            
            // Initialize native backend
            initializeBackend()
            
            Logger.d("AIModelService", "AI model service initialized")
            
        } catch (e: Exception) {
            Logger.e("AIModelService", "Failed to initialize AI model service", e)
            throw Exception("AI service initialization failed: ${e.message}")
        }
    }

    /**
     * Get available models from local storage
     */
    suspend fun getAvailableModels(): List<AIModel> = withContext(Dispatchers.IO) {
        val models = mutableListOf<AIModel>()
        
        try {
            val modelsDir = File(getModelsDirectory())
            val modelFiles = modelsDir.listFiles { file ->
                file.extension.equals("gguf", ignoreCase = true)
            }
            
            modelFiles?.forEach { file ->
                val model = createModelFromFile(file)
                models.add(model)
            }
            
            Logger.d("AIModelService", "Found ${models.size} available models")
            
        } catch (e: Exception) {
            Logger.e("AIModelService", "Failed to get available models", e)
        }
        
        return@withContext models
    }

    /**
     * Load a model by ID
     */
    suspend fun loadModel(modelId: String): AIModel = withContext(Dispatchers.IO) {
        Logger.d("AIModelService", "Loading model: $modelId")
        
        try {
            // Find the model file
            val modelFile = File(getModelsDirectory(), "$modelId.gguf")
            if (!modelFile.exists()) {
                throw Exception("Model file not found: ${modelFile.absolutePath}")
            }
            
            // Load the model
            loadModelInternal(modelFile)
            
            // Create model object
            val model = createModelFromFile(modelFile).copy(isActive = true)
            currentModel = model
            isModelLoaded = true
            
            Logger.d("AIModelService", "Model loaded successfully: ${model.name}")
            return@withContext model
            
        } catch (e: Exception) {
            Logger.e("AIModelService", "Failed to load model: $modelId", e)
            throw Exception("Model loading failed: ${e.message}")
        }
    }

    /**
     * Generate text using the loaded model
     */
    suspend fun generateText(
        prompt: String,
        maxTokens: Int = 2048,
        temperature: Float = 0.7f,
        topP: Float = 0.9f,
        stopSequences: List<String> = emptyList()
    ): String = withContext(Dispatchers.IO) {
        if (!isModelLoaded || modelContext == 0L) {
            throw Exception("No model is currently loaded")
        }
        
        try {
            Logger.d("AIModelService", "Generating text with prompt length: ${prompt.length}")
            
            // Create completion parameters
            val params = mapOf(
                "max_tokens" to maxTokens,
                "temperature" to temperature,
                "top_p" to topP,
                "stop" to stopSequences,
                "prompt" to prompt
            )
            
            // Generate text using native implementation
            val result = generateCompletion(modelContext, params)
            
            Logger.d("AIModelService", "Text generation completed, result length: ${result.length}")
            return@withContext result
            
        } catch (e: Exception) {
            Logger.e("AIModelService", "Text generation failed", e)
            throw Exception("Text generation failed: ${e.message}")
        }
    }

    /**
     * Create a chat completion
     */
    suspend fun createChatCompletion(
        messages: List<Map<String, String>>,
        maxTokens: Int = 2048,
        temperature: Float = 0.7f,
        topP: Float = 0.9f
    ): String = withContext(Dispatchers.IO) {
        if (!isModelLoaded || modelContext == 0L) {
            throw Exception("No model is currently loaded")
        }
        
        try {
            Logger.d("AIModelService", "Creating chat completion with ${messages.size} messages")
            
            // Format messages for the model
            val formattedPrompt = formatChatMessages(messages)
            
            // Generate response
            val response = generateText(
                prompt = formattedPrompt,
                maxTokens = maxTokens,
                temperature = temperature,
                topP = topP
            )
            
            return@withContext response
            
        } catch (e: Exception) {
            Logger.e("AIModelService", "Chat completion failed", e)
            throw Exception("Chat completion failed: ${e.message}")
        }
    }

    /**
     * Get the currently active model
     */
    fun getActiveModel(): AIModel? {
        return currentModel
    }

    /**
     * Unload the current model
     */
    suspend fun unloadModel() = withContext(Dispatchers.IO) {
        try {
            if (modelContext != 0L) {
                freeModel(modelContext)
                modelContext = 0L
            }
            
            currentModel = null
            isModelLoaded = false
            
            Logger.d("AIModelService", "Model unloaded")
            
        } catch (e: Exception) {
            Logger.e("AIModelService", "Failed to unload model", e)
        }
    }

    /**
     * Resume model after pause
     */
    fun resumeModel() {
        // Model is kept in memory, no action needed
        Logger.d("AIModelService", "Model resumed")
    }

    /**
     * Pause model (keep in memory)
     */
    fun pauseModel() {
        // Model stays loaded in memory
        Logger.d("AIModelService", "Model paused")
    }

    /**
     * Cleanup resources
     */
    fun cleanup() {
        try {
            if (modelContext != 0L) {
                freeModel(modelContext)
                modelContext = 0L
            }
            
            currentModel = null
            isModelLoaded = false
            
            Logger.d("AIModelService", "AI model service cleaned up")
            
        } catch (e: Exception) {
            Logger.e("AIModelService", "Cleanup failed", e)
        }
    }

    private fun getModelsDirectory(): String {
        val context = AzimuthApplication.appContext
        return "${context.filesDir.absolutePath}/models"
    }

    private fun createModelFromFile(file: File): AIModel {
        val modelId = file.nameWithoutExtension
        val modelName = modelId.replace("_", " ").replace("-", " ")
        
        // Detect model capabilities based on filename or metadata
        val capabilities = detectModelCapabilities(file)
        
        return AIModel(
            id = modelId,
            name = modelName,
            description = "Local GGUF model: $modelName",
            version = "1.0",
            type = ModelType.LLAMA,
            size = file.length(),
            path = file.absolutePath,
            isDownloaded = true,
            capabilities = capabilities
        )
    }

    private fun detectModelCapabilities(file: File): List<ModelCapability> {
        val capabilities = mutableListOf<ModelCapability>()
        
        // Add basic text generation capability
        capabilities.add(ModelCapability.TEXT_GENERATION)
        
        // Detect other capabilities based on model name/filename
        val name = file.name.lowercase()
        
        if (name.contains("code") || name.contains("program")) {
            capabilities.add(ModelCapability.CODE_GENERATION)
        }
        
        if (name.contains("multi") || name.contains("chat")) {
            capabilities.add(ModelCapability.MULTILINGUAL)
        }
        
        // All local models support memory management
        capabilities.add(ModelCapability.MEMORY_MANAGEMENT)
        
        return capabilities
    }

    private fun initializeBackend() {
        // Initialize native backend
        // This would call the native llama.cpp initialization
        Logger.d("AIModelService", "Backend initialized")
    }

    private fun loadModelInternal(modelFile: File) {
        // Load model using native implementation
        // This would call llama.cpp to load the GGUF model
        modelContext = loadModelNative(modelFile.absolutePath)
        
        if (modelContext == 0L) {
            throw Exception("Failed to load model: ${modelFile.name}")
        }
        
        Logger.d("AIModelService", "Model loaded: ${modelFile.name}")
    }

    private fun formatChatMessages(messages: List<Map<String, String>>): String {
        val formatted = StringBuilder()
        
        messages.forEach { message ->
            val role = message["role"] ?: "user"
            val content = message["content"] ?: ""
            
            when (role) {
                "system" -> formatted.append("System: $content\n")
                "user" -> formatted.append("User: $content\n")
                "assistant" -> formatted.append("Assistant: $content\n")
                else -> formatted.append("$role: $content\n")
            }
        }
        
        formatted.append("Assistant:")
        return formatted.toString()
    }

    // Native methods (would be implemented via JNI)
    private external fun loadModelNative(modelPath: String): Long
    private external fun generateCompletion(context: Long, params: Map<String, Any>): String
    private external fun freeModel(context: Long)
    private external fun getModelInfo(context: Long): Map<String, Any>
}
