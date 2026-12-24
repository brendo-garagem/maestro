package app.maestro.cabine

import android.content.ComponentName
import android.graphics.Color
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.media3.session.MediaController
import androidx.media3.session.SessionToken
import app.maestro.cabine.play.PlaybackService
import app.maestro.cabine.ui.CabineTheme
import app.maestro.cabine.ui.MaestroScreen
import com.google.common.util.concurrent.ListenableFuture

class MainActivity : ComponentActivity() {
    // Só para ligar o serviço de reprodução: a tela fala direto com a Session, no mesmo processo.
    private var controller: ListenableFuture<MediaController>? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val bars = SystemBarStyle.dark(Color.TRANSPARENT)
        enableEdgeToEdge(bars, bars)
        setContent { CabineTheme { MaestroScreen(session) } }
    }

    override fun onStart() {
        super.onStart()
        controller = MediaController.Builder(this, SessionToken(this, ComponentName(this, PlaybackService::class.java))).buildAsync()
    }

    override fun onStop() {
        controller?.let(MediaController::releaseFuture)
        controller = null
        super.onStop()
    }
}
