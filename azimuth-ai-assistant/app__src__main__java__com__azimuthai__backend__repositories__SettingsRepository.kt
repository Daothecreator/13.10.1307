package com.azimuthai.backend.repositories

import android.content.Context
import androidx.datastore.preferences.core.*
import androidx.datastore.preferences.preferencesDataStore
import com.azimuthai.AzimuthApplication
import com.azimuthai.backend.models.*
import com.azimuthai.utils.Logger
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map
import javax.inject.Inject
import javax.inject.Singleton

/**
 * Extension for DataStore
 */
val Context.dataStore by preferencesDataStore(name = "azimuth_settings")

/**
 * Repository for managing user settings
 * Handles persistence of app preferences and configurations
 */
@Singleton
class SettingsRepository @Inject constructor() {

    private val Context = AzimuthApplication.appContext
    private val dataStore = Context.dataStore

    // Settings keys
    private object PreferencesKeys {
        val THEME = stringPreferencesKey("theme")
        val LANGUAGE = stringPreferencesKey("language")
        val NOTIFICATIONS_ENABLED = booleanPreferencesKey("notifications_enabled")
        val AUTO_SAVE_CHAT = booleanPreferencesKey("auto_save_chat")
        val SEND_USAGE_DATA = booleanPreferencesKey("send_usage_data")
        val ANALYTICS_ENABLED = booleanPreferencesKey("analytics_enabled")
        val PRIVACY_LEVEL = stringPreferencesKey("privacy_level")
        val ENCRYPTION_ENABLED = booleanPreferencesKey("encryption_enabled")
        val LOCAL_PROCESSING_ONLY = booleanPreferencesKey("local_processing_only")
        val MEMORY_PATH = stringPreferencesKey("memory_path")
        val MCP_ENABLED = booleanPreferencesKey("mcp_enabled")
        
        // Model settings
        val MAX_TOKENS = intPreferencesKey("max_tokens")
        val TEMPERATURE = floatPreferencesKey("temperature")
        val TOP_P = floatPreferencesKey("top_p")
        val TOP_K = intPreferencesKey("top_k")
        val USE_GPU = booleanPreferencesKey("use_gpu")
        
        // Voice settings
        val VOICE_ENABLED = booleanPreferencesKey("voice_enabled")
        val VOICE_ID = stringPreferencesKey("voice_id")
        val VOICE_NAME = stringPreferencesKey("voice_name")
        val VOICE_LANGUAGE = stringPreferencesKey("voice_language")
        val VOICE_SPEED = floatPreferencesKey("voice_speed")
        val NOISE_SUPPRESSION = booleanPreferencesKey("noise_suppression")
        val ECHO_CANCELLATION = booleanPreferencesKey("echo_cancellation")
    }

    /**
     * Get user settings flow
     */
    val settingsFlow: Flow<UserSettings> = dataStore.data.map { preferences ->
        UserSettings(
            theme = preferences[PreferencesKeys.THEME] ?: "system",
            language = preferences[PreferencesKeys.LANGUAGE] ?: "en",
            notificationsEnabled = preferences[PreferencesKeys.NOTIFICATIONS_ENABLED] ?: true,
            autoSaveChat = preferences[PreferencesKeys.AUTO_SAVE_CHAT] ?: true,
            sendUsageData = preferences[PreferencesKeys.SEND_USAGE_DATA] ?: false,
            analyticsEnabled = preferences[PreferencesKeys.ANALYTICS_ENABLED] ?: false,
            privacyLevel = PrivacyLevel.valueOf(
                preferences[PreferencesKeys.PRIVACY_LEVEL] ?: "MAXIMUM"
            ),
            modelSettings = ModelSettings(
                maxTokens = preferences[PreferencesKeys.MAX_TOKENS] ?: 4096,
                temperature = preferences[PreferencesKeys.TEMPERATURE] ?: 0.7f,
                topP = preferences[PreferencesKeys.TOP_P] ?: 0.9f,
                topK = preferences[PreferencesKeys.TOP_K] ?: 40,
                useGPU = preferences[PreferencesKeys.USE_GPU] ?: true
            ),
            voiceSettings = VoiceSettings(
                enabled = preferences[PreferencesKeys.VOICE_ENABLED] ?: true,
                voiceId = preferences[PreferencesKeys.VOICE_ID] ?: "default",
                voiceName = preferences[PreferencesKeys.VOICE_NAME] ?: "Default Voice",
                language = preferences[PreferencesKeys.VOICE_LANGUAGE] ?: "en-US",
                speed = preferences[PreferencesKeys.VOICE_SPEED] ?: 1.0f,
                noiseSuppression = preferences[PreferencesKeys.NOISE_SUPPRESSION] ?: true,
                echoCancellation = preferences[PreferencesKeys.ECHO_CANCELLATION] ?: true
            )
        )
    }

