package com.azimuthai.ui.main

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.viewModels
import androidx.compose.animation.ExperimentalAnimationApi
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.tooling.preview.Preview
import androidx.core.splashscreen.SplashScreen.Companion.installSplashScreen
import androidx.navigation.NavHostController
import androidx.navigation.compose.rememberNavController
import com.azimuthai.ui.navigation.AzimuthNavHost
import com.azimuthai.ui.theme.AzimuthTheme
import com.azimuthai.utils.Logger
import dagger.hilt.android.AndroidEntryPoint

/**
 * Main activity for Azimuth AI Assistant
 * Handles navigation and main UI composition
 */
@AndroidEntryPoint
class MainActivity : ComponentActivity() {

    private val viewModel: MainViewModel by viewModels()
    private lateinit var navController: NavHostController

    @OptIn(ExperimentalAnimationApi::class)
    override fun onCreate(savedInstanceState: Bundle?) {
        // Handle splash screen
        val splashScreen = installSplashScreen()
        super.onCreate(savedInstanceState)

        // Keep splash screen while initializing
        splashScreen.setKeepOnScreenCondition { viewModel.isLoading.value }

        Logger.d("MainActivity", "Activity created")

        setContent {
            AzimuthTheme {
                Surface(
                    modifier = Modifier.fillMaxSize(),
                    color = MaterialTheme.colorScheme.background
                ) {
                    navController = rememberNavController()
                    
                    // Observe app state
                    val appState by viewModel.appState.collectAsState()
                    
                    // Main navigation host
                    AzimuthNavHost(
                        navController = navController,
                        appState = appState,
                        modifier = Modifier.fillMaxSize()
                    )
                }
            }
        }
    }

    override fun onStart() {
        super.onStart()
        Logger.d("MainActivity", "Activity started")
        viewModel.onActivityStart()
    }

    override fun onResume() {
        super.onResume()
        Logger.d("MainActivity", "Activity resumed")
        viewModel.onActivityResume()
    }

    override fun onPause() {
        super.onPause()
        Logger.d("MainActivity", "Activity paused")
        viewModel.onActivityPause()
    }

    override fun onStop() {
        super.onStop()
        Logger.d("MainActivity", "Activity stopped")
        viewModel.onActivityStop()
    }

    override fun onDestroy() {
        super.onDestroy()
        Logger.d("MainActivity", "Activity destroyed")
        viewModel.onActivityDestroy()
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        if (!navController.popBackStack()) {
            super.onBackPressed()
        }
    }
}

@Preview(showBackground = true)
@Composable
fun MainActivityPreview() {
    AzimuthTheme {
        Surface(
            modifier = Modifier.fillMaxSize(),
            color = MaterialTheme.colorScheme.background
        ) {
            // Preview content
        }
    }
}
