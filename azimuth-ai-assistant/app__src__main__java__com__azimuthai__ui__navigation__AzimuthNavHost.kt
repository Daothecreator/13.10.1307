package com.azimuthai.ui.navigation

import androidx.compose.animation.ExperimentalAnimationApi
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.navigation.NavHostController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import com.azimuthai.backend.models.AppState
import com.azimuthai.ui.chat.ChatScreen
import com.azimuthai.ui.chat.ChatViewModel
import com.azimuthai.ui.main.MainScreen
import com.azimuthai.ui.models.ModelsScreen
import com.azimuthai.ui.models.ModelsViewModel
import com.azimuthai.ui.settings.SettingsScreen
import com.azimuthai.ui.settings.SettingsViewModel
import com.azimuthai.ui.tools.ToolsScreen
import com.azimuthai.ui.tools.ToolsViewModel
import com.azimuthai.ui.voice.VoiceScreen
import com.azimuthai.ui.voice.VoiceViewModel

/**
 * Navigation routes for Azimuth AI
 */
sealed class Screen(val route: String) {
    object Main : Screen("main")
    object Chat : Screen("chat")
    object Models : Screen("models")
    object Settings : Screen("settings")
    object Voice : Screen("voice")
    object Tools : Screen("tools")
    
    // Sub-routes
    object ModelDetails : Screen("model/{modelId}") {
        fun createRoute(modelId: String) = "model/$modelId"
    }
    
    object ChatSession : Screen("chat/{sessionId}") {
        fun createRoute(sessionId: String) = "chat/$sessionId"
    }
}

/**
 * Main navigation host for Azimuth AI
 */
@OptIn(ExperimentalAnimationApi::class)
@Composable
fun AzimuthNavHost(
    navController: NavHostController,
    appState: AppState,
    modifier: Modifier = Modifier
) {
    NavHost(
        navController = navController,
        startDestination = Screen.Main.route,
        modifier = modifier.fillMaxSize()
    ) {
        // Main screen
        composable(Screen.Main.route) {
            MainScreen(
                appState = appState,
                onNavigateToChat = { navController.navigate(Screen.Chat.route) },
                onNavigateToModels = { navController.navigate(Screen.Models.route) },
                onNavigateToVoice = { navController.navigate(Screen.Voice.route) },
                onNavigateToSettings = { navController.navigate(Screen.Settings.route) },
                onNavigateToTools = { navController.navigate(Screen.Tools.route) }
            )
        }
        
        // Chat screen
        composable(Screen.Chat.route) {
            ChatScreen(
                appState = appState,
                onNavigateBack = { navController.popBackStack() }
            )
        }
        
        // Models screen
        composable(Screen.Models.route) {
            ModelsScreen(
                appState = appState,
                onNavigateBack = { navController.popBackStack() },
                onModelSelected = { modelId ->
                    navController.navigate(Screen.ModelDetails.createRoute(modelId))
                }
            )
        }
        
        // Model details screen
        composable(Screen.ModelDetails.route) { backStackEntry ->
            val modelId = backStackEntry.arguments?.getString("modelId") ?: ""
            ModelsScreen(
                appState = appState,
                selectedModelId = modelId,
                onNavigateBack = { navController.popBackStack() },
                onModelSelected = { }
            )
        }
        
        // Voice screen
        composable(Screen.Voice.route) {
            VoiceScreen(
                appState = appState,
                onNavigateBack = { navController.popBackStack() }
            )
        }
        
        // Settings screen
        composable(Screen.Settings.route) {
            SettingsScreen(
                appState = appState,
                onNavigateBack = { navController.popBackStack() }
            )
        }
        
        // Tools screen
        composable(Screen.Tools.route) {
            ToolsScreen(
                appState = appState,
                onNavigateBack = { navController.popBackStack() }
            )
        }
    }
}