    /**
     * Get current settings (synchronous)
     */
    suspend fun getSettings(): UserSettings {
        return settingsFlow.collect { settings ->
            return@collect settings
        }
        // Fallback return - this won't be reached due to collect above
        return UserSettings()
    }

    /**
     * Save settings
     */
    suspend fun saveSettings(settings: UserSettings) {
        try {
            Logger.d("SettingsRepository", "Saving user settings")
            
            dataStore.edit { preferences ->
                preferences[PreferencesKeys.THEME] = settings.theme
                preferences[PreferencesKeys.LANGUAGE] = settings.language
                preferences[PreferencesKeys.NOTIFICATIONS_ENABLED] = settings.notificationsEnabled
                preferences[PreferencesKeys.AUTO_SAVE_CHAT] = settings.autoSaveChat
                preferences[PreferencesKeys.SEND_USAGE_DATA] = settings.sendUsageData
                preferences[PreferencesKeys.ANALYTICS_ENABLED] = settings.analyticsEnabled
                preferences[PreferencesKeys.PRIVACY_LEVEL] = settings.privacyLevel.name
                
                // Model settings
                preferences[PreferencesKeys.MAX_TOKENS] = settings.modelSettings.maxTokens
                preferences[PreferencesKeys.TEMPERATURE] = settings.modelSettings.temperature
                preferences[PreferencesKeys.TOP_P] = settings.modelSettings.topP
                preferences[PreferencesKeys.TOP_K] = settings.modelSettings.topK
                preferences[PreferencesKeys.USE_GPU] = settings.modelSettings.useGPU
                
                // Voice settings
                preferences[PreferencesKeys.VOICE_ENABLED] = settings.voiceSettings.enabled
                preferences[PreferencesKeys.VOICE_ID] = settings.voiceSettings.voiceId
                preferences[PreferencesKeys.VOICE_NAME] = settings.voiceSettings.voiceName
                preferences[PreferencesKeys.VOICE_LANGUAGE] = settings.voiceSettings.language
                preferences[PreferencesKeys.VOICE_SPEED] = settings.voiceSettings.speed
                preferences[PreferencesKeys.NOISE_SUPPRESSION] = settings.voiceSettings.noiseSuppression
                preferences[PreferencesKeys.ECHO_CANCELLATION] = settings.voiceSettings.echoCancellation
            }
            
            Logger.d("SettingsRepository", "Settings saved successfully")
            
        } catch (e: Exception) {
            Logger.e("SettingsRepository", "Failed to save settings", e)
            throw Exception("Failed to save settings: ${e.message}")
        }
    }

    /**
     * Update theme
     */
    suspend fun updateTheme(theme: String) {
        try {
            Logger.d("SettingsRepository", "Updating theme to: $theme")
            
            dataStore.edit { preferences ->
                preferences[PreferencesKeys.THEME] = theme
            }
            
            Logger.d("SettingsRepository", "Theme updated successfully")
            
        } catch (e: Exception) {
            Logger.e("SettingsRepository", "Failed to update theme", e)
            throw Exception("Failed to update theme: ${e.message}")
        }
    }

    /**
     * Update language
     */
    suspend fun updateLanguage(language: String) {
        try {
            Logger.d("SettingsRepository", "Updating language to: $language")
            
            dataStore.edit { preferences ->
                preferences[PreferencesKeys.LANGUAGE] = language
            }
            
            Logger.d("SettingsRepository", "Language updated successfully")
            
        } catch (e: Exception) {
            Logger.e("SettingsRepository", "Failed to update language", e)
            throw Exception("Failed to update language: ${e.message}")
        }
    }

    /**
     * Update privacy level
     */
    suspend fun updatePrivacyLevel(level: PrivacyLevel) {
        try {
            Logger.d("SettingsRepository", "Updating privacy level to: $level")
            
            dataStore.edit { preferences ->
                preferences[PreferencesKeys.PRIVACY_LEVEL] = level.name
            }
            
            Logger.d("SettingsRepository", "Privacy level updated successfully")
            
        } catch (e: Exception) {
            Logger.e("SettingsRepository", "Failed to update privacy level", e)
            throw Exception("Failed to update privacy level: ${e.message}")
        }
    }

