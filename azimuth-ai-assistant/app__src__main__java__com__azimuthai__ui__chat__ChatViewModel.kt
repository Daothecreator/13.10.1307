package com.azimuthai.ui.chat

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.azimuthai.backend.models.*
import com.azimuthai.backend.repositories.ChatRepository
import com.azimuthai.backend.services.AIModelService
import com.azimuthai.backend.services.LanguageSupport
import com.azimuthai.utils.Logger
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import java.util.UUID
import javax.inject.Inject

/**
 * Chat state management
 */
data class ChatState(
    val messages: List<ChatMessage> = emptyList(),
    val isLoading: Boolean = false,
    val isTyping: Boolean = false,
    val error: String? = null,
    val currentSession: ChatSession? = null,
    val currentLanguage: LanguageSupport.Language = LanguageSupport.Language.ENGLISH
)

/**
 * Chat ViewModel for managing AI conversations with multi-language support
 */
@HiltViewModel
class ChatViewModel @Inject constructor(
    private val aiModelService: AIModelService,
    private val chatRepository: ChatRepository
) : ViewModel() {

    private val _chatState = MutableStateFlow(ChatState())
    val chatState: StateFlow<ChatState> = _chatState.asStateFlow()

    private var currentSessionId: String = ""

    init {
        Logger.d("ChatViewModel", "Initializing ChatViewModel")
        initializeChat()
    }

    private fun initializeChat() {
        viewModelScope.launch {
            try {
                // Detect current language
                val currentLanguage = LanguageSupport.getCurrentLanguage()
                
                // Create new session
                currentSessionId = UUID.randomUUID().toString()
                val session = ChatSession(
                    id = currentSessionId,
                    title = when (currentLanguage) {
                        LanguageSupport.Language.RUSSIAN -> "Новый чат"
                        else -> "New Chat"
                    },
                    modelId = aiModelService.getActiveModel()?.id ?: "",
                    createdAt = System.currentTimeMillis()
                )
                
                _chatState.value = _chatState.value.copy(
                    currentSession = session,
                    currentLanguage = currentLanguage
                )
                
                // Add welcome message in current language
                if (aiModelService.getActiveModel() == null) {
                    val welcomeMessage = ChatMessage(
                        id = UUID.randomUUID().toString(),
                        sessionId = currentSessionId,
                        role = MessageRole.SYSTEM,
                        content = when (currentLanguage) {
                            LanguageSupport.Language.RUSSIAN -> 
                                "ИИ-модель не загружена. Пожалуйста, выберите модель из раздела Модели для начала чата."
                            else -> 
                                "No AI model is currently loaded. Please select a model from the Models section to start chatting."
                        },
                        timestamp = System.currentTimeMillis()
                    )
                    
                    _chatState.value = _chatState.value.copy(
                        messages = listOf(welcomeMessage)
                    )
                } else {
                    val systemMessage = ChatMessage(
                        id = UUID.randomUUID().toString(),
                        sessionId = currentSessionId,
                        role = MessageRole.SYSTEM,
                        content = when (currentLanguage) {
                            LanguageSupport.Language.RUSSIAN -> 
                                "ИИ-ассистент готов. Как я могу помочь вам сегодня?"
                            else -> 
                                "AI Assistant is ready. How can I help you today?"
                        },
                        timestamp = System.currentTimeMillis()
                    )
                    
                    _chatState.value = _chatState.value.copy(
                        messages = listOf(systemMessage)
                    )
                }
                
                Logger.d("ChatViewModel", "Chat initialized with session: $currentSessionId in language: $currentLanguage")
                
            } catch (e: Exception) {
                Logger.e("ChatViewModel", "Failed to initialize chat", e)
                _chatState.value = _chatState.value.copy(
                    error = "Failed to initialize application: ${e.message}"
                )
            }
        }
    }

    /**
     * Send a message to the AI model with language support
     */
    fun sendMessage(content: String) {
        if (content.isBlank()) return
        
        viewModelScope.launch {
            try {
                // Check if model is loaded
                if (aiModelService.getActiveModel() == null) {
                    val errorMessage = when (_chatState.value.currentLanguage) {
                        LanguageSupport.Language.RUSSIAN -> "ИИ-модель не загружена. Пожалуйста, сначала выберите модель."
                        else -> "No AI model is loaded. Please select a model first."
                    }
                    
                    _chatState.value = _chatState.value.copy(
                        error = errorMessage
                    )
                    return@launch
                }
                
                // Add user message
                val userMessage = ChatMessage(
                    id = UUID.randomUUID().toString(),
                    sessionId = currentSessionId,
                    role = MessageRole.USER,
                    content = content,
                    timestamp = System.currentTimeMillis()
                )
                
                val updatedMessages = _chatState.value.messages + userMessage
                _chatState.value = _chatState.value.copy(
                    messages = updatedMessages,
                    isLoading = true,
                    isTyping = true
                )
                
                // Detect message language
                val messageLanguage = LanguageSupport.detectLanguage(content)
                if (messageLanguage != _chatState.value.currentLanguage) {
                    Logger.d("ChatViewModel", "Detected language switch to: $messageLanguage")
                }
                
                // Prepare conversation history with language context
                val conversationHistory = updatedMessages.map { message ->
                    mapOf(
                        "role" to message.role.name.lowercase(),
                        "content" to message.content
                    )
                }
                
                // Add language-specific system prompt
                val systemPrompt = LanguageSupport.getSystemPrompt(_chatState.value.currentLanguage)
                val enhancedMessages = listOf(
                    mapOf("role" to "system", "content" to systemPrompt)
                ) + conversationHistory
                
                // Generate AI response
                val aiResponse = aiModelService.createChatCompletion(
                    messages = enhancedMessages,
                    maxTokens = 2048,
                    temperature = 0.7f,
                    topP = 0.9f
                )
                
                // Add AI response
                val aiMessage = ChatMessage(
                    id = UUID.randomUUID().toString(),
                    sessionId = currentSessionId,
                    role = MessageRole.ASSISTANT,
                    content = aiResponse,
                    timestamp = System.currentTimeMillis()
                )
                
                _chatState.value = _chatState.value.copy(
                    messages = updatedMessages + aiMessage,
                    isLoading = false,
                    isTyping = false
                )
                
                // Save conversation
                saveCurrentConversation()
                
                Logger.d("ChatViewModel", "Message sent and response received in language: ${_chatState.value.currentLanguage}")
                
            } catch (e: Exception) {
                Logger.e("ChatViewModel", "Failed to send message", e)
                
                // Add error message in current language
                val errorMessage = when (_chatState.value.currentLanguage) {
                    LanguageSupport.Language.RUSSIAN -> "Ошибка: ${e.message}"
                    else -> "Error: ${e.message}"
                }
                
                val errorChatMessage = ChatMessage(
                    id = UUID.randomUUID().toString(),
                    sessionId = currentSessionId,
                    role = MessageRole.SYSTEM,
                    content = errorMessage,
                    timestamp = System.currentTimeMillis()
                )
                
                _chatState.value = _chatState.value.copy(
                    messages = _chatState.value.messages + errorChatMessage,
                    isLoading = false,
                    isTyping = false,
                    error = when (_chatState.value.currentLanguage) {
                        LanguageSupport.Language.RUSSIAN -> "Не удалось отправить сообщение: ${e.message}"
                        else -> "Failed to send message: ${e.message}"
                    }
                )
            }
        }
    }

    /**
     * Clear the current chat
     */
    fun clearChat() {
        viewModelScope.launch {
            try {
                val currentLanguage = _chatState.value.currentLanguage
                
                // Keep system message in current language
                val systemMessage = ChatMessage(
                    id = UUID.randomUUID().toString(),
                    sessionId = currentSessionId,
                    role = MessageRole.SYSTEM,
                    content = when (currentLanguage) {
                        LanguageSupport.Language.RUSSIAN -> "Чат очищен. Чем могу помочь?"
                        else -> "Chat cleared. How can I help you?"
                    },
                    timestamp = System.currentTimeMillis()
                )
                
                _chatState.value = _chatState.value.copy(
                    messages = listOf(systemMessage)
                )
                
                Logger.d("ChatViewModel", "Chat cleared")
                
            } catch (e: Exception) {
                Logger.e("ChatViewModel", "Failed to clear chat", e)
                _chatState.value = _chatState.value.copy(
                    error = when (_chatState.value.currentLanguage) {
                        LanguageSupport.Language.RUSSIAN -> "Не удалось очистить чат: ${e.message}"
                        else -> "Failed to clear chat: ${e.message}"
                    }
                )
            }
        }
    }

    /**
     * Save the current chat session
     */
    fun saveChat() {
        viewModelScope.launch {
            try {
                saveCurrentConversation()
                
                Logger.d("ChatViewModel", "Chat saved successfully")
                
            } catch (e: Exception) {
                Logger.e("ChatViewModel", "Failed to save chat", e)
                _chatState.value = _chatState.value.copy(
                    error = when (_chatState.value.currentLanguage) {
                        LanguageSupport.Language.RUSSIAN -> "Не удалось сохранить чат: ${e.message}"
                        else -> "Failed to save chat: ${e.message}"
                    }
                )
            }
        }
    }

    /**
     * Switch chat language
     */
    fun switchLanguage(newLanguage: LanguageSupport.Language) {
        viewModelScope.launch {
            try {
                Logger.d("ChatViewModel", "Switching chat language to: $newLanguage")
                
                // Update language in state
                _chatState.value = _chatState.value.copy(
                    currentLanguage = newLanguage
                )
                
                // Add language switch notification
                val languageMessage = ChatMessage(
                    id = UUID.randomUUID().toString(),
                    sessionId = currentSessionId,
                    role = MessageRole.SYSTEM,
                    content = when (newLanguage) {
                        LanguageSupport.Language.RUSSIAN -> 
                            "Язык изменен на русский. Продолжайте общение."
                        LanguageSupport.Language.SPANISH ->
                            "Idioma cambiado a español. Continúe conversando."
                        LanguageSupport.Language.FRENCH ->
                            "Langue changée en français. Continuez la conversation."
                        else ->
                            "Language changed to ${newLanguage.displayName}. Continue the conversation."
                    },
                    timestamp = System.currentTimeMillis()
                )
                
                _chatState.value = _chatState.value.copy(
                    messages = _chatState.value.messages + languageMessage
                )
                
                Logger.d("ChatViewModel", "Language switched successfully")
                
            } catch (e: Exception) {
                Logger.e("ChatViewModel", "Failed to switch language", e)
            }
        }
    }

    /**
     * Translate message to different language
     */
    fun translateMessage(messageId: String, targetLanguage: LanguageSupport.Language) {
        viewModelScope.launch {
            try {
                val message = _chatState.value.messages.find { it.id == messageId }
                message?.let { msg ->
                    // In a real implementation, this would use a translation service
                    // For now, we'll just add a system message
                    val translationMessage = ChatMessage(
                        id = UUID.randomUUID().toString(),
                        sessionId = currentSessionId,
                        role = MessageRole.SYSTEM,
                        content = when (targetLanguage) {
                            LanguageSupport.Language.RUSSIAN ->
                                "Перевод: ${msg.content}"
                            else ->
                                "Translation: ${msg.content}"
                        },
                        timestamp = System.currentTimeMillis()
                    )
                    
                    _chatState.value = _chatState.value.copy(
                        messages = _chatState.value.messages + translationMessage
                    )
                }
                
            } catch (e: Exception) {
                Logger.e("ChatViewModel", "Failed to translate message", e)
            }
        }
    }

    /**
     * Clear error state
     */
    fun clearError() {
        _chatState.value = _chatState.value.copy(error = null)
    }

    private suspend fun saveCurrentConversation() {
        try {
            val currentState = _chatState.value
            
            currentState.currentSession?.let { session ->
                // Update session with latest info
                val updatedSession = session.copy(
                    messages = currentState.messages,
                    updatedAt = System.currentTimeMillis()
                )
                
                // Save session and messages
                chatRepository.saveChatSession(updatedSession)
                chatRepository.saveMessages(currentState.messages)
                
                Logger.d("ChatViewModel", "Conversation saved: ${session.id}")
            }
            
        } catch (e: Exception) {
            Logger.e("ChatViewModel", "Failed to save conversation", e)
            throw e
        }
    }
}