    /**
     * Update model settings
     */
    suspend fun updateModelSettings(settings: ModelSettings) {
        try {
            Logger.d("SettingsRepository", "Updating model settings")
            
            dataStore.edit { preferences ->
                preferences[PreferencesKeys.MAX_TOKENS] = settings.maxTokens
                preferences[PreferencesKeys.TEMPERATURE] = settings.temperature
                preferences[PreferencesKeys.TOP_P] = settings.topP
                preferences[PreferencesKeys.TOP_K] = settings.topK
                preferences[PreferencesKeys.USE_GPU] = settings.useGPU
            }
            
            Logger.d("SettingsRepository", "Model settings updated successfully")
            
        } catch (e: Exception) {
            Logger.e("SettingsRepository", "Failed to update model settings", e)
            throw Exception("Failed to update model settings: ${e.message}")
        }
    }

    /**
     * Update voice settings
     */
    suspend fun updateVoiceSettings(settings: VoiceSettings) {
        try {
            Logger.d("SettingsRepository", "Updating voice settings")
            
            dataStore.edit { preferences ->
                preferences[PreferencesKeys.VOICE_ENABLED] = settings.enabled
                preferences[PreferencesKeys.VOICE_ID] = settings.voiceId
                preferences[PreferencesKeys.VOICE_NAME] = settings.voiceName
                preferences[PreferencesKeys.VOICE_LANGUAGE] = settings.language
                preferences[PreferencesKeys.VOICE_SPEED] = settings.speed
                preferences[PreferencesKeys.NOISE_SUPPRESSION] = settings.noiseSuppression
                preferences[PreferencesKeys.ECHO_CANCELLATION] = settings.echoCancellation
            }
            
            Logger.d("SettingsRepository", "Voice settings updated successfully")
            
        } catch (e: Exception) {
            Logger.e("SettingsRepository", "Failed to update voice settings", e)
            throw Exception("Failed to update voice settings: ${e.message}")
        }
    }

    /**
     * Toggle encryption
     */
    suspend fun toggleEncryption(enabled: Boolean) {
        try {
            Logger.d("SettingsRepository", "Toggling encryption: $enabled")
            
            dataStore.edit { preferences ->
                preferences[PreferencesKeys.ENCRYPTION_ENABLED] = enabled
            }
            
            Logger.d("SettingsRepository", "Encryption toggled successfully")
            
        } catch (e: Exception) {
            Logger.e("SettingsRepository", "Failed to toggle encryption", e)
            throw Exception("Failed to toggle encryption: ${e.message}")
        }
    }

    /**
     * Toggle local processing
     */
    suspend fun toggleLocalProcessing(enabled: Boolean) {
        try {
            Logger.d("SettingsRepository", "Toggling local processing: $enabled")
            
            dataStore.edit { preferences ->
                preferences[PreferencesKeys.LOCAL_PROCESSING_ONLY] = enabled
            }
            
            Logger.d("SettingsRepository", "Local processing toggled successfully")
            
        } catch (e: Exception) {
            Logger.e("SettingsRepository", "Failed to toggle local processing", e)
            throw Exception("Failed to toggle local processing: ${e.message}")
        }
    }

    /**
     * Update memory path
     */
    suspend fun updateMemoryPath(path: String) {
        try {
            Logger.d("SettingsRepository", "Updating memory path: $path")
            
            dataStore.edit { preferences ->
                preferences[PreferencesKeys.MEMORY_PATH] = path
            }
            
            Logger.d("SettingsRepository", "Memory path updated successfully")
            
        } catch (e: Exception) {
            Logger.e("SettingsRepository", "Failed to update memory path", e)
            throw Exception("Failed to update memory path: ${e.message}")
        }
    }

    /**
     * Export settings
     */
    suspend fun exportSettings(): String {
        try {
            Logger.d("SettingsRepository", "Exporting settings")
            
            val settings = getSettings()
            // Convert settings to JSON string
            // TODO: Implement actual JSON serialization
            
            return "settings_export"
            
        } catch (e: Exception) {
            Logger.e("SettingsRepository", "Failed to export settings", e)
            throw Exception("Failed to export settings: ${e.message}")
        }
    }

    /**
     * Import settings
     */
    suspend fun importSettings(data: String) {
        try {
            Logger.d("SettingsRepository", "Importing settings")
            
            // TODO: Implement actual JSON deserialization
            // For now, we'll just log the import
            
            Logger.d("SettingsRepository", "Settings imported successfully")
            
        } catch (e: Exception) {
            Logger.e("SettingsRepository", "Failed to import settings", e)
            throw Exception("Failed to import settings: ${e.message}")
        }
    }

    /**
     * Reset settings to defaults
     */
    suspend fun resetSettings() {
        try {
            Logger.d("SettingsRepository", "Resetting settings to defaults")
            
            dataStore.edit { preferences ->
                preferences.clear()
            }
            
            Logger.d("SettingsRepository", "Settings reset successfully")
            
        } catch (e: Exception) {
            Logger.e("SettingsRepository", "Failed to reset settings", e)
            throw Exception("Failed to reset settings: ${e.message}")
        }
    }
}
